import os


def bounded_int(name, default, minimum, maximum):
    try:
        value = int(os.environ.get(name, default))
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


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
        "MCP_ENABLED": os.environ.get("MCP_ENABLED") == "1",
        "MCP_SIGNING_KEY": os.environ.get("MCP_SIGNING_KEY", ""),
        "MCP_INTERNAL_URL": os.environ.get("MCP_INTERNAL_URL", "http://mcp:8000/mcp"),
        "LLM_BASE_URL": os.environ.get("LLM_BASE_URL", ""),
        "LLM_MODEL": os.environ.get("LLM_MODEL", ""),
        "LLM_API_KEY": os.environ.get("LLM_API_KEY", ""),
        "LLM_PROVIDER": os.environ.get("LLM_PROVIDER", "openai-compatible"),
        "GEMINI_API_KEY": os.environ.get("GEMINI_API_KEY", ""),
        "GEMINI_MODEL": os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        "LLM_MAX_REQUESTS": bounded_int("LLM_MAX_REQUESTS", 5, 1, 10),
        "LLM_MAX_TOOL_ITERATIONS": bounded_int("LLM_MAX_TOOL_ITERATIONS", 4, 1, 8),
        "LLM_REQUEST_TIMEOUT": bounded_int("LLM_REQUEST_TIMEOUT", 18, 1, 50),
        "LLM_TOTAL_TIMEOUT": bounded_int("LLM_TOTAL_TIMEOUT", 55, 5, 55),
        "LLM_TOOL_TIMEOUT": bounded_int("LLM_TOOL_TIMEOUT", 10, 1, 30),
        "LLM_MAX_OUTPUT_TOKENS": bounded_int("LLM_MAX_OUTPUT_TOKENS", 768, 128, 4096),
    }
