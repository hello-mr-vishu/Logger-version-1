import re
from flask import render_template, request, redirect, url_for,flash,session
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer
from flask import current_app
from . import auth
from app import mysql,limiter
def generate_reset_token(email):
   serializer=URLSafeTimedSerializer(current_app.config['SECRET_KEY'])
   return serializer.dumps(email,salt='password-reset-salt')
def confirm_reset_token(token,expiration=3600):
   serializer=URLSafeTimedSerializer(current_app.config['SECRET_KEY'])
   try:
      email=serializer.loads(token,salt='password-reset-salt',max_age=expiration)
      return email
   except:
      return False 
@auth.route('/')
def home():
   return render_template('index.html')
@auth.route('/api/auth/login', methods=['GET', 'POST'])
@limiter.limit("5 per 15 minutes",methods=['POST'])
def login():
   if request.method == 'POST':
      email = request.form.get('email')
      password_candidate = request.form.get('password')
      #  return "Login attempt received!"
      cursor=mysql.connection.cursor()
      cursor.execute("select id,password_hash,role from users where email=%s",(email,))
      user=cursor.fetchone()
      # if not user:
      #    flash("Email not registered! Please create an account first.","danger")
      #    return redirect(url_for('auth.register'))
      if user and check_password_hash(user['password_hash'],password_candidate):
         session['user_id']=user['id']
         session['email']=email
         session['role']=user['role'].lower()
         cursor.execute("""
         select warehouse_id from warehouse_staff where user_id=%s
         """, (user['id'],))
         rows=cursor.fetchall()
         session['warehouse_ids']=[r['warehouse_id'] for r in rows]
         flash("Login Successful!","success")
         if session['role']=='staff':
            return redirect(url_for('admin.dashboard'))
         else:
            return redirect(url_for('customer.dashboard'))
      else:
         flash("Invalid credentials.","danger")
         return redirect(url_for('auth.login'))
   return render_template('auth/login.html')

@auth.route('/api/auth/register', methods=['GET', 'POST'])
def register():
   if request.method == 'POST':
      email = request.form.get('email')
      name=request.form.get('name')
      password = request.form.get('password')
      assigned_role=request.form.get('role')
      confirm_password=request.form.get('confirm_password')
      if password!=confirm_password:
         flash("Paswords do not match! Please try again.","danger")
         return render_template('auth/register.html')
      if len(password)<8 or not re.search(r"[A-Z]",password) or not re.search(r"[0-9]",password):
         flash("Password must be at least 8 characters,include 1 uppercase letter and 1 number.","warning")
         return render_template('auth/register.html')
      cursor=mysql.connection.cursor()
      cursor.execute("select id from users where email=%s",(email,))
      if cursor.fetchall():
         flash("Email already registered! Try logging in.","danger")
         cursor.close()
         return redirect(url_for('auth.login'))
      hashed_pw = generate_password_hash(password)
      # print(f"REAL PASSWORD: {password}")
      # print(f"HASHED PASSWORD: {hashed_pw}")
      # from app import mysql
      # cursor=mysql.connection.cursor()
      # cursor.execute("select * from users where email=%s",(email,))
      # existing_user=cursor.fetchall()
      # if existing_user:
      #    return "Email already registered! Try logging in."
      try:
         cursor.execute("insert into users (name,email,password_hash,role) values (%s,%s,%s,%s)",(name,email,hashed_pw,assigned_role))
         mysql.connection.commit()
         flash("Registration successful! Please Login.","success")
         cursor.close() 
         return redirect(url_for('auth.login'))
      except Exception as e:
         flash(f"Registration Error : {str(e)}","danger")
         return render_template('auth/register.html')
      finally:
         cursor.close()
   return render_template('auth/register.html')
@auth.route('/api/auth/logout')
def logout():
   session.clear()
   flash("You have been logged out.","info")
   return redirect(url_for("auth.login"))
@auth.route('/api/auth/reset-password',methods=['GET','POST'])
def reset_request():
   if request.method=="POST":
      email=request.form.get('email')
      token=generate_reset_token(email)
      reset_url=url_for('auth.reset_with_token',token=token,_external=True)
      print(f"DEBUG: Reset Link:{reset_url}")
      flash("Check your terminal for the reset link!","info")
   return render_template('auth/reset_request.html')
@auth.route('/api/auth/reset-password/<token>',methods=['GET','POST'])
def reset_with_token(token):
   email=confirm_reset_token(token)
   if not email:
      flash("The reset link is invalid or has expired (1-hour limit).","danger")
      return redirect(url_for('auth.login'))
   if request.method=="POST":
      new_password=request.form.get('password')
      confirm_password=request.form.get('confirm_password')
      if new_password!=confirm_password:
         flash("Passwords do not match! Please try again.","danger")
         return render_template('auth/reset_with_token.html',token=token)
      hashed_pw=generate_password_hash(new_password)
      cursor=mysql.connection.cursor()
      cursor.execute("update users set password_hash=%s where email=%s",(hashed_pw,email))
      mysql.connection.commit()
      cursor.close()
      flash("your password has been updated!","success")
      return redirect(url_for('auth.login'))
   return render_template('auth/reset_with_token.html',token=token)

