from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import pymysql

from config import Config
from notification import enqueue_created_and_status_changes, enqueue_delivery_reminders, process_outbox


_scheduler: BackgroundScheduler | None = None


def _connect():
    return pymysql.connect(
        host=getattr(Config, "MYSQL_HOST", "localhost"),
        user=getattr(Config, "MYSQL_USER", None),
        password=getattr(Config, "MYSQL_PASSWORD", None),
        database=getattr(Config, "MYSQL_DB", None),
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
    )


def job_poll_recent_events():
    conn = _connect()
    try:
        enq = enqueue_created_and_status_changes(conn, since_minutes=5)
        if enq:
            print(f"[SCHEDULER] enqueued {enq} shipment notifications (last 5 min)")
    finally:
        conn.close()


def job_daily_reminders():
    conn = _connect()
    try:
        enq = enqueue_delivery_reminders(conn)
        if enq:
            print(f"[SCHEDULER] enqueued {enq} delivery reminders (EDD=tomorrow)")
    finally:
        conn.close()


def job_process_outbox():
    conn = _connect()
    try:
        sent, failed = process_outbox(conn, max_batch=50)
        if sent or failed:
            print(f"[SCHEDULER] outbox processed sent={sent} failed={failed}")
    finally:
        conn.close()


def start_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is not None:
        return _scheduler

    sched = BackgroundScheduler(timezone="UTC")

    # Poll shipment create/status updates every 5 minutes
    sched.add_job(job_poll_recent_events, "interval", minutes=5, id="poll_recent_events", replace_existing=True)

    # Process queued notifications frequently (prints to terminal)
    sched.add_job(job_process_outbox, "interval", seconds=30, id="process_outbox", replace_existing=True)

    # Daily reminders at 09:00 UTC (adjust later if you want local time)
    sched.add_job(job_daily_reminders, CronTrigger(hour=9, minute=0), id="daily_reminders", replace_existing=True)

    sched.start()
    _scheduler = sched
    print("[SCHEDULER] started")
    return sched

