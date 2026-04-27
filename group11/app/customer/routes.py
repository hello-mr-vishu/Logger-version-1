import re
from flask import render_template,session,flash,redirect,request,url_for,jsonify
from . import customer
import random
from app import mysql
from pymysql.cursors import DictCursor
import requests
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
import requests, json
from math import radians, cos, sin, acos
import random
from datetime import datetime

def generate_tracking_number():
    date_part=datetime.now().strftime("%Y%m%d")
    random_part=random.randint(10000,99999)
    return f"LF-{date_part}-{random_part}"


def generate_unique_tracking(cursor):
    while True:
        tn = generate_tracking_number()
        cursor.execute("SELECT id FROM shipments WHERE tracking_number=%s", (tn,))
        if not cursor.fetchone():
            return tn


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

def get_or_create_address(cursor, user_id, street, city, state, pincode, country):
    # Check if address already exists
    cursor.execute("""
        SELECT id FROM addresses 
        WHERE user_id=%s AND street=%s AND city=%s AND state=%s AND postal_code=%s AND country=%s
    """, (user_id, street, city, state, pincode,country))
    existing = cursor.fetchone()
    if existing:
        return existing['id']  # already exists
    # Insert new address
    cursor.execute("""
        INSERT INTO addresses (user_id, street, city, state, postal_code, country)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (user_id, street, city, state, pincode, country))
    return cursor.lastrowid

@customer.route('/create-shipment', methods=['GET', 'POST'])
def create_shipment():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    user_id = session['user_id']
    cursor = mysql.connection.cursor()

    cursor.execute("SELECT id, city, street FROM addresses WHERE user_id=%s", (user_id,))
    saved_addresses = cursor.fetchall()

    if request.method == 'POST':
        category = request.form.get('category')
        weight = request.form.get('weight')
        length=request.form.get('length')
        width=request.form.get('width')
        height=request.form.get('height')
        preferred_delivery_date=request.form.get('preferred_delivery_date')
        dimensions=json.dumps({
            "length":float(length),
            "width":float(width),
            "height":float(height)
        })
        pickup_address_id = request.form.get('pickup_address_id')
        
        if pickup_address_id:
            cursor.execute("""
            SELECT street, city, state, postal_code
            FROM addresses
            WHERE id = %s
            """, (pickup_address_id,))
            addr = cursor.fetchone()
            
            if not addr:
                flash("Invalid saved address", "danger")
                return redirect(url_for('customer.create_shipment'))
            
            session["pickup_city"]= addr["city"]
            pickup_addr = f"{addr["street"]}, {addr["city"]}, {addr["state"]} - {addr["postal_code"]}"
            
        else:
            pickup_city = request.form.get('pickup_city')
            pickup_state = request.form.get('pickup_state')
            pickup_street = request.form.get('pickup_street')
            pickup_pincode = request.form.get('pickup_postal_code')
            pickup_country = request.form.get('pickup_country')
            if not (pickup_street and pickup_city and pickup_state and pickup_pincode):
                flash("Please fill all pickup address fields", "danger")
                return redirect(url_for('customer.create_shipment'))
            session["pickup_city"]=pickup_city
            pickup_address_id = get_or_create_address(
                cursor, user_id,
                pickup_street, pickup_city, pickup_state, pickup_pincode, pickup_country
            )
            pickup_addr = f"{pickup_street}, {pickup_city}, {pickup_state} - {pickup_pincode}"
          
        
        delivery_address_id = request.form.get('delivery_address_id')
        
        if delivery_address_id:
            cursor.execute("""
            SELECT street, city, state, postal_code
            FROM addresses
            WHERE id = %s
            """, (delivery_address_id,))
            addr = cursor.fetchone()
            if not addr:
                flash("Invalid delivery address", "danger")
                return redirect(url_for('customer.create_shipment'))
            delivery_addr = f"{addr["street"]}, {addr["city"]}, {addr["state"]} - {addr["postal_code"]}"
          
        else:
            delivery_city = request.form.get('delivery_city')
            delivery_state = request.form.get('delivery_state')
            delivery_street = request.form.get('delivery_street')
            delivery_pincode = request.form.get('delivery_postal_code')
            delivery_country = request.form.get('delivery_country')
            if not (delivery_street and delivery_city and delivery_state and delivery_pincode):
                flash("Please fill all delivery address fields", "danger")
                return redirect(url_for('customer.create_shipment'))
            delivery_address_id = get_or_create_address(
                cursor, user_id,
                delivery_street, delivery_city, delivery_state, delivery_pincode, delivery_country
            )
            delivery_addr = f"{delivery_street}, {delivery_city}, {delivery_state} - {delivery_pincode}"
        if pickup_addr.strip().lower() == delivery_addr.strip().lower():
            flash("Pickup and Delivery address cannot be the same!", "danger")
            return redirect(url_for('customer.create_shipment'))


    #    if pickup_addr == delivery_addr:
    #        flash("Pickup and delivery cannot be same", "danger")
    #        return render_template('customer/create_shipment.html', addresses=saved_addresses)

        warehouse_id=find_nearest_warehouse(cursor, session["pickup_city"], [])
        try:
            if not warehouse_id:
                flash("No warehouses found","danger")
                return redirect(url_for('customer.create_shipment'))
            print(warehouse_id)
            tracking_number = generate_unique_tracking(cursor)
            print(tracking_number)
            if not tracking_number:
                flash("FedEx failed", "danger")
                return redirect(url_for('customer.create_shipment'))
            query = """
            INSERT INTO shipment
            (user_id, tracking_number, category,preferred_delivery_date, weight,
            pickup_address, delivery_address,pickup_address_id,delivery_address_id,
            warehouse_id, dimensions,rejected_warehouses, status)

            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'PENDING')
            """

            cursor.execute(query, (
               user_id, tracking_number, category,preferred_delivery_date, weight,
               pickup_addr, delivery_addr,pickup_address_id,delivery_address_id,warehouse_id,dimensions,
               
               json.dumps([])
            ))

            mysql.connection.commit()

            flash(f"Shipment created! Tracking: {tracking_number}", "success")
            return redirect(url_for('customer.dashboard'))
        except Exception as e:
            mysql.connection.rollback()
            print("ERROR:",e)
            flash("Error creating shipment", "danger")
    
    cursor.close()
    return render_template('customer/create_shipment.html', addresses=saved_addresses)

@customer.route('/shipments')
def shipments():
    cursor = mysql.connection.cursor()
    cursor.execute("SELECT * FROM shipment")
    shipments = cursor.fetchall()
    return render_template('customer/shipments.html', shipments=shipments)









@customer.route('/profile')
def profile():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))
    return render_template('customer/profile.html',user_email=session.get('email'),user_role=session.get('role'))
@customer.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))
    user_id = session['user_id']
    cursor = mysql.connection.cursor(DictCursor)
    cursor.execute("SELECT name,email FROM users WHERE id = %s", (user_id,))
    user_info = cursor.fetchone()
    cursor.execute("SELECT * FROM addresses WHERE user_id = %s", (user_id,))
    addresses = cursor.fetchall()
    cursor.execute("SELECT * FROM shipments WHERE customer_id = %s ORDER BY id DESC", (user_id,))
    shipments = cursor.fetchall()
    cursor.close()
    return render_template('customer/dashboard.html', 
                           user=user_info, 
                           addresses=addresses, 
                           shipments=shipments)
@customer.route('/customer/addresses')
def addresses():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))
    cursor=mysql.connection.cursor(DictCursor)
    cursor.execute("select * from addresses where user_id=%s order by is_default desc",(session['user_id'],))
    user_addresses=cursor.fetchall()
    cursor.close()
    return render_template('customer/addresses.html',addresses=user_addresses)
@customer.route('/api/customer/add-address',methods=['GET','POST'])
def add_address():
    indian_states=["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh","Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jharkhand","Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra",
    "Manipur","Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab","Rajasthan", "Sikkim",
    "Tamil Nadu", "Telangana", "Tripura","Uttar Pradesh", "Uttarakhand", "West Bengal",
    "Andaman and Nicobar Islands", "Chandigarh", "Dadra and Nagar Haveli and Daman and Diu","Delhi",
    "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry"]
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))
    if request.method=="POST":
        label=request.form.get('label').strip().title()
        street=request.form.get('street').strip().title()
        city=request.form.get('city').strip().title()
        state=request.form.get('state')
        postal_code=request.form.get('postal_code').strip().title()
        country="India"
        is_default=1 if request.form.get('is_default') else 0
        user_id=session['user_id']
        if not re.match(r"^[1-9][0-9]{5}$",postal_code):
            flash("Invalid Postal Code! Must be 6 digits.and not start with 0","danger")
            return render_template('customer/add_address.html')
        cursor=mysql.connection.cursor()
        try:
            cursor=mysql.connection.cursor()
            if is_default==1:
                cursor.execute('update addresses set is_default=0 where user_id=%s',(user_id,))
            cursor.execute("insert into addresses(user_id,label,street,city,state,postal_code,country,is_default) values (%s,%s,%s,%s,%s,%s,%s,%s)",(user_id,label,street,city,state,postal_code,country,is_default))
            mysql.connection.commit()
            flash("Address saved successfully!","success")
            return redirect(url_for('customer.addresses'))
        except Exception as e:
            print(f"Error:{e}")
            flash("Could not save address.Please try again.","danger")
        finally:
            cursor.close()
    return render_template('customer/add_address.html',states=indian_states)
@customer.route('/api/customer/addresses/delete-address/<int:id>',methods=['GET','POST'])
def delete_address(id):
    cursor=mysql.connection.cursor()
    cursor.execute("select count(*) c from shipment where delivery_address_id=%s and status in ('Pending','In Transit')",(id,))
    count=cursor.fetchone()["c"]
    if count>0:
        cursor.close()
        flash("Cannot delete address! It is currently linked to active shipment.",'danger')
        return redirect(url_for('customer.addresses'))
    cursor.execute("delete from addresses where id=%s",(id,))
    mysql.connection.commit()
    cursor.close()
    flash("Address deleted successfully.","success")
    return redirect(url_for('customer.addresses'))
@customer.route('/api/customer/addresses/update-address/<int:id>',methods=['GET','POST'])
def update_address(id):
    indian_states=["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh","Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jharkhand","Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra",
    "Manipur","Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab","Rajasthan", "Sikkim",
    "Tamil Nadu", "Telangana", "Tripura","Uttar Pradesh", "Uttarakhand", "West Bengal",
    "Andaman and Nicobar Islands", "Chandigarh", "Dadra and Nagar Haveli and Daman and Diu","Delhi",
    "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry"]
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))
    cursor=mysql.connection.cursor(DictCursor)
    cursor.execute("select * from addresses where id=%s and user_id=%s",(id,session['user_id']))
    address=cursor.fetchone()
    if not address:
        flash("Address not found","danger")
        return redirect(url_for('customer.addresses'))
    if request.method=="POST":
        print("hi")
        label=request.form.get('label').strip().title()
        street=request.form.get('street').strip().title()
        city=request.form.get('city').strip().title()
        state=request.form.get('state')
        postal_code=request.form.get('postal_code').strip().title()
        country="India"
        is_default=1 if request.form.get('is_default') else 0
        user_id=session['user_id']
        if not re.match(r"^[1-9][0-9]{5}$",postal_code):
            flash("Invalid Indian Postal Code! Must be 6 digits.and not start with 0","danger")
            return render_template('customer/update_address.html')
        cursor=mysql.connection.cursor(DictCursor)
        try:
            cursor=mysql.connection.cursor(DictCursor)
            if is_default==1:
                cursor.execute('update addresses set is_default=0 where user_id=%s',(user_id,))
            cursor.execute("update addresses set label=%s,street=%s,city=%s,state=%s,postal_code=%s,country=%s,is_default=%s where user_id=%s and id=%s",(label,street,city,state,postal_code,country,is_default,user_id,id))
            mysql.connection.commit()
            flash("Address updated successfully!","success")
            return redirect(url_for('customer.addresses'))
        except Exception as e:
            print(f"Error:{e}")
            flash("Could not save address.Please try again.","danger")
        finally:
            cursor.close() 
        return redirect(url_for('customer.dashboard'))
    
    return render_template('customer/update_address.html',address=address,states=indian_states)


@customer.route('/track', methods=['GET'])

def track_shipment():
    shipment = None
    events = []
    tracking_number = request.args.get('tracking_number')
    if tracking_number:
        cursor = mysql.connection.cursor(DictCursor)
        # 1️⃣ CHECK IN shipments (assigned)
        cursor.execute("""
            SELECT s.*,
                    c.name AS carrier_name,
                    pa.city AS pickup_city,
                    pa.state AS pickup_state,
                    da.city AS delivery_city,
                    da.state AS delivery_state
            FROM shipments s
            LEFT JOIN carriers c ON s.carrier_id = c.id
            LEFT JOIN addresses pa ON s.pickup_address_id = pa.id
            LEFT JOIN addresses da ON s.delivery_address_id = da.id
            WHERE s.tracking_number = %s
        """, (tracking_number,))
        shipment = cursor.fetchone()

        # 2️⃣ IF NOT FOUND → CHECK REQUEST TABLE
        if not shipment:
            cursor.execute("""
                SELECT sr.*,
                        pa.city AS pickup_city,
                        pa.state AS pickup_state,
                        da.city AS delivery_city,
                        da.state AS delivery_state
                FROM shipment sr
                LEFT JOIN addresses pa ON sr.pickup_address_id = pa.id
                LEFT JOIN addresses da ON sr.delivery_address_id = da.id
                WHERE sr.tracking_number = %s
            """, (tracking_number,))       
            shipment = cursor.fetchone()
            if shipment:
                shipment['status'] = "PENDING"
                shipment['carrier_name'] = "Not Assigned"
                #add default event
                events = [{
                    "new_status":"PENDING",
                    "created_at":shipment.get("created_at",datetime.utcnow().date())
                }]

        # 3️⃣ IF FOUND IN shipments → GET EVENTS
        else:
            cursor.execute("""
                SELECT new_status, created_at
                FROM shipment_events
                WHERE shipment_id = %s
                ORDER BY created_at ASC
            """, (shipment['id'],))
            
            events = cursor.fetchall()

            if events:
                shipment['status'] = events[-1]['new_status']

        cursor.close()



    # shipment = None
    # events = []
    # tracking_number = request.args.get('tracking_number')
    # if tracking_number:
    #     cursor = mysql.connection.cursor(DictCursor)
    #     cursor.execute("""
    #         SELECT s.*,
    #                c.name AS carrier_name,
    #                pa.city AS pickup_city,
    #                pa.state AS pickup_state,
    #                da.city AS delivery_city,
    #                da.state AS delivery_state
    #         FROM shipments s
    #         LEFT JOIN carriers c ON s.carrier_id = c.id
    #         LEFT JOIN addresses pa ON s.pickup_address_id = pa.id
    #         LEFT JOIN addresses da ON s.delivery_address_id = da.id
    #         WHERE s.tracking_number = %s
    #     """, (tracking_number,))
    #     shipment = cursor.fetchone()
    #     if shipment:
    #         # 🔹 GET EVENTS
    #         cursor.execute("""
    #             SELECT new_status, created_at
    #             FROM shipment_events
    #             WHERE shipment_id = %s
    #             ORDER BY created_at ASC
    #         """, (shipment['id'],))
    #         events = cursor.fetchall()
    #         # 🔥 VERY IMPORTANT FIX: USE LATEST EVENT STATUS
    #         if events:
    #             shipment['status'] = events[-1]['new_status']
    #     cursor.close()
    return render_template(
        'customer/tracking.html',
        shipment=shipment,
        events=events,
        tracking_number=tracking_number,
        now=datetime.utcnow().date()
    )






