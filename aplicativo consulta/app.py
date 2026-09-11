import logging
import os
import uuid
from functools import wraps

# El servidor solo escucha en 127.0.0.1. OAuthlib requiere estas excepciones
# para el callback HTTP local y para aceptar que Google conceda permisos
# parciales (por ejemplo, si el usuario no marca el permiso de Drive).
os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for
from google_auth_oauthlib.flow import Flow
from googleapiclient.errors import HttpError

import config
from database import get_client, init_db, replace_clients, search_clients
from google_drive import (
    create_client_folder,
    list_client_folders,
    list_documents,
    service_from_session,
    trash_document,
    upload_document,
)

SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/drive",
]

DRIVE_SCOPE = "https://www.googleapis.com/auth/drive"

def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=config.SECRET_KEY,
        JSON_AS_ASCII=False,
        MAX_CONTENT_LENGTH=config.MAX_UPLOAD_MB * 1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    init_db()
    log_handler = logging.FileHandler(config.DATA_DIR / "app.log", encoding="utf-8")
    log_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log_handler.setLevel(logging.ERROR)
    app.logger.addHandler(log_handler)

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "credentials" not in session or "user" not in session:
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    def require_drive_access():
        granted_scopes = set(session["credentials"].get("scopes") or [])
        if DRIVE_SCOPE not in granted_scopes:
            return jsonify(
                error=(
                    "Google no autorizó la edición de Drive. Cierra sesión, vuelve a "
                    "entrar y acepta el permiso para administrar tus archivos."
                )
            ), 403
        return None

    @app.get("/")
    def index():
        if "user" not in session:
            return render_template("login.html", configured=config.CLIENT_SECRETS.exists())
        return render_template("index.html", user=session["user"])

    @app.get("/login")
    def login():
        if not config.CLIENT_SECRETS.exists():
            return render_template("login.html", configured=False), 503
        flow = Flow.from_client_secrets_file(str(config.CLIENT_SECRETS), scopes=SCOPES)
        flow.redirect_uri = url_for("oauth_callback", _external=True)
        authorization_url, state = flow.authorization_url(
            access_type="offline", include_granted_scopes="true", prompt="consent"
        )
        session["oauth_state"] = state
        return redirect(authorization_url)

    @app.get("/oauth/callback")
    def oauth_callback():
        if request.args.get("state") != session.get("oauth_state"):
            abort(400, "Estado OAuth inválido")
        flow = Flow.from_client_secrets_file(
            str(config.CLIENT_SECRETS), scopes=SCOPES, state=session["oauth_state"]
        )
        flow.redirect_uri = url_for("oauth_callback", _external=True)
        flow.fetch_token(authorization_response=request.url)
        credentials = flow.credentials
        user_info = (
            __import__("googleapiclient.discovery", fromlist=["build"])
            .build("oauth2", "v2", credentials=credentials, cache_discovery=False)
            .userinfo().get().execute()
        )
        email = user_info.get("email", "").lower()
        if config.ALLOWED_EMAILS and email not in config.ALLOWED_EMAILS:
            session.clear()
            return render_template("denied.html", email=email), 403
        session["user"] = {"email": email, "name": user_info.get("name", email), "picture": user_info.get("picture")}
        session["credentials"] = {
            "token": credentials.token,
            "refresh_token": credentials.refresh_token,
            "token_uri": credentials.token_uri,
            "client_id": credentials.client_id,
            "client_secret": credentials.client_secret,
            "scopes": credentials.scopes,
        }
        return redirect(url_for("index"))

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.get("/api/clientes")
    @login_required
    def clients_api():
        query = request.args.get("q", "")
        return jsonify([dict(row) for row in search_clients(query)])

    @app.post("/api/sincronizar")
    @login_required
    def sync_api():
        if not config.ROOT_FOLDER_ID:
            return jsonify(error="Falta GOOGLE_DRIVE_ROOT_FOLDER_ID en .env"), 400
        denied = require_drive_access()
        if denied:
            return denied
        try:
            folders = list_client_folders(service_from_session(session), config.ROOT_FOLDER_ID)
            replace_clients(folders)
            return jsonify(total=len(folders))
        except HttpError as exc:
            return jsonify(error=f"Google Drive rechazó la consulta: {exc.reason}"), exc.resp.status

    @app.get("/api/clientes/<int:client_id>/documentos")
    @login_required
    def documents_api(client_id):
        client = get_client(client_id)
        if not client:
            abort(404)
        try:
            docs = list_documents(service_from_session(session), client["drive_folder_id"])
            return jsonify(client=dict(client), documents=docs)
        except HttpError as exc:
            return jsonify(error=f"No se pudieron consultar los documentos: {exc.reason}"), exc.resp.status

    @app.post("/api/clientes")
    @login_required
    def create_client_api():
        denied = require_drive_access()
        if denied:
            return denied
        if not config.ROOT_FOLDER_ID:
            return jsonify(error="Falta GOOGLE_DRIVE_ROOT_FOLDER_ID en .env"), 400
        name = (request.get_json(silent=True) or {}).get("name", "").strip()
        if not name or len(name) > 150:
            return jsonify(error="Escribe un nombre de carpeta válido (máximo 150 caracteres)."), 400
        try:
            folder = create_client_folder(service_from_session(session), config.ROOT_FOLDER_ID, name)
            replace_clients([folder])
            return jsonify(folder=folder), 201
        except HttpError as exc:
            return jsonify(error=f"No se pudo crear la carpeta: {exc.reason}"), exc.resp.status

    @app.post("/api/clientes/<int:client_id>/documentos")
    @login_required
    def upload_document_api(client_id):
        denied = require_drive_access()
        if denied:
            return denied
        client = get_client(client_id)
        if not client:
            abort(404)
        uploaded = request.files.get("file")
        if not uploaded or not uploaded.filename:
            return jsonify(error="Selecciona un archivo para subir."), 400
        clean_name = uploaded.filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
        if not clean_name or len(clean_name) > 255:
            return jsonify(error="El nombre del archivo no es válido."), 400
        uploaded.filename = clean_name
        try:
            document = upload_document(service_from_session(session), client["drive_folder_id"], uploaded)
            return jsonify(document=document), 201
        except HttpError as exc:
            return jsonify(error=f"No se pudo subir el documento: {exc.reason}"), exc.resp.status

    @app.delete("/api/clientes/<int:client_id>/documentos/<file_id>")
    @login_required
    def delete_document_api(client_id, file_id):
        denied = require_drive_access()
        if denied:
            return denied
        client = get_client(client_id)
        if not client:
            abort(404)
        try:
            item = trash_document(service_from_session(session), client["drive_folder_id"], file_id)
            return jsonify(deleted=True, name=item["name"])
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except PermissionError as exc:
            return jsonify(error=str(exc)), 403
        except HttpError as exc:
            return jsonify(error=f"No se pudo borrar el documento: {exc.reason}"), exc.resp.status

    @app.errorhandler(413)
    def file_too_large(_error):
        return jsonify(error=f"El archivo supera el límite de {config.MAX_UPLOAD_MB} MB."), 413

    @app.errorhandler(500)
    def server_error(error):
        error_id = uuid.uuid4().hex[:8]
        original = getattr(error, "original_exception", error)
        app.logger.error("Error ID %s", error_id, exc_info=original)
        if request.path.startswith("/api/"):
            return jsonify(error=f"Ocurrió un error interno. Código: {error_id}"), 500
        return render_template("error.html", error_id=error_id), 500

    return app


app = create_app()

if __name__ == "__main__":
    from waitress import serve
    serve(app, host="127.0.0.1", port=config.PORT, threads=6)
