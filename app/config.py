import os


def load_config():
    return {
        "SECRET_KEY": os.environ.get("SECRET_KEY"),
        "AWS_REGION": os.environ.get("AWS_REGION"),
        "S3_BUCKET_NAME": os.environ.get("S3_BUCKET_NAME", "").strip(),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SECURE": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "DB_HOST": os.environ.get("DB_HOST", "db"),
        "DB_PORT": os.environ.get("DB_PORT", "5432"),
        "POSTGRES_DB": os.environ.get("POSTGRES_DB"),
        "DB_APP_USER": os.environ.get("DB_APP_USER"),
        "DB_APP_PASSWORD": os.environ.get("DB_APP_PASSWORD"),
        "TRUSTED_HOSTS": [host.strip() for host in os.environ.get("DAWAK_TRUSTED_HOSTS", "").split(",")
                          if host.strip()] or None,
        "INVENTORY_FRESHNESS_HOURS": int(os.environ.get("INVENTORY_FRESHNESS_HOURS", "48")),
    }
