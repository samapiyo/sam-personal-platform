import os
from dotenv import load_dotenv

from flask import Flask
from sqlalchemy import inspect, text

# =========================================
# LOAD ENVIRONMENT VARIABLES FIRST
# =========================================

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

ENV_FILE = os.path.join(PROJECT_ROOT, ".env")

load_dotenv(
    dotenv_path=ENV_FILE,
    override=True
)

# Import application modules AFTER loading .env
from .config import Config
from .extensions import db, login_manager, csrf, limiter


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

        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=()"
        )

        response.headers["X-XSS-Protection"] = "0"

        response.headers["Cross-Origin-Opener-Policy"] = (
            "same-origin"
        )

        return response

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
