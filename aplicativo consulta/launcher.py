import os
import threading
import time
import webbrowser

# OAuth permite HTTP solo para este servidor local, que nunca escucha en la red.
os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

import config
from app import app
from waitress import serve


def open_browser():
    time.sleep(1.2)
    webbrowser.open(f"http://127.0.0.1:{config.PORT}")


if __name__ == "__main__":
    threading.Thread(target=open_browser, daemon=True).start()
    serve(app, host="127.0.0.1", port=config.PORT, threads=6)
