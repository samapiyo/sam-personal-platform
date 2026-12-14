import os
from pathlib import Path
from dotenv import load_dotenv


# =========================================
# LOAD ENVIRONMENT VARIABLES
# =========================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(
    dotenv_path=ENV_FILE,
    override=False
)


# =========================================
# DATABASE CONFIGURATION
# =========================================

def get_database_url():

    url = os.getenv(
        "DATABASE_URL",
        "sqlite:///site.db"
    ).strip()

    # Support legacy PostgreSQL connection URLs.

    if url.startswith("postgres://"):

        url = (
            "postgresql+psycopg://"
            + url[len("postgres://"):]
        )

    elif url.startswith("postgresql://"):

        url = (
            "postgresql+psycopg://"
            + url[len("postgresql://"):]
        )

    return url


# =========================================
# APPLICATION CONFIGURATION
# =========================================

class Config:

    # =========================================
    # CORE SECURITY
    # =========================================

    SECRET_KEY = os.getenv("SECRET_KEY")

    SESSION_COOKIE_HTTPONLY = True

    SESSION_COOKIE_SAMESITE = "Lax"

    SESSION_COOKIE_SECURE = (
        os.getenv("SESSION_COOKIE_SECURE", "0") == "1"
    )

    # =========================================
    # DATABASE
    # =========================================

    SQLALCHEMY_DATABASE_URI = get_database_url()

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
    }

    # =========================================
    # API AND AI ASSISTANT
    # =========================================

    GEMINI_API_KEY = os.getenv(
        "GEMINI_API_KEY",
        ""
    )

    GEMINI_MODEL = os.getenv(
        "GEMINI_MODEL",
        "gemini-3.5-flash-lite"
    )

    API_KEY = os.getenv(
        "API_KEY",
        ""
    )

    # =========================================
    # ADMIN
    # =========================================

    ADMIN_USERNAME = os.getenv(
        "ADMIN_USERNAME",
        "Samapiyo"
    )

    ADMIN_EMAIL = os.getenv(
        "ADMIN_EMAIL",
        ""
    )

    ADMIN_PASSWORD = os.getenv(
        "ADMIN_PASSWORD",
        ""
    )

    # =========================================
    # M-PESA
    # =========================================

    MPESA_CONSUMER_KEY = os.getenv(
        "MPESA_CONSUMER_KEY",
        ""
    )

    MPESA_CONSUMER_SECRET = os.getenv(
        "MPESA_CONSUMER_SECRET",
        ""
    )

    MPESA_SHORTCODE = os.getenv(
        "MPESA_SHORTCODE",
        ""
    )

    MPESA_PASSKEY = os.getenv(
        "MPESA_PASSKEY",
        ""
    )

    MPESA_CALLBACK_URL = os.getenv(
        "MPESA_CALLBACK_URL",
        ""
    )

    MPESA_ENV = os.getenv(
        "MPESA_ENV",
        "sandbox"
    ).lower()

    MPESA_TILL_NUMBER = os.getenv(
        "MPESA_TILL_NUMBER",
        ""
    )

    MPESA_TRANSACTION_TYPE = os.getenv(
        "MPESA_TRANSACTION_TYPE",
        "CustomerBuyGoodsOnline"
    )
