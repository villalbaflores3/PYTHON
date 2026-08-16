import os
from functools import wraps
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for
from google_auth_oauthlib.flow import Flow
from googleapiclient.errors import HttpError

import config
from database import get_client, init_db, replace_clients, search_clients
from google_drive import list_client_folders, list_documents, service_from_session

SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/drive.readonly",
]


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=config.SECRET_KEY, JSON_AS_ASCII=False)
    if test_config:
        app.config.update(test_config)
    init_db()

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "credentials" not in session or "user" not in session:
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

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

    @app.errorhandler(500)
    def server_error(_error):
        return jsonify(error="Ocurrió un error interno."), 500

    return app


app = create_app()

if __name__ == "__main__":
    from waitress import serve
    serve(app, host="127.0.0.1", port=config.PORT, threads=6)

