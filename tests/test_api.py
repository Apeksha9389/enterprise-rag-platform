import io
import sys
import os

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))

os.environ.setdefault("CHROMA_DIR", "/tmp/test_chroma_rag")


from main import app


@pytest.fixture(scope="module")
def client():
    # Entering the context runs the app's startup hook, which creates the DB tables.
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    d = r.json()
    assert d["status"] == "ok"
    assert "features" in d


def test_ingest_no_file(client):
    r = client.post("/ingest")
    assert r.status_code == 422


def test_ingest_wrong_type(client):
    r = client.post(
        "/ingest",
        files={"file": ("test.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    assert r.status_code == 400


def test_query_empty_question(client):
    r = client.post("/query", json={"question": "", "collection": "default"})
    assert r.status_code == 400


def test_query_no_documents(client):
    r = client.post("/query", json={"question": "What is this?", "collection": "nonexistent_test_col"})
    assert r.status_code == 200
    d = r.json()
    assert "answer" in d
    assert "sources" in d


def test_get_collections(client):
    r = client.get("/collections")
    assert r.status_code == 200
    assert isinstance(r.json(), list)
