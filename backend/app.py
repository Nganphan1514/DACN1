from datetime import timedelta
import os
import sys

# Ensure project root is on sys.path and backend/ does not shadow root packages (e.g. services/)
_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_BACKEND_DIR)
_NORM_BACKEND = os.path.normcase(os.path.realpath(_BACKEND_DIR))
_NORM_ROOT = os.path.normcase(os.path.realpath(_PROJECT_ROOT))
sys.path = [
    p for p in sys.path
    if os.path.normcase(os.path.realpath(p or os.getcwd())) != _NORM_BACKEND
]
if not any(os.path.normcase(os.path.realpath(p or os.getcwd())) == _NORM_ROOT for p in sys.path):
    sys.path.insert(0, _PROJECT_ROOT)

from flask import Flask, jsonify, redirect, render_template, request
from flask_cors import CORS
from flask_jwt_extended import JWTManager

from config.app_config import (
    CORS_ALLOWED_ORIGINS,
    DEBUG,
    FLASK_HOST,
    FLASK_PORT,
    JWT_SECRET_KEY,
    SECRET_KEY,
)
from backend.routes.admin_routes import admin_bp
from backend.routes.ai_monitor_routes import ai_monitor_bp
from backend.routes.auth_routes import auth_bp
from backend.routes.dashboard_routes import dashboard_bp
from backend.routes.driver_routes import driver_bp
from backend.routes.face_routes import face_bp
from backend.routes.org_routes import org_bp
from backend.routes.p1_routes import p1_bp
from backend.routes.realtime_routes import realtime_bp
from backend.routes.report_routes import report_bp
from backend.routes.scheduler_routes import scheduler_bp
from backend.routes.trip_routes import trip_bp
from backend.routes.violation_routes import violation_bp

app = Flask(__name__)

app.config["SECRET_KEY"] = SECRET_KEY
app.config["JWT_SECRET_KEY"] = JWT_SECRET_KEY
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=12)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # H6: Gioi han 8MB/request chong OOM

CORS(
    app,
    resources={r"/api/*": {"origins": CORS_ALLOWED_ORIGINS}},
    supports_credentials=False,
)
jwt = JWTManager(app)

app.register_blueprint(auth_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(driver_bp)
app.register_blueprint(face_bp)
app.register_blueprint(org_bp)
app.register_blueprint(p1_bp)
app.register_blueprint(realtime_bp)
app.register_blueprint(report_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(ai_monitor_bp)
app.register_blueprint(scheduler_bp)
app.register_blueprint(trip_bp)
app.register_blueprint(violation_bp)


@app.errorhandler(413)
def handle_request_entity_too_large(_err):
    if request.path.startswith("/api/"):
        return jsonify({
            "success": False,
            "message": "Dung lượng dữ liệu gửi lên vượt quá giới hạn cho phép (tối đa 8MB).",
        }), 413
    return "Payload Too Large", 413


@app.route("/")
def index():
    return redirect("/login")


@app.route("/privacy")
def privacy_policy():
    return render_template("privacy.html")


if __name__ == "__main__":
    app.run(
        host=FLASK_HOST,
        port=FLASK_PORT,
        debug=DEBUG,
        use_reloader=False,
        threaded=True,
    )
