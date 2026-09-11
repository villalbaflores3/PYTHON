import os
import sys
from pathlib import Path


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def load_env(path: Path | None = None) -> Path | None:
    env_path = path or app_dir() / ".env"
    if not env_path.exists():
        return None
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    return env_path


BASE_DIR = app_dir()
ENV_FILE = load_env()
if ENV_FILE is None and not getattr(sys, "frozen", False):
    ENV_FILE = load_env(BASE_DIR / "dist" / ".env")
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
DATABASE = DATA_DIR / "clientes.db"
_secrets_name = os.getenv("GOOGLE_CLIENT_SECRETS", "client_secret.json")
CLIENT_SECRETS = BASE_DIR / _secrets_name
if not CLIENT_SECRETS.exists() and not getattr(sys, "frozen", False):
    CLIENT_SECRETS = BASE_DIR / "dist" / _secrets_name
ROOT_FOLDER_ID = os.getenv("GOOGLE_DRIVE_ROOT_FOLDER_ID", "").strip()
ALLOWED_EMAILS = {
    email.strip().lower()
    for email in os.getenv("ALLOWED_EMAILS", "").split(",")
    if email.strip()
}
SECRET_KEY = os.getenv("APP_SECRET_KEY", "solo-desarrollo-cambia-esta-clave")
PORT = int(os.getenv("APP_PORT", "8765"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "50"))
