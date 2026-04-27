import json
from dataclasses import dataclass
from datetime import datetime, timedelta, date
from typing import Any, Dict, Optional, Tuple

import pymysql


MAX_RETRIES = 3


@dataclass(frozen=True)
class OutboxRow:
    id: int
    event_key: str
    user_id: int
    tracking_number: str
    event_type: str
    payload: Dict[str, Any]
    status: str
    retry_count: int


def ensure_outbox_table(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS notification_outbox (
              id INT AUTO_INCREMENT PRIMARY KEY,
              event_key VARCHAR(255) NOT NULL,
              user_id INT NOT NULL,
              tracking_number VARCHAR(100) NOT NULL,
              event_type ENUM('SHIPMENT_CREATED','STATUS_CHANGE','DELIVERY_REMINDER') NOT NULL,
              payload_json JSON NULL,
              status ENUM('QUEUED','SENT','FAILED') NOT NULL DEFAULT 'QUEUED',
              retry_count INT NOT NULL DEFAULT 0,
              next_attempt_at TIMESTAMP NULL,
              last_error TEXT NULL,
              created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
              sent_at TIMESTAMP NULL,
              UNIQUE KEY uq_event_key (event_key),
              INDEX idx_status_next (status, next_attempt_at),
              INDEX idx_user_tracking (user_id, tracking_number)
            )
            """
        )
    conn.commit()


def _utcnow() -> datetime:
    # MySQL TIMESTAMP is typically stored in server tz; we only use this for backoff scheduling.
    return datetime.utcnow()


def _backoff_seconds(retry_count_after_increment: int) -> int:
    # 1st retry -> 60s, 2nd -> 120s, 3rd -> 240s
    return int((2 ** (retry_count_after_increment - 1)) * 60)


def _event_key_created(shipment_id: int) -> str:
    return f"created:{shipment_id}"


def _event_key_status_change(shipment_id: int, status: str, updated_at: str) -> str:
    return f"status:{shipment_id}:{status}:{updated_at}"


def _event_key_reminder(tracking_number: str, delivery_date: date) -> str:
    return f"reminder:{tracking_number}:{delivery_date.isoformat()}"


def enqueue_created_and_status_changes(conn, since_minutes: int = 5) -> int:
    """
    Reads from `shipment` (singular) table which has `updated_at`.
    Enqueues:
      - SHIPMENT_CREATED for new rows
      - STATUS_CHANGE for rows updated recently (deduped by updated_at+status)
    """
    ensure_outbox_table(conn)
    enqueued = 0
    with conn.cursor(pymysql.cursors.DictCursor) as cur:
        cur.execute(
            """
            SELECT s.id, s.user_id, s.tracking_number, s.status,
                   s.created_at, s.updated_at, s.preferred_delivery_date
            FROM shipment s
            WHERE s.created_at >= (NOW() - INTERVAL %s MINUTE)
               OR s.updated_at >= (NOW() - INTERVAL %s MINUTE)
            ORDER BY s.updated_at DESC
            """,
            (since_minutes, since_minutes),
        )
        rows = cur.fetchall() or []

    with conn.cursor() as cur:
        for r in rows:
            shipment_id = int(r["id"])
            user_id = int(r["user_id"]) if r.get("user_id") is not None else 0
            tracking = str(r["tracking_number"])
            status = str(r.get("status") or "")
            created_at = r.get("created_at")
            updated_at = r.get("updated_at")

            if created_at and created_at >= (datetime.now() - timedelta(minutes=since_minutes)):
                event_key = _event_key_created(shipment_id)
                payload = {
                    "shipment_id": shipment_id,
                    "tracking_number": tracking,
                    "status": status or "PENDING",
                    "event": "SHIPMENT_CREATED",
                }
                enqueued += _insert_outbox(cur, event_key, user_id, tracking, "SHIPMENT_CREATED", payload)

            if updated_at:
                updated_at_str = updated_at.isoformat(sep=" ", timespec="seconds") if hasattr(updated_at, "isoformat") else str(updated_at)
                event_key = _event_key_status_change(shipment_id, status or "PENDING", updated_at_str)
                payload = {
                    "shipment_id": shipment_id,
                    "tracking_number": tracking,
                    "status": status or "PENDING",
                    "updated_at": updated_at_str,
                    "event": "STATUS_CHANGE",
                }
                enqueued += _insert_outbox(cur, event_key, user_id, tracking, "STATUS_CHANGE", payload)

    conn.commit()
    return enqueued


def enqueue_delivery_reminders(conn) -> int:
    """
    Uses `shipments` (plural) table because it has `estimated_delivery_date`.
    """
    ensure_outbox_table(conn)
    enqueued = 0
    with conn.cursor(pymysql.cursors.DictCursor) as cur:
        cur.execute(
            """
            SELECT s.customer_id AS user_id, s.tracking_number, s.status, s.estimated_delivery_date
            FROM shipments s
            WHERE s.estimated_delivery_date = (CURDATE() + INTERVAL 1 DAY)
              AND (s.status IS NULL OR UPPER(s.status) NOT IN ('DELIVERED','CANCELLED'))
            """
        )
        rows = cur.fetchall() or []

    with conn.cursor() as cur:
        for r in rows:
            user_id = int(r["user_id"])
            tracking = str(r["tracking_number"])
            status = str(r.get("status") or "PENDING")
            edd = r.get("estimated_delivery_date")
            if edd is None:
                continue
            event_key = _event_key_reminder(tracking, edd)
            payload = {
                "tracking_number": tracking,
                "status": status,
                "estimated_delivery_date": edd.isoformat() if hasattr(edd, "isoformat") else str(edd),
                "event": "DELIVERY_REMINDER",
            }
            enqueued += _insert_outbox(cur, event_key, user_id, tracking, "DELIVERY_REMINDER", payload)

    conn.commit()
    return enqueued


def _insert_outbox(cur, event_key: str, user_id: int, tracking: str, event_type: str, payload: Dict[str, Any]) -> int:
    try:
        cur.execute(
            """
            INSERT INTO notification_outbox (event_key, user_id, tracking_number, event_type, payload_json, status, next_attempt_at)
            VALUES (%s, %s, %s, %s, %s, 'QUEUED', NOW())
            """,
            (event_key, user_id, tracking, event_type, json.dumps(payload)),
        )
        return 1
    except Exception:
        # Most often: duplicate event_key (dedupe requirement).
        return 0


def process_outbox(conn, max_batch: int = 50) -> Tuple[int, int]:
    """
    "Sends" notifications by printing to terminal.
    Returns (sent_count, failed_count).
    """
    ensure_outbox_table(conn)
    sent = 0
    failed = 0

    with conn.cursor(pymysql.cursors.DictCursor) as cur:
        cur.execute(
            """
            SELECT id, event_key, user_id, tracking_number, event_type,
                   payload_json, status, retry_count
            FROM notification_outbox
            WHERE (status = 'QUEUED' OR status = 'FAILED')
              AND (next_attempt_at IS NULL OR next_attempt_at <= NOW())
              AND retry_count < %s
            ORDER BY id ASC
            LIMIT %s
            """,
            (MAX_RETRIES, max_batch),
        )
        rows = cur.fetchall() or []

    for r in rows:
        row = OutboxRow(
            id=int(r["id"]),
            event_key=str(r["event_key"]),
            user_id=int(r["user_id"]),
            tracking_number=str(r["tracking_number"]),
            event_type=str(r["event_type"]),
            payload=json.loads(r["payload_json"] or "{}"),
            status=str(r["status"]),
            retry_count=int(r["retry_count"]),
        )

        try:
            _print_notification(conn, row)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE notification_outbox
                    SET status='SENT', sent_at=NOW(), last_error=NULL
                    WHERE id=%s
                    """,
                    (row.id,),
                )
            conn.commit()
            sent += 1
        except Exception as e:
            failed += 1
            retry_after = row.retry_count + 1
            delay = _backoff_seconds(retry_after)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE notification_outbox
                    SET status='FAILED',
                        retry_count = retry_count + 1,
                        next_attempt_at = DATE_ADD(NOW(), INTERVAL %s SECOND),
                        last_error = %s
                    WHERE id=%s
                    """,
                    (delay, str(e)[:2000], row.id),
                )
            conn.commit()

    return sent, failed


def _print_notification(conn, row: OutboxRow) -> None:
    user_name, user_email = _lookup_user(conn, row.user_id)
    tracking_link = f"/track?tracking_number={row.tracking_number}"
    status = row.payload.get("status")
    edd = row.payload.get("estimated_delivery_date") or row.payload.get("preferred_delivery_date")

    prefix = f"[NOTIFICATION] {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    who = f"user_id={row.user_id}"
    if user_name:
        who += f" name={user_name}"
    if user_email:
        who += f" email={user_email}"

    if row.event_type == "SHIPMENT_CREATED":
        print(
            f"{prefix} SHIPMENT_CREATED tracking={row.tracking_number} status={status} {who} link={tracking_link}"
        )
        return

    if row.event_type == "STATUS_CHANGE":
        print(
            f"{prefix} STATUS_CHANGE tracking={row.tracking_number} status={status} {who} link={tracking_link}"
        )
        return

    if row.event_type == "DELIVERY_REMINDER":
        print(
            f"{prefix} DELIVERY_REMINDER tracking={row.tracking_number} status={status} est_delivery={edd} {who} link={tracking_link}"
        )
        return

    print(f"{prefix} {row.event_type} tracking={row.tracking_number} {who} payload={row.payload} link={tracking_link}")


def _lookup_user(conn, user_id: int) -> Tuple[Optional[str], Optional[str]]:
    if not user_id:
        return None, None
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute("SELECT name, email FROM users WHERE id=%s", (user_id,))
            row = cur.fetchone()
            if not row:
                return None, None
            return row.get("name"), row.get("email")
    except Exception:
        return None, None

