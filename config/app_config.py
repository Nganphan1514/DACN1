import os

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


SECRET_KEY = os.getenv("SECRET_KEY", "dacn1-dev-secret-key-change-in-production-32bytes")
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dacn1-dev-jwt-secret-key-change-in-production-32b")
DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"
FLASK_HOST = os.getenv("FLASK_HOST", "127.0.0.1")
FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))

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

INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "dacn1-internal-alert-key")
