import json

from app.service import create_app


def test_structured_log_has_request_id_and_submission(tmp_path):
    log = tmp_path / "app.jsonl"
    app = create_app(db_path=str(tmp_path / "db.sqlite"), log_path=str(log))
    client = app.test_client()
    client.post("/submissions", json={"group_code": "SE-01", "submission_key": "k1"},
                headers={"X-Request-ID": "rid-1"})
    records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    events = [(r["request_id"], r["event"]) for r in records]
    assert ("rid-1", "db_saved") in events
    assert ("rid-1", "request_finished") in events
    saved = next(r for r in records if r["event"] == "db_saved")
    assert {"time", "version", "submission_id"} <= saved.keys()
