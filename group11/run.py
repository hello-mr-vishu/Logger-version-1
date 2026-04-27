from app import create_app,mysql
from flask import render_template,url_for,flash,redirect
from flask_limiter.errors import RateLimitExceeded
import os
app=create_app()
@app.errorhandler(RateLimitExceeded)
def handle(e):
    flash("Too many login attempts! Please wait for 15 minutes.","danger")
    return redirect(url_for('auth.login'))
if __name__=="__main__":
    # Avoid starting the scheduler twice (Flask reloader starts two processes).
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true" or not app.debug:
        try:
            from scheduler import start_scheduler

            start_scheduler()
        except Exception as e:
            print("[SCHEDULER] failed to start:", e)

    app.run(debug=True)
