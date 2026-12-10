import os


BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def _is_production() -> bool:
    return (
        os.environ.get("RENDER", "").strip().lower() == "true"
        or os.environ.get("FLASK_ENV", "").strip().lower() == "production"
    )


class Config:
    """Application configuration for Smart Agriculture Monitoring and Management System."""

    DEV_SECRET_KEY = "smart-agri-dev-secret-change-in-production"
    IS_PRODUCTION = _is_production()

    SECRET_KEY = os.environ.get("SECRET_KEY", DEV_SECRET_KEY)
    DATABASE_PATH = os.environ.get(
        "DATABASE_PATH",
        "/var/data/smart_agriculture.db" if IS_PRODUCTION else os.path.join(BASE_DIR, "smart_agriculture.db"),
    )
    RESTORE_DB_SOURCE = os.environ.get("RESTORE_DB_SOURCE", "").strip()
    ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "" if IS_PRODUCTION else "admin123")
    ADMIN_FULL_NAME = os.environ.get("ADMIN_FULL_NAME", "Farm Administrator")

    DEBUG = False if IS_PRODUCTION else (os.environ.get("FLASK_DEBUG", "0") == "1")
    HOST = os.environ.get("FLASK_HOST", "0.0.0.0")
    PORT = int(os.environ.get("PORT", os.environ.get("FLASK_PORT", "5000")))
    TEMPLATES_AUTO_RELOAD = os.environ.get("TEMPLATES_AUTO_RELOAD", "0" if IS_PRODUCTION else "1") == "1"

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "1" if IS_PRODUCTION else "0") == "1"
    SHOW_DEMO_HINT = os.environ.get("SHOW_DEMO_HINT", "0") == "1"
