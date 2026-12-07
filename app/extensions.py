import os

from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address


# =========================================
# DATABASE
# =========================================

db = SQLAlchemy()


# =========================================
# AUTHENTICATION
# =========================================

login_manager = LoginManager()


# =========================================
# CSRF PROTECTION
# =========================================

csrf = CSRFProtect()


# =========================================
# RATE LIMITING
# =========================================

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[],
    storage_uri=os.getenv(
        "RATELIMIT_STORAGE_URI",
        "memory://",
    ),
)