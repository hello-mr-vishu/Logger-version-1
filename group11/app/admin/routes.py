from flask import render_template, session, redirect, url_for, flash, request, jsonify,json, Blueprint, Response
from app.admin import admin
from app import mysql
from pymysql.cursors import DictCursor
import time

# 🔥 Helper function
def get_ids():
    return session.get('warehouse_ids', [])


# ================= WAREHOUSE =================

@admin.route('/warehouses/add_warehouse', methods=['GET', 'POST'])
def add_warehouse():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    if request.method == "POST":
        name = request.form.get('name')
        operating_hours = request.form.get('operating_hours')
        address = request.form.get('address')
        country=request.form.get('country')
        city = request.form.get('city')
        state = request.form.get('state')
        postal_code = request.form.get('postal_code')
        capacity = request.form.get('capacity')

        if not postal_code:
            flash("Postal Code is required!","danger")
            return redirect(url_for('admin.add_warehouse'))
        if not capacity or int(capacity) <= 0:
            flash("Capacity must be greater than 0", "danger")
            return redirect(url_for('admin.add_warehouse'))

        cursor = mysql.connection.cursor()

        cursor.execute("SELECT * FROM warehouses WHERE name=%s AND country=%s", (name, country))
        existing = cursor.fetchone()

        if existing:
            flash("Warehouse already exists!", "danger")
            return redirect(url_for('admin.add_warehouse'))
        cursor.execute("""
        INSERT INTO warehouses (name, address_line, country, city, state, postal_code, capacity_kg, operating_hours, is_active)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1)
        """, (name, address,country, city, state, postal_code, capacity, operating_hours))

        warehouse_id = cursor.lastrowid

        # 🔥 link with warehouse_staff
        cursor.execute("""
        INSERT INTO warehouse_staff (user_id, warehouse_id)
        VALUES (%s, %s)
        """, (session['user_id'], warehouse_id))

        if 'warehouse_ids' not in session: 
            session['warehouse_ids']=[]
        session['warehouse_ids'].append(warehouse_id)

        mysql.connection.commit()
        cursor.close()

        flash("Warehouse added successfully!", "success")
        return redirect(url_for('admin.list_warehouses'))

    return render_template('admin/add_warehouse.html')


@admin.route('/warehouses')
def list_warehouses():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    ids = get_ids()
    cursor = mysql.connection.cursor(DictCursor)

    if ids:
        placeholders = ','.join(['%s'] * len(ids))
        cursor.execute(f"SELECT * FROM warehouses WHERE id IN ({placeholders})", ids)
        warehouses = cursor.fetchall()
    else:
        warehouses = []

    cursor.close()
    return render_template('admin/warehouses.html', warehouses=warehouses)


# ================= CARRIERS =================

@admin.route('/carriers')
def list_carriers():
    ids = get_ids()
    cursor = mysql.connection.cursor(DictCursor)

    if ids:
        placeholders = ','.join(['%s'] * len(ids))
        cursor.execute(f"""
            SELECT * FROM carriers
            WHERE warehouse_id IN ({placeholders})
        """, ids)
        carriers = cursor.fetchall()
    else:
        carriers = []

    cursor.close()
    return render_template('admin/carriers.html', carriers=carriers)


