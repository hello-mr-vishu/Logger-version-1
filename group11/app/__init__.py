# from flask import Flask
# from flask_mysqldb import MySQL
# import os
# import MySQLdb 
# from config import Config

# mysql = MySQL()

# def load_sql_data(app):
#     try:
#         connection = MySQLdb.connect(
#             host=app.config['MYSQL_HOST'],
#             user=app.config['MYSQL_USER'],
#             passwd=app.config['MYSQL_PASSWORD']
#         )
#         cursor = connection.cursor()
#         sql_file_path = os.path.join(app.root_path, "table_scripts.sql")
        
#         f = open(sql_file_path, mode="r")
#         sql_content = f.read()
#         f.close()

#         for command in sql_content.split(';'):
#             if command.strip():
#                 cursor.execute(command.strip())
        
#         connection.commit()
#         cursor.close()
#         connection.close()
#     except Exception as e:
#         print("DB Init Error:", e)

# def create_app():
#     app = Flask(__name__)
#     app.config.from_object(Config)
#     mysql.init_app(app)

#     ctx = app.app_context()
#     ctx.push()
#     load_sql_data(app)
#     ctx.pop()

#     from .routes import cake_bp
#     app.register_blueprint(cake_bp)
#     return app
    
# # from flask import FLask
# # from flask_sqlalchemy import SQLAlchemy
# # from flask_login import LoginManager
# # from flask_wtf.crf import CSRFProtect
# # from config import Config

# # db=SQLAlchemy()
# # login_manager=LoginManager()
# # csrf=CSRFProtect()
# # def create_app():
# #     app=Flask(__name__)
# #     app.config.from_object(Config)

# #     db.init_app(app)
# #     login_manager.init_app(app)
# #     csrf.init_app(app)

# #     login_manager.login_view='auth.login'

# #     from .auth import auth as auth_blueprint
# #     app.register_blueprint(auth_blueprint)

# #     from .customer import customer as customer_blueprint
# #     app.register_blueprint(customer_blueprint)
# #     return app

from flask import Flask, g
from config import Config
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import pymysql


class MySQL:
    def __init__(self):
        self._app = None

    def init_app(self, app: Flask):
        self._app = app

        @app.teardown_appcontext
        def _close_mysql_connection(_exc):
            conn = g.pop("_mysql_conn", None)
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    @property
    def connection(self):
        if "_mysql_conn" not in g:
            app = self._app
            if app is None:
                raise RuntimeError("MySQL is not initialized. Call mysql.init_app(app).")

            g._mysql_conn = pymysql.connect(
                host=app.config.get("MYSQL_HOST", "localhost"),
                user=app.config.get("MYSQL_USER"),
                password=app.config.get("MYSQL_PASSWORD"),
                database=app.config.get("MYSQL_DB"),
                autocommit=bool(app.config.get("MYSQL_AUTOCOMMIT", True)),
                cursorclass=pymysql.cursors.DictCursor,
            )
        return g._mysql_conn


mysql = MySQL()
limiter = Limiter(key_func=get_remote_address, storage_uri="memory://")
def create_app():
    app=Flask(__name__)
    app.config.from_object(Config)
    mysql.init_app(app)
    limiter.init_app(app)
    from .auth.routes import auth as auth_blueprint 
    app.register_blueprint(auth_blueprint)
    from .customer.routes import customer as customer_blueprint
    app.register_blueprint(customer_blueprint)
    from app.admin import admin as admin_blueprint
    app.register_blueprint(admin_blueprint,url_prefix='/admin')
    return app