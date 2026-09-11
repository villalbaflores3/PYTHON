import os
os.environ.setdefault("APP_SECRET_KEY", "test-secret")

from app import create_app
from google_drive import create_client_folder, trash_document


def test_login_page_loads():
    client = create_app({"TESTING": True}).test_client()
    response = client.get("/")
    assert response.status_code == 200
    assert "Archivo de clientes" in response.get_data(as_text=True)


def test_api_requires_login():
    client = create_app({"TESTING": True}).test_client()
    response = client.get("/api/clientes?q=ana")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_sync_explains_missing_drive_permission():
    client = create_app({"TESTING": True}).test_client()
    with client.session_transaction() as user_session:
        user_session["user"] = {"email": "usuario@example.com"}
        user_session["credentials"] = {"scopes": ["openid"]}

    response = client.post("/api/sincronizar")

    assert response.status_code == 403
    assert "no autorizó la edición de Drive" in response.get_json()["error"]


class FakeRequest:
    def __init__(self, result=None):
        self.result = result or {}

    def execute(self):
        return self.result


class FakeFiles:
    def __init__(self, item=None):
        self.item = item
        self.created = None
        self.updated = None

    def create(self, **kwargs):
        self.created = kwargs
        return FakeRequest({"id": "folder-1", "name": kwargs["body"]["name"]})

    def get(self, **_kwargs):
        return FakeRequest(self.item)

    def update(self, **kwargs):
        self.updated = kwargs
        return FakeRequest()


class FakeService:
    def __init__(self, files):
        self._files = files

    def files(self):
        return self._files


def test_create_folder_uses_configured_parent():
    files = FakeFiles()
    result = create_client_folder(FakeService(files), "root-123", "Cliente Nuevo")
    assert result["id"] == "folder-1"
    assert files.created["body"]["parents"] == ["root-123"]


def test_trash_rejects_document_outside_client_folder():
    files = FakeFiles({"id": "doc-1", "name": "Contrato.pdf", "parents": ["otra-carpeta"], "capabilities": {"canTrash": True}})
    try:
        trash_document(FakeService(files), "cliente-1", "doc-1")
        assert False, "Debió rechazar un documento de otra carpeta"
    except ValueError:
        pass
    assert files.updated is None


def test_trash_moves_document_to_drive_trash():
    files = FakeFiles({"id": "doc-1", "name": "Contrato.pdf", "parents": ["cliente-1"], "capabilities": {"canTrash": True}})
    trash_document(FakeService(files), "cliente-1", "doc-1")
    assert files.updated["body"] == {"trashed": True}