# @customer.route('/api/customer/addresses/delete_address/<int:id>'
# ,methods=['POST'])


# def delete_address(id):
#     cursor=mysql.connection.cursor(MySQLdb.cursors.DictCursor)
#     cursor.execute("select id from shipments where address_id=%s and status not in ('Delivered','Cancelled')",(id,))
#     active_shipment=cursor.fetchone()
#     if active_shipment:
#         flash("Error: Cannot delete address linked to an active shipment!","danger")
#     else:
#         cursor.execute("delete from addresses where id=%s and user_id=%s",(id,session['user_id']))
#         mysql.connection.commit()
#         flash("Address deleted successfully.","success")
#     return redirect(url_for('customer.addresses'))


# @customer.route('/create-shipment', methods=['GET', 'POST'])
# def create_shipment():
#     if 'user_id' not in session:
#         return redirect(url_for('auth.login'))
#     user_id = session['user_id']
#     cursor = mysql.connection.cursor(DictCursor)
#     cursor.execute("SELECT id, label, city, street FROM addresses WHERE user_id = %s", (user_id,))
#     saved_addresses = cursor.fetchall()
#     if request.method == 'POST':
#         package_type = request.form.get('package_type')
#         weight = request.form.get('weight')
#         pickup_addr = request.form.get('pickup_address')
#         delivery_addr = request.form.get('delivery_address')
#         warehouse_id = request.form.get('warehouse_id')
#         cost = request.form.get('cost')
#         if pickup_addr==delivery_addr:
#             flash("Pick up address must not match with the delivery address", "danger")
#             return render_template('customer/create_shipment.html', addresses=saved_addresses)
#         try:
#             tracking_number=generate_fedex_tracking()
#             query = """
#                 INSERT INTO shipments 
#                 (user_id, package_type, weight, pickup_address, delivery_address, warehouse_id, cost, status)
#                 VALUES (%s, %s, %s, %s, %s, %s, %s, 'Pending')
#             """
#             cursor.execute(query, (user_id, package_type, weight, pickup_addr, delivery_addr, warehouse_id, cost))
#             mysql.connection.commit()
#             flash("Shipment request submitted successfully!", "success")
#             return redirect(url_for('customer.dashboard'))
#         except Exception as e:
#             mysql.connection.rollback()
#             print(f"Error: {e}")
#             flash("Failed to save shipment. Ensure DB columns match.", "danger")
#         finally:
#             cursor.close()
#     return render_template('customer/create_shipment.html', addresses=saved_addresses)
# @customer.route('/api/suggest-hub')
# def suggest_hub():
#     city = request.args.get('city')
#     cursor = mysql.connection.cursor(DictCursor)
#     cursor.execute("SELECT id, name FROM warehouses WHERE city = %s LIMIT 1", (city,))
#     hub = cursor.fetchone()
#     cursor.close()
#     if hub:
#         return jsonify({'success': True, 'id': hub['id'], 'name': hub['name']})
#     return jsonify({'success': False})

