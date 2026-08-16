import os
os.environ.setdefault("APP_SECRET_KEY", "test-secret")

from app import create_app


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

