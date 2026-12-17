import os
import secrets
import sys

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"
FLASK_HOST = os.getenv("FLASK_HOST", "127.0.0.1")
FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))

APP_ENV = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development" if DEBUG else "production")).strip().lower()
IS_TESTING = bool(os.getenv("PYTEST_CURRENT_TEST")) or ("pytest" in sys.modules) or APP_ENV in ("test", "testing")
IS_PRODUCTION = (not DEBUG) and (not IS_TESTING) and APP_ENV not in ("development", "dev", "local", "test", "testing")

_INSECURE_SECRET_PLACEHOLDERS = {
    "dacn1-dev-secret-key-change-in-production-32bytes",
    "dacn1-dev-jwt-secret-key-change-in-production-32b",
    "dacn1-change-me-secret-key",
    "dacn1-change-me-jwt-secret-key",
    "dacn1-internal-alert-key",
    "changeme",
    "change-me",
    "secret",
}

_EPHEMERAL_DEV_SECRETS = {}


def resolve_required_secret(env_name, *, min_length=32, is_production=None):
    """
    Doc secret tu bien moi truong.
    - Production: bat buoc phai co bien moi truong, khong chap nhan gia tri mac dinh yeu hoac qua ngan.
    - Development / Testing: neu thieu bien moi truong thi sinh khoa ngau nhien tam thoi (khong hardcode).
    """
    prod_mode = IS_PRODUCTION if is_production is None else bool(is_production)
    raw = (os.getenv(env_name) or "").strip()

    if raw:
        if prod_mode and (raw.lower() in _INSECURE_SECRET_PLACEHOLDERS or len(raw) < min_length):
            raise RuntimeError(
                f"Bien moi truong {env_name} khong an toan cho production "
                f"(toi thieu {min_length} ky tu va khong dung gia tri mac dinh)."
            )
        return raw

    if prod_mode:
        raise RuntimeError(
            f"Thieu bien moi truong bat buoc {env_name}. "
            "Vui long cau hinh truoc khi khoi dong ung dung o che do production."
        )

    if env_name not in _EPHEMERAL_DEV_SECRETS:
        _EPHEMERAL_DEV_SECRETS[env_name] = secrets.token_urlsafe(max(32, min_length))
    return _EPHEMERAL_DEV_SECRETS[env_name]


def parse_cors_origins(raw_origins=None, *, is_production=None):
    """
    Phan tich danh sach CORS origins hop le tu bien moi truong CORS_ALLOWED_ORIGINS.
    - Khong bao gio tu dong mo '*' cho moi nguon.
    - Dev/Test mac dinh chi cho phep localhost / 127.0.0.1.
    """
    prod_mode = IS_PRODUCTION if is_production is None else bool(is_production)
    raw = os.getenv("CORS_ALLOWED_ORIGINS", "") if raw_origins is None else str(raw_origins)
    origins = [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]

    if origins:
        if prod_mode and "*" in origins:
            raise RuntimeError("Khong cho phep cau hinh CORS_ALLOWED_ORIGINS='*' trong moi truong production.")
        return origins

    if prod_mode:
        return []

    return [
        "http://localhost:5000",
        "http://127.0.0.1:5000",
        "http://localhost:8081",
        "http://127.0.0.1:8081",
        "http://localhost:19006",
        "http://127.0.0.1:19006",
    ]


SECRET_KEY = resolve_required_secret("SECRET_KEY", min_length=32)
JWT_SECRET_KEY = resolve_required_secret("JWT_SECRET_KEY", min_length=32)
CORS_ALLOWED_ORIGINS = parse_cors_origins()

# Supabase PostgreSQL connection string
DATABASE_URL = os.getenv("DATABASE_URL", "")

# Supabase Storage (upload anh vi pham snapshots len cloud)
_raw_supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
for _suffix in ("/rest/v1", "/storage/v1"):
    if _raw_supabase_url.endswith(_suffix):
        _raw_supabase_url = _raw_supabase_url[: -len(_suffix)]
SUPABASE_URL = _raw_supabase_url
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
SUPABASE_SNAPSHOT_BUCKET = os.getenv("SUPABASE_SNAPSHOT_BUCKET", "snapshots").strip()
SUPABASE_BUCKET_PRIVATE = os.getenv("SUPABASE_BUCKET_PRIVATE", "false").lower() == "true"

# Legacy MySQL XAMPP settings (chi dung cho script migrate du lieu)
MYSQL_HOST = os.getenv("MYSQL_HOST", os.getenv("DB_HOST", "localhost"))
MYSQL_PORT = int(os.getenv("MYSQL_PORT", os.getenv("DB_PORT", "3306")))
MYSQL_USER = os.getenv("MYSQL_USER", os.getenv("DB_USER", "root"))
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", os.getenv("DB_PASSWORD", ""))
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", os.getenv("DB_NAME", "he_thong_tai_xe"))

INTERNAL_API_KEY = resolve_required_secret("INTERNAL_API_KEY", min_length=16)
