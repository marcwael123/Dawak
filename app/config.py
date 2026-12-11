import os


def load_config():
    return {
        "SECRET_KEY": os.environ.get("SECRET_KEY"),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SECURE": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "DB_HOST": os.environ.get("DB_HOST", "db"),
        "DB_PORT": os.environ.get("DB_PORT", "5432"),
        "POSTGRES_DB": os.environ.get("POSTGRES_DB"),
        "POSTGRES_USER": os.environ.get("POSTGRES_USER"),
        "POSTGRES_PASSWORD": os.environ.get("POSTGRES_PASSWORD"),
        "INVENTORY_FRESHNESS_HOURS": int(os.environ.get("INVENTORY_FRESHNESS_HOURS", "48")),
    }
