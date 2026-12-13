"""Реальне тестове подання після розгортання (BASE_URL, напр. http://127.0.0.1:8090)."""
import json
import os
import urllib.request
import uuid

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8090")


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE_URL + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status, json.loads(resp.read())


def test_health_has_version():
    status, data = call("GET", "/health")
    assert status == 200
    print("версія:", data["version"])


def test_real_submission_gets_201_and_id():
    key = f"staging-{uuid.uuid4().hex[:8]}"
    status, data = call("POST", "/submissions", {"group_code": "SE-01", "submission_key": key})
    assert status == 201
    assert isinstance(data["id"], int)
    print(f"ключ {key} -> номер {data['id']}")
    status, saved = call("GET", f"/submissions/{data['id']}")
    assert status == 200 and saved["submission_key"] == key
