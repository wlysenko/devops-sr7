import pytest

from app.service import VERSION


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok", "version": VERSION, "fail_confirmation": False}


@pytest.mark.parametrize("group_code", ["SE-01", "SE-42", "SE-99"])
def test_valid_group_creates_submission(client, count_rows, group_code):
    resp = client.post("/submissions", json={"group_code": group_code, "submission_key": "demo-001"})
    assert resp.status_code == 201
    assert isinstance(resp.get_json()["id"], int)
    assert count_rows() == 1


@pytest.mark.parametrize("group_code", ["se-01", "SE-1", "SE-001", "SE01", "XY-01", "SE-0a", "", None, 12])
def test_invalid_group_rejected(client, count_rows, group_code):
    resp = client.post("/submissions", json={"group_code": group_code, "submission_key": "demo-002"})
    assert resp.status_code == 400
    assert count_rows() == 0


@pytest.mark.parametrize("body", [{"group_code": "SE-01"}, {"group_code": "SE-01", "submission_key": "  "}, None])
def test_missing_key_rejected(client, count_rows, body):
    resp = client.post("/submissions", json=body)
    assert resp.status_code == 400
    assert count_rows() == 0


def test_read_by_id(client):
    created = client.post("/submissions", json={"group_code": "SE-01", "submission_key": "demo-003"})
    sid = created.get_json()["id"]
    resp = client.get(f"/submissions/{sid}")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["id"] == sid
    assert data["group_code"] == "SE-01"
    assert data["submission_key"] == "demo-003"


def test_read_missing_id(client):
    assert client.get("/submissions/999").status_code == 404


def test_repeat_same_key_returns_same_id(client, count_rows):
    body = {"group_code": "SE-01", "submission_key": "demo-004"}
    first = client.post("/submissions", json=body)
    second = client.post("/submissions", json=body)
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.get_json()["id"] == first.get_json()["id"]
    assert count_rows("demo-004") == 1


def test_request_id_passed_through(client):
    resp = client.post("/submissions", json={"group_code": "SE-01", "submission_key": "demo-005"},
                       headers={"X-Request-ID": "req-test-1"})
    assert resp.headers["X-Request-ID"] == "req-test-1"


def test_metrics_count_by_version_and_status(client):
    client.post("/submissions", json={"group_code": "SE-01", "submission_key": "demo-006"})
    client.post("/submissions", json={"group_code": "bad", "submission_key": "demo-007"})
    text = client.get("/metrics").get_data(as_text=True)
    assert f'submissions_requests_total{{status="201",version="{VERSION}"}} 1.0' in text
    assert f'submissions_requests_total{{status="400",version="{VERSION}"}} 1.0' in text


@pytest.mark.parametrize("group_code", ["SE-01\n", "SE-٠١"])
def test_group_with_newline_or_non_ascii_digits_rejected(client, count_rows, group_code):
    resp = client.post("/submissions", json={"group_code": group_code, "submission_key": "demo-008"})
    assert resp.status_code == 400
    assert count_rows() == 0


@pytest.mark.parametrize("body", [[1], True, "str", 5])
def test_non_object_json_rejected(client, count_rows, body):
    resp = client.post("/submissions", json=body)
    assert resp.status_code == 400
    assert count_rows() == 0