@admin.route('/carriers/add', methods=['GET', 'POST'])
def add_carrier():
    ids = get_ids()
    cursor = mysql.connection.cursor(DictCursor)

    # get warehouses for dropdown
    if ids:
        placeholders = ','.join(['%s'] * len(ids))
        cursor.execute(f"SELECT id, name FROM warehouses WHERE id IN ({placeholders})", ids)
        warehouses = cursor.fetchall()
    else:
        warehouses = []

    if request.method == "POST":
        name = request.form.get('name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        service_type = request.form.get('service_type')
        warehouse_id = request.form.get('warehouse_id')

        cursor.execute("""
        INSERT INTO carriers (name, contact_email, contact_phone, service_type, is_active, warehouse_id)
        VALUES (%s, %s, %s, %s, 1, %s)
        """, (name, email, phone, service_type, warehouse_id))

        mysql.connection.commit()
        cursor.close()

        flash("Carrier added!", "success")
        return redirect(url_for('admin.list_carriers'))

    return render_template('admin/add_carrier.html', warehouses=warehouses)


# ================= VEHICLES =================

@admin.route('/vehicles')
def list_vehicles():
    ids = get_ids()
    cursor = mysql.connection.cursor(DictCursor)

    if ids:
        placeholders = ','.join(['%s'] * len(ids))
        cursor.execute(f"""
            SELECT v.* FROM vehicles v
            JOIN carriers c ON v.carrier_id = c.id
            WHERE c.warehouse_id IN ({placeholders})
        """, ids)
        vehicles = cursor.fetchall()
    else:
        vehicles = []

    cursor.close()
    return render_template('admin/vehicles.html', vehicles=vehicles)


@admin.route('/vehicles/add', methods=['GET', 'POST'])
def add_vehicle():
    ids = get_ids()
    cursor = mysql.connection.cursor(DictCursor)

    if ids:
        placeholders = ','.join(['%s'] * len(ids))
        cursor.execute(f"""
            SELECT id, name FROM carriers
            WHERE is_active=1 AND warehouse_id IN ({placeholders})
        """, ids)
        carriers = cursor.fetchall()
    else:
        carriers = []

    if request.method == "POST":
        carrier_id = request.form.get('carrier_id')
        vehicle_type = request.form.get('vehicle_type')
        capacity = request.form.get('capacity')

        if int(capacity) <= 0:
            flash("Capacity must be greater than 0", "danger")
            return redirect(url_for('admin.add_vehicle'))

        cursor.execute("""
        INSERT INTO vehicles (carrier_id, vehicle_type, capacity_kg, status)
        VALUES (%s, %s, %s, 'AVAILABLE')
        """, (carrier_id, vehicle_type, capacity))

        mysql.connection.commit()
        cursor.close()

        flash("Vehicle added!", "success")
        return redirect(url_for('admin.list_vehicles'))

    return render_template('admin/add_vehicle.html', carriers=carriers)



from datetime import datetime, timedelta

def estimate_delivery_date(pickup_city, delivery_city):
    city_distance = {

        ("Hyderabad", "Bangalore"): 570,

        ("Hyderabad", "Chennai"): 630,

        ("Bangalore", "Chennai"): 350,

        ("Bangalore", "Hyderabad"): 570,

        ("Chennai", "Hyderabad"): 630,

        ("Chennai", "Bangalore"): 350,

    }

    distance = city_distance.get((pickup_city, delivery_city), 500)

    days = max(1, distance // 50)

    return datetime.now().date() + timedelta(days=days)

def extract_city(address):

    parts = address.split(',')

    if len(parts) > 1:

        return parts[1].strip()

    return address

@admin.route('/shipments')

def shipments():

    cursor = mysql.connection.cursor()

    cursor.execute("SELECT * FROM shipment")

    shipments = cursor.fetchall()

    return render_template('admin/shipments.html', shipments=shipments)

@admin.route('/assign-shipment/<int:shipment_id>', methods=['GET','POST'])

def assign_shipment(shipment_id):

    if 'user_id' not in session:
        return redirect(url_for('auth.login'))
    ids = get_ids()
    cursor = mysql.connection.cursor(DictCursor)
    cursor.execute("""
                SELECT id,user_id, tracking_number, category,preferred_delivery_date, weight,
                       pickup_address, delivery_address, warehouse_id, dimensions
                FROM shipment
                WHERE id = %s
            """, (shipment_id,))
    shipment = cursor.fetchone()
    if not shipment:
        flash("Shipment not found", "danger")
        return redirect(url_for('admin.dashboard'))
    
    if ids:
        placeholders = ','.join(['%s'] * len(ids))
        cursor.execute(f"""
            SELECT * FROM carriers
            WHERE warehouse_id IN ({placeholders})
        """, ids)
        carriers = cursor.fetchall()
    else:
        carriers = []
    ids = get_ids()
    cursor = mysql.connection.cursor(DictCursor)

    if ids:
        placeholders = ','.join(['%s'] * len(ids))
        cursor.execute(f"""
            SELECT v.* FROM vehicles v
            JOIN carriers c ON v.carrier_id = c.id
            WHERE c.warehouse_id IN ({placeholders})
        """, ids)
        vehicles = cursor.fetchall()
    else:
        vehicles = []
    
    pickup_city = extract_city(shipment["pickup_address"])
    delivery_city = extract_city(shipment["delivery_address"])
    estimated_date = estimate_delivery_date(pickup_city, delivery_city)
    session["estimated_date"]=estimated_date
    if request.method=='POST':
        carrier_id = request.form.get('carrier_id')
        vehicle_id = request.form.get('vehicle_id')
        cursor = mysql.connection.cursor()
        try:
            cursor.execute("""
                SELECT user_id, tracking_number, category, weight,
                       pickup_address, delivery_address,
                        pickup_address_id ,delivery_address_id , 
                        warehouse_id,created_at, dimensions
                FROM shipment
                WHERE id = %s
            """, (shipment_id,))
            data = cursor.fetchone()
            print(data)
            print(carrier_id)
            print(vehicle_id)
            if not data:
                flash("Shipment not found", "danger")
                return redirect(url_for('admin.dashboard'))

            print(session["estimated_date"])
            cursor.execute("""
                INSERT INTO shipments (
                    tracking_number,
                    customer_id,
                    warehouse_id,
                    carrier_id,
                    vehicle_id,
                    pickup_address, 
                    delivery_address,
                    pickup_address_id,
                    delivery_address_id,
                    weight_kg,
                    dimensions_cm,
                    category,
                    status,
                    created_at,
                    estimated_delivery_date,
                    assigned_at
                )
                VALUES (%s, %s, %s,%s,%s, %s,%s, %s,%s,%s, %s, %s, %s,%s,  %s, %s)
            """, (
                data["tracking_number"], 
                session["user_id"], 
                data["warehouse_id"],  
                carrier_id,
                vehicle_id,
                data["pickup_address"],             
                data["delivery_address"],
                data["pickup_address_id"],
                data["delivery_address_id"],
                data["weight"],  
                data["dimensions"],  
                data["category"],
                'PICKED_UP',
                data["created_at"],  
                session["estimated_date"],
                datetime.now()
            ))
            cursor.execute("""
                UPDATE shipment
                SET status = 'PICKED_UP'
                WHERE id = %s
            """, (shipment_id,))
            mysql.connection.commit()
            flash("Shipment assigned with estimated delivery!", "success")
        except Exception as e:
            mysql.connection.rollback()
            print("ERROR:", e)
            flash("Assignment failed", "danger")
        finally:
            cursor.close()
    
    return render_template('admin/assign_shipment.html',estimated_date=session["estimated_date"],shipment=shipment,vehicles=vehicles,carriers=carriers)



@admin.route('/update_shipment/<int:shipment_id>', methods=['POST'])

def update_shipment(shipment_id):
    cursor = db.connection.cursor()
    try:
        new_status = request.form.get('status')
        allowed_status = ['IN_TRANSIT', 'DELIVERED']
        if new_status not in allowed_status:
            flash("Invalid status update", "danger")
            return redirect(url_for('admin.list_shipments'))
        cursor.execute(
            "SELECT status FROM shipment WHERE id=%s FOR UPDATE",
            (shipment_id,)
        )
        result = cursor.fetchone()
        if not result:
            flash("Shipment not found", "danger")
            return redirect(url_for('admin.list_shipments'))
        current_status = result[0]
        if current_status == 'DELIVERED':
            flash("Delivered shipment cannot be modified", "warning")
            return redirect(url_for('admin.list_shipments'))
        if current_status == 'REJECTED':
            flash("Rejected shipment cannot be updated", "warning")
            return redirect(url_for('admin.list_shipments'))
        if current_status == 'PENDING' and new_status == 'DELIVERED':
            flash("Assign and move to IN_TRANSIT before delivery", "warning")
            return redirect(url_for('admin.list_shipments'))
        if current_status == new_status:
            flash("Shipment already in this status", "info")
            return redirect(url_for('admin.list_shipments'))
        cursor.execute("""
            UPDATE shipment
            SET status=%s
            WHERE id=%s
        """, (new_status, shipment_id))
        db.connection.commit()
        flash("Shipment status updated successfully", "success")
    except Exception as e:
        db.connection.rollback()
        print("Error:", e)
        flash("Something went wrong", "danger")
    finally:
        cursor.close()

    return redirect(url_for('admin.list_shipments'))

def find_nearest_warehouse(cursor, city, rejected=[]):
    query = """
    SELECT id FROM warehouses
    WHERE LOWER(city) = LOWER(%s) AND is_active = 1
    """
    cursor.execute(query, (city,))
    warehouses = cursor.fetchall()
    for w in warehouses:
        if w['id'] not in rejected:
            return w['id']
    return None

@admin.route('/reject-shipment/<int:id>', methods=['POST'])
def reject_shipment(id):
   cursor = mysql.connection.cursor()

   cursor.execute("""
       SELECT warehouse_id, rejected_warehouses,pickup_address
       FROM shipment WHERE id=%s
   """, (id,))
   data = cursor.fetchone()
   pickup_addr=data["pickup_address"]
   rejected = json.loads(data["rejected_warehouses"] or "[]")
   rejected.append(data["warehouse_id"])
   city=extract_city(pickup_addr)


   new_wh = find_nearest_warehouse(cursor, city, rejected)

   if not new_wh:
       flash("No warehouse available", "danger")
       cursor.execute("""
       UPDATE shipment
       SET warehouse_id=%s,
           rejected_warehouses=%s,
           status='PENDING'
       WHERE id=%s
       """, (new_wh, json.dumps(rejected), id))
       cursor.execute("""
       UPDATE shipments
       SET warehouse_id=%s,
           status='PENDING'
       WHERE id=%s
       """, (new_wh, id))
       return redirect(url_for('admin.dashboard'))

   cursor.execute("""
       UPDATE shipment
       SET warehouse_id=%s,
           rejected_warehouses=%s,
           status='PENDING'
       WHERE id=%s
   """, (new_wh, json.dumps(rejected), id))
   cursor.execute("""
       UPDATE shipments
       SET warehouse_id=%s,
           status='PENDING'
       WHERE id=%s
   """, (new_wh, id))

   mysql.connection.commit()
   cursor.close()

   flash("Reassigned successfully", "warning")
   return redirect(url_for('admin.shipments'))
# from datetime import datetime

# @admin.route('/assign-shipment/<int:shipment_id>', methods=['POST'])
# def assign_shipment(shipment_id):

#    if 'admin_id' not in session:
#        return redirect(url_for('auth.login'))

#    carrier_id = request.form.get('carrier_id')
#    vehicle_id = request.form.get('vehicle_id')

#    cursor = mysql.connection.cursor()

#    try:
#        cursor.execute("""
#            SELECT user_id, tracking_number, package_type, weight,
#                   pickup_address, delivery_address, warehouse_id
#            FROM shipment
#            WHERE id = %s
#        """, (shipment_id,))

#        data = cursor.fetchone()

#        if not data:
#            flash("Shipment request not found", "danger")
#            return redirect(url_for('admin.dashboard'))

#        cursor.execute("""
#            INSERT INTO shipments (
#                tracking_number,
#                customer_id,
#                pickup_address,
#                delivery_address,
#                warehouse_id,
#                carrier_id,
#                vehicle_id,
#                weight_kg,
#                status,
#                assigned_at
#            )
#            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'ASSIGNED', %s)
#        """, (
#            data[1],   
#            data[0],   
#            data[4],      
#            data[5],
#            data[6],  
#            carrier_id,
#            vehicle_id,
#            data[3],   
#            datetime.now()
#        ))

#        cursor.execute("""
#            UPDATE shipment
#            SET status = 'ASSIGNED'
#            WHERE id = %s
#        """, (shipment_id,))

#        mysql.connection.commit()

#        flash("Shipment assigned and moved successfully!", "success")

#    except Exception as e:
#        mysql.connection.rollback()
#        print("ERROR:", e)
#        flash("Assignment failed", "danger")

#    finally:
#        cursor.close()

#    return redirect(url_for('admin.assign_shipment'))








# from flask import render_template,session,redirect,url_for,flash,request,jsonify,Blueprint,Response
# from app.admin import admin
# from app import mysql
# from MySQLdb.cursors import DictCursor
# import time

# # @admin.route('/warehouses')
# # def list_warehouses():
# #     if 'user_id' not in session:
# #         return redirect(url_for('auth.login'))
# #     cursor=mysql.connection.cursor(DictCursor)
# #     cursor.execute("Select * from warehouses")
# #     warehouses=cursor.fetchall()
# #     cursor.close()
# #     print(f"{len(warehouses)}")
# #     return render_template('admin/warehouses.html',warehouses=warehouses)
# @admin.route('/warehouses/add_warehouse', methods=['GET', 'POST'])
# def add_warehouse():
#     if 'user_id' not in session:
#         return redirect(url_for('auth.login'))

#     if request.method == "POST":
#         name = request.form.get('name')
#         operating_hours = request.form.get('operating_hours')
#         address = request.form.get('address')
#         city = request.form.get('city')
#         state = request.form.get('state')
#         pincode = request.form.get('pincode')
#         capacity = request.form.get('capacity')
#         if not capacity or int(capacity) <= 0:
#             flash("Capacity must be greater than 0", "danger")
#             return redirect(url_for('admin.add_warehouse'))
#         cursor = mysql.connection.cursor()
#         try:
#             cursor.execute("SELECT * FROM warehouses WHERE name=%s AND city=%s",(name, city))
#             existing = cursor.fetchone()
#             if existing:
#                 flash("Warehouse already exists in this city!", "danger")
#                 return redirect(url_for('admin.add_warehouse'))   
#             cursor.execute("INSERT INTO warehouses (name, address_line, city, state, postal_code, capacity_kg, operating_hours, is_active)VALUES (%s, %s, %s, %s, %s, %s, %s, 1)", (name, address, city, state, pincode, capacity, operating_hours))
#             mysql.connection.commit()
#             flash("Warehouse added successfully!", "success")
#             return redirect(url_for('admin.list_warehouses'))
#         except Exception as e:
#             print(f"Error: {e}")
#             flash("Something went wrong!", "danger")
#         finally:
#             cursor.close()
#     return render_template('admin/add_warehouse.html')

# @admin.route('/warehouses')
# def list_warehouses():
#     if 'user_id' not in session:
#         return redirect(url_for('auth.login'))
#     cursor = mysql.connection.cursor(DictCursor)
#     cursor.execute("SELECT * FROM warehouses")
#     warehouses = cursor.fetchall()
#     cursor.close()
#     return render_template('admin/warehouses.html', warehouses=warehouses)

# @admin.route('/carriers')
# def list_carriers():
#     cursor = mysql.connection.cursor(DictCursor)
#     ids=tuple(session['warehouse_ids'])
#     cursor.execute(f"""SELECT * FROM carriers where warehouse_id in {ids}
#     """)
#     carriers = cursor.fetchall()
#     cursor.close()
#     return render_template('admin/carriers.html', carriers=carriers)

# @admin.route('/carriers')
# def manage_carriers():
#     if 'user_id' not in session or session.get('role','').lower()!='staff':
#         return redirect(url_for('auth.login'))
#     cursor=mysql.connection.cursor()
#     ids=tuple(session['warehouse_ids'])
#     cursor.execute(f"""SELECT * FROM carriers where warehouse_id in {ids}
#     """)
#     carriers=cursor.fetchall()
#     return render_template('admin/carriers.html',carriers=carriers)

# @admin.route('/carriers/add', methods=['GET', 'POST'])
# def add_carrier():
#     if request.method == "POST":
#         name = request.form.get('name')
#         email = request.form.get('email')
#         phone = request.form.get('phone')
#         service_type = request.form.get('service_type')
#         warehouse_id=request.form.get('warehouse_id')
#         cursor = mysql.connection.cursor()
#         cursor.execute("INSERT INTO carriers (name, contact_email, contact_phone, service_type, warehouse_id, is_active)VALUES (%s, %s, %s, %s, %s, 1)", (name, email, phone, service_type, warehouse_id))
#         mysql.connection.commit()
#         cursor.close()
#         flash("Carrier added!", "success")
#         return redirect(url_for('admin.manage_carriers'))
#     return render_template('admin/add_carrier.html')

# @admin.route('/vehicles')
# def list_vehicles():
#     cursor = mysql.connection.cursor(DictCursor)
#     ids=tuple(session['warehouse_ids'])
#     cursor.execute(f"""SELECT v.* FROM vehicles v join carriers c on v.carrier_id=c.id where c.warehouse_id in {ids}""")
#     vehicles = cursor.fetchall()
#     cursor.close()
#     return render_template('admin/vehicles.html', vehicles=vehicles)

# @admin.route('/vehicles')
# def manage_vehicles():
#     if 'user_id' not in session or session.get('role','').lower()!='staff':
#         return redirect(url_for('auth.login'))
#     cursor=mysql.connection.cursor()
#     cursor.execute("select * from vehicles")
#     carriers=cursor.fetchall()
#     return render_template('admin/vehicles.html',vehicles=vehicles)

# @admin.route('/vehicles/add', methods=['GET', 'POST'])
# def add_vehicle():
#     cursor=mysql.connection.cursor(DictCursor)
#     cursor.execute("SELECT id,name FROM carriers WHERE is_active=1")
#     carriers=cursor.fetchall()
#     if request.method == "POST":
#         carrier_id = request.form.get('carrier_id')
#         vehicle_type = request.form.get('vehicle_type')
#         capacity = request.form.get('capacity')
#         if int(capacity) <= 0:
#             flash("Capacity must be greater than 0", "danger")
#             return redirect(url_for('admin.add_vehicle'))
#         cursor.execute("INSERT INTO vehicles (carrier_id, vehicle_type, capacity_kg, status)VALUES (%s, %s, %s, 'AVAILABLE')", (carrier_id, vehicle_type, capacity))
#         mysql.connection.commit()
#         cursor.close()
#         flash("Vehicle added!", "success")
#         return redirect(url_for('admin.list_vehicles'))
#     cursor.close()
#     return render_template('admin/add_vehicle.html',carriers=carriers)

# if session.get('role') != 'STAFF':
#     flash("Unauthorized access", "danger")
#     return redirect(url_for('auth.login'))

cache = {}
CACHE_TIMEOUT = 300
@admin.route('/dashboard')
def dashboard():
    if 'user_id' not in session or session.get('role', '').lower() != 'staff':
        return redirect(url_for('auth.login'))
    current_time = time.time()
    # ✅ CACHE CHECK
    if 'data' in cache and current_time - cache['time'] < CACHE_TIMEOUT:
        return render_template("admin/dashboard.html", **cache['data'])
    cursor = mysql.connection.cursor(DictCursor)
    # 🔹 Active shipments
    cursor.execute("SELECT COUNT(*) as count FROM shipments WHERE status <> 'DELIVERED'")
    active = cursor.fetchone()['count']
    # 🔹 Pending assignments
    cursor.execute("SELECT COUNT(*) as count FROM shipments WHERE status = 'PENDING'")
    pending = cursor.fetchone()['count']
    # 🔹 Deliveries today
    cursor.execute("""
        SELECT COUNT(*) as count FROM shipments
        WHERE DATE(delivered_at) = CURDATE()
    """)
    today = cursor.fetchone()['count']
    # 🔹 Delayed shipments
    cursor.execute("""
        SELECT COUNT(*) as count FROM shipments
        WHERE estimated_delivery_date < CURDATE()
        AND status <> 'DELIVERED'
    """)
    delayed = cursor.fetchone()['count']
    cursor.execute("select id,name from warehouses")
    warehouses=cursor.fetchall()
    cursor.close()
    data = {
        "active": active,
        "pending": pending,
        "today": today,
        "delayed": delayed,
        "warehouses": warehouses
    }
    # ✅ SAVE CACHE
    cache['data'] = data
    cache['time'] = current_time
    return render_template("admin/dashboard.html", **data)
# 📊 CHART DATA ROUTE
@admin.route('/dashboard/chart-data')
def chart_data():
    cursor = mysql.connection.cursor(DictCursor)
    # 🔹 Bar chart (last 30 days)
    cursor.execute("""
        SELECT w.name, COUNT(s.id) as total
        FROM shipments s
        JOIN warehouses w ON s.warehouse_id = w.id
        WHERE s.created_at >= CURDATE() - INTERVAL 30 DAY
        GROUP BY w.name
    """)
    bar_data = cursor.fetchall()
    # 🔹 Line chart (last 7 days)
    cursor.execute("""
        SELECT DATE(created_at) as date, COUNT(*) as total
        FROM shipments
        WHERE created_at >= CURDATE() - INTERVAL 7 DAY
        GROUP BY DATE(created_at)
    """)
    line_data = cursor.fetchall()
    cursor.close()
    return jsonify({
        "bar_labels": [row['name'] for row in bar_data],
        "bar_values": [row['total'] for row in bar_data],
        "line_labels": [str(row['date']) for row in line_data],
        "line_values": [row['total'] for row in line_data]
    })
# 📥 CSV EXPORT
@admin.route('/export-csv')

def export_csv():
    cursor = mysql.connection.cursor(DictCursor)
    # 🔹 Get filters from URL
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    status = request.args.get('status')
    warehouse_id = request.args.get('warehouse_id')
    query = """
        SELECT s.id, s.tracking_number, s.status, w.name as warehouse
        FROM shipments s
        JOIN warehouses w ON s.warehouse_id = w.id
        WHERE 1=1
    """
    params = []
    # 🔥 Apply filters dynamically
    if start_date and end_date:
        query += " AND DATE(s.created_at) BETWEEN %s AND %s"
        params.extend([start_date, end_date])
    if status:
        query += " AND s.status = %s"
        params.append(status)
    if warehouse_id:
        query += " AND s.warehouse_id = %s"
        params.append(warehouse_id)
    cursor.execute(query, params)
    rows = cursor.fetchall()
    cursor.close()
    # 🔹 Generate CSV
    def generate():
        yield "ID,Tracking Number,Status,Warehouse\n"
        for row in rows:
            yield f"{row['id']},{row['tracking_number']},{row['status']},{row['warehouse']}\n"
    return Response(
        generate(),
        mimetype='text/csv',
        headers={"Content-Disposition": "attachment; filename=filtered_shipments.csv"}
    )


@admin.route('/warehouses')
def manage_warehouses():
    return "<h1>Warehouse Management page.</h1>"

@admin.route('/vehicles/edit/<int:id>', methods=['GET', 'POST'])
def edit_vehicle(id):
    cursor = mysql.connection.cursor(DictCursor)
    # GET vehicle data
    cursor.execute("SELECT * FROM vehicles WHERE id=%s", (id,))
    vehicle = cursor.fetchone()
    if request.method == 'POST':
        vehicle_type = request.form.get('vehicle_type')
        capacity = request.form.get('capacity')
        status = request.form.get('status')
        if not capacity or int(capacity) <= 0:
            flash("Capacity must be greater than 0", "danger")
            return redirect(request.url)
        cursor.execute("""
            UPDATE vehicles 
            SET vehicle_type=%s, capacity_kg=%s, status=%s
            WHERE id=%s
        """, (vehicle_type, capacity, status, id))
        mysql.connection.commit()
        flash("Vehicle updated successfully!", "success")
        return redirect(url_for('admin.list_vehicles'))
    return render_template('admin/edit_vehicle.html', vehicle=vehicle)

@admin.route('/vehicles/delete/<int:id>', methods=['POST'])
def delete_vehicle(id):
    cursor = mysql.connection.cursor()
    cursor.execute("DELETE FROM vehicles WHERE id=%s", (id,))
    mysql.connection.commit()
    flash("Vehicle deleted successfully!", "success")
    return redirect(url_for('admin.list_vehicles'))


@admin.route('/warehouses/edit/<int:id>', methods=['GET', 'POST'])
def edit_warehouse(id):
    cursor = mysql.connection.cursor(DictCursor)
    cursor.execute("SELECT * FROM warehouses WHERE id=%s", (id,))
    warehouse = cursor.fetchone()
    if request.method == 'POST':
        name = request.form.get('name')
        address = request.form.get('address')
        city = request.form.get('city')
        state = request.form.get('state')
        country=request.form.get('country')
        pincode = request.form.get('pincode')
        capacity = request.form.get('capacity')
        operating_hours = request.form.get('operating_hours')
        #print(request.form.get('operating_hours'))
        is_active= request.form.get('is_active')
        is_active=1 if is_active=='on' else 0
        if not capacity or int(capacity) <= 0:
            flash("Capacity must be greater than 0", "danger")
            return redirect(request.url)

        cursor.execute("""
            UPDATE warehouses 
            SET name=%s, address_line=%s, operating_hours=%s, city=%s,country=%s, state=%s, postal_code=%s, capacity_kg=%s ,is_active=%s
            WHERE id=%s
        """, (name, address, operating_hours, city,country, state, pincode, capacity,is_active, id))
        mysql.connection.commit()
        flash("Warehouse updated successfully!", "success")
        return redirect(url_for('admin.list_warehouses'))
    return render_template('admin/edit_warehouse.html', warehouse=warehouse)

@admin.route('/warehouses/delete/<int:id>', methods=['POST'])

def delete_warehouse(id):
    cursor = mysql.connection.cursor()
    cursor.execute("select * from carriers where warehouse_id=%s",(id,))
    if cursor.fetchone():
        flash("Cannot delete warehouse with carriers!","danger")
        return redirect(url_for('admin.list_warehouses'))
    cursor.execute("DELETE FROM warehouse_staff WHERE warehouse_id=%s", (id,))
    cursor.execute("DELETE FROM warehouses WHERE id=%s", (id,))
    mysql.connection.commit()
    flash("Warehouse deleted successfully!", "success")
    return redirect(url_for('admin.list_warehouses'))

@admin.route('/carriers/edit/<int:id>', methods=['GET', 'POST'])
def edit_carrier(id):
    cursor = mysql.connection.cursor(DictCursor)
    cursor.execute("SELECT * FROM carriers WHERE id=%s", (id,))
    carrier = cursor.fetchone()
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        service_type = request.form.get('service_type')
        is_active= request.form.get('is_active')
        is_active=1 if is_active=='on' else 0
        cursor.execute("""
            UPDATE carriers 
            SET name=%s, contact_email=%s, contact_phone=%s, service_type=%s, is_active=%s
            WHERE id=%s
        """, (name, email, phone, service_type,is_active, id))
        mysql.connection.commit()
        flash("Carrier updated successfully!", "success")
        return redirect(url_for('admin.list_carriers'))
    return render_template('admin/edit_carrier.html', carrier=carrier)

@admin.route('/carriers/delete/<int:id>', methods=['POST'])
def delete_carrier(id):
    cursor = mysql.connection.cursor()
    cursor.execute("SELECT * FROM vehicles WHERE carrier_id=%s", (id,))
    vehicle = cursor.fetchone()
    if vehicle:
        flash("Cannot delete carrier assigned to vehicles", "danger")
        return redirect(url_for('admin.manage_carriers'))
    cursor.execute("DELETE FROM carriers WHERE id=%s", (id,))
    mysql.connection.commit()
    flash("Carrier deleted successfully!", "success")
    return redirect(url_for('admin.list_carriers'))

    cursor = mysql.connection.cursor()

