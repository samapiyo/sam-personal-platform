from .extensions import db, login_manager, csrf, limiter
from .config import Config
from sqlalchemy import inspect, text
from flask import Flask, render_template
import os
from pathlib import Path

from dotenv import load_dotenv


# =========================================
# LOAD ENVIRONMENT VARIABLES FIRST
# =========================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(
    dotenv_path=ENV_FILE,
    override=False
)


# =========================================
# IMPORT APPLICATION COMPONENTS
# =========================================


# =========================================
# ADMIN ACCOUNT INITIALIZATION
# =========================================

def ensure_admin():

    from .models.user import User

    admin_email = os.getenv(
        "ADMIN_EMAIL", ""
    ).strip().lower()

    admin_username = os.getenv(
        "ADMIN_USERNAME", "Samapiyo"
    ).strip()

    admin_password = os.getenv(
        "ADMIN_PASSWORD", ""
    )

    if not admin_email or not admin_password:

        raise RuntimeError(
            "ADMIN_EMAIL and ADMIN_PASSWORD must be configured."
        )

    user = User.query.filter_by(
        email=admin_email
    ).first()

    if user is None:

        user = User(
            username=admin_username,
            email=admin_email,
            is_admin=True,
        )

        user.set_password(admin_password)

        db.session.add(user)
        db.session.commit()

        print(f"Admin account created: {admin_email}")

    else:

        changed = False

        if not user.is_admin:
            user.is_admin = True
            changed = True

        if changed:
            db.session.commit()

        print(f"Admin account verified: {admin_email}")


# =========================================
# APPLICATION FACTORY
# =========================================

def create_app():

    app = Flask(__name__)

    app.config.from_object(Config)

    # =========================================
    # CORE SECRET KEY VALIDATION
    # =========================================

    if not app.config.get("SECRET_KEY"):

        raise RuntimeError(
            "SECRET_KEY is missing. "
            "Configure it in your .env file "
            "or deployment environment variables."
        )

    # =========================================
    # BROWSER SECURITY HEADERS
    # =========================================

    @app.after_request
    def add_security_headers(response):

        response.headers["X-Content-Type-Options"] = "nosniff"

        response.headers["X-Frame-Options"] = "SAMEORIGIN"

        response.headers["Referrer-Policy"] = (
            "strict-origin-when-cross-origin"
        )

        # Allow microphone access on the same origin.
        # Keep camera and geolocation disabled.

        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(self), geolocation=()"
        )

        response.headers["X-XSS-Protection"] = "0"

        response.headers["Cross-Origin-Opener-Policy"] = (
            "same-origin"
        )

        return response

    # =========================================
    # GLOBAL CUSTOMER-FRIENDLY ERROR HANDLING
    # =========================================

    @app.errorhandler(400)
    def bad_request(error):

        return render_template(
            "error.html",
            status_code=400,
            title="Request Could Not Be Processed",
            message=(
                "We couldn't process your request. "
                "Please check your information and try again."
            )
        ), 400

    @app.errorhandler(403)
    def forbidden(error):

        return render_template(
            "error.html",
            status_code=403,
            title="Access Denied",
            message=(
                "You don't have permission to access this page. "
                "Please return to the homepage or contact support."
            )
        ), 403

    @app.errorhandler(404)
    def page_not_found(error):

        return render_template(
            "error.html",
            status_code=404,
            title="Page Not Found",
            message=(
                "The page you're looking for may have been moved, "
                "removed, or may no longer be available."
            )
        ), 404

    @app.errorhandler(429)
    def too_many_requests(error):

        return render_template(
            "error.html",
            status_code=429,
            title="Please Slow Down",
            message=(
                "You've made too many requests in a short time. "
                "Please wait a moment before trying again."
            )
        ), 429

    @app.errorhandler(500)
    def internal_server_error(error):

        original_error = getattr(
            error,
            "original_exception",
            None
        )

        if original_error is not None:

            app.logger.error(
                "Unhandled application error: %s",
                original_error,
                exc_info=(
                    type(original_error),
                    original_error,
                    original_error.__traceback__
                )
            )

        else:

            app.logger.error(
                "An internal server error occurred."
            )

        # Roll back any failed database transaction.

        try:

            db.session.rollback()

        except Exception:

            app.logger.exception(
                "Database rollback failed after server error."
            )

        return render_template(
            "error.html",
            status_code=500,
            title="Temporary Server Problem",
            message=(
                "We're temporarily unable to complete your request. "
                "Our team has been notified. Please try again shortly."
            )
        ), 500

    # =========================================
    # INITIALIZE EXTENSIONS
    # =========================================

    db.init_app(app)

    login_manager.init_app(app)

    csrf.init_app(app)

    limiter.init_app(app)

    login_manager.login_view = "auth.login"

    # =========================================
    # REGISTER BLUEPRINTS
    # =========================================

    from .routes.main import main_bp
    from .ai_assistant.routes import ai_bp
    from .routes.auth import auth_bp
    from .routes.admin import admin_bp
    from .routes.blog import blog_bp
    from .routes.business import business_bp
    from .routes.opportunities import opportunities_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(blog_bp)
    app.register_blueprint(business_bp)
    app.register_blueprint(opportunities_bp)

    # =========================================
    # GOOGLE ADS
    # =========================================

    @app.route("/ads.txt")
    def ads_txt():

        return (
            "google.com, pub-4993367308877776, DIRECT, "
            "f08c47fec0942fa0"
        ), 200, {
            "Content-Type": "text/plain"
        }

    # =========================================
    # DATABASE INITIALIZATION
    # =========================================

    with app.app_context():

        from . import models

        db.create_all()

        ensure_admin()

        # =========================================
        # STAGE 3 COMPATIBILITY MIGRATION
        # =========================================

        inspector = inspect(db.engine)

        columns = {
            column["name"]
            for column in inspector.get_columns("blog_post")
        }

        if "category" not in columns:

            db.session.execute(
                text(
                    "ALTER TABLE blog_post "
                    "ADD COLUMN category VARCHAR(100) "
                    "NOT NULL DEFAULT 'General'"
                )
            )

            db.session.commit()

    return app
