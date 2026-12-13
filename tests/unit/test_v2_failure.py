import sqlite3

import pytest

from app import service


@pytest.fixture
def failing_client(tmp_path):
    db = tmp_path / "fail.db"
    app = service.create_app(db_path=str(db), fail_confirmation=True)
    return app.test_client(), db


def test_v2_returns_503_but_keeps_record(failing_client):
    client, db = failing_client
    resp = client.post("/submissions", json={"group_code": "SE-01", "submission_key": "fail-001"})
    assert resp.status_code == 503
    with sqlite3.connect(db) as conn:
        rows = conn.execute("SELECT id, created_by FROM submissions WHERE submission_key = 'fail-001'").fetchall()
    assert len(rows) == 1
    assert rows[0][1] == service.VERSION


def test_health_still_ok_during_failure(failing_client):
    client, _ = failing_client
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["fail_confirmation"] is True


def test_retry_after_failure_returns_same_id(failing_client):
    client, db = failing_client
    client.post("/submissions", json={"group_code": "SE-01", "submission_key": "fail-002"})
    with sqlite3.connect(db) as conn:
        saved_id = conn.execute("SELECT id FROM submissions WHERE submission_key = 'fail-002'").fetchone()[0]
    retry = client.post("/submissions", json={"group_code": "SE-01", "submission_key": "fail-002"})
    assert retry.status_code == 200
    assert retry.get_json()["id"] == saved_id


def test_confirmation_stub_called(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(service, "send_confirmation", lambda sid, fail: calls.append(sid))
    client = service.create_app(db_path=str(tmp_path / "db.sqlite"), fail_confirmation=False).test_client()
    resp = client.post("/submissions", json={"group_code": "SE-02", "submission_key": "ok-001"})
    assert resp.status_code == 201
    assert calls == [resp.get_json()["id"]]
