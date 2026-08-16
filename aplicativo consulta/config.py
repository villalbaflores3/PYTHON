import os
import sys
from pathlib import Path


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def load_env(path: Path | None = None) -> None:
    env_path = path or app_dir() / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env()

BASE_DIR = app_dir()
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
DATABASE = DATA_DIR / "clientes.db"
CLIENT_SECRETS = BASE_DIR / os.getenv("GOOGLE_CLIENT_SECRETS", "client_secret.json")
ROOT_FOLDER_ID = os.getenv("GOOGLE_DRIVE_ROOT_FOLDER_ID", "").strip()
ALLOWED_EMAILS = {
    email.strip().lower()
    for email in os.getenv("ALLOWED_EMAILS", "").split(",")
    if email.strip()
}
SECRET_KEY = os.getenv("APP_SECRET_KEY", "solo-desarrollo-cambia-esta-clave")
PORT = int(os.getenv("APP_PORT", "8765"))

