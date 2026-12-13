"""Сервіс прийому подань робіт (СР7)."""
import json
import logging
import os
import re
import sqlite3
import time
import uuid
from datetime import datetime, timezone

from flask import Flask, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest

VERSION = "2.0.0"
GROUP_RE = re.compile(r"SE-[0-9]{2}")

SCHEMA = """
CREATE TABLE IF NOT EXISTS submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_code TEXT NOT NULL,
    submission_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL
)
"""


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class ConfirmationError(Exception):
    pass


def send_confirmation(submission_id, fail):
    """Імітація надсилання підтвердження студенту."""
    if fail:
        raise ConfirmationError("сервіс підтверджень недоступний (навчальний збій)")
    time.sleep(0.005)


class JsonLog:
    """Структурований журнал: один JSON-рядок на подію."""

    def __init__(self, path=None):
        self.path = path
        self.logger = logging.getLogger("sr7")
        self.logger.setLevel(logging.INFO)
        if not self.logger.handlers:
            self.logger.addHandler(logging.StreamHandler())

    def write(self, **fields):
        line = json.dumps({"time": now_iso(), "version": VERSION, **fields}, ensure_ascii=False)
        self.logger.info(line)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")


def create_app(db_path=None, log_path=None, fail_confirmation=None):
    db_path = db_path or os.environ.get("DB_PATH", "/data/submissions.db")
    log_path = log_path or os.environ.get("LOG_PATH")
    if fail_confirmation is None:
        fail_confirmation = os.environ.get("FAIL_CONFIRMATION") == "1"

    app = Flask(__name__)
    log = JsonLog(log_path)

    registry = CollectorRegistry()
    requests_total = Counter(
        "submissions_requests", "Запити POST /submissions",
        ["version", "status"], registry=registry,
    )
    duration = Histogram(
        "submissions_request_seconds", "Тривалість POST /submissions",
        ["version"], registry=registry,
    )

    with sqlite3.connect(db_path) as conn:
        conn.execute(SCHEMA)

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(db_path, timeout=5)
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(exc):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    @app.before_request
    def start():
        g.request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        g.started = time.perf_counter()

    @app.after_request
    def finish(resp):
        resp.headers["X-Request-ID"] = g.request_id
        if request.path == "/submissions" and request.method == "POST":
            elapsed = time.perf_counter() - g.started
            requests_total.labels(VERSION, str(resp.status_code)).inc()
            duration.labels(VERSION).observe(elapsed)
            log.write(
                request_id=g.request_id, event="request_finished",
                method="POST", path="/submissions", status=resp.status_code,
                submission_id=g.get("submission_id"), duration_ms=round(elapsed * 1000, 1),
            )
        return resp

    @app.get("/health")
    def health():
        return jsonify(status="ok", version=VERSION, fail_confirmation=fail_confirmation)

    @app.get("/metrics")
    def metrics():
        return generate_latest(registry), 200, {"Content-Type": CONTENT_TYPE_LATEST}

    @app.post("/submissions")
    def create_submission():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            data = {}
        group = data.get("group_code")
        key = data.get("submission_key")
        if not isinstance(group, str) or not GROUP_RE.fullmatch(group) \
                or not isinstance(key, str) or not key.strip():
            log.write(request_id=g.request_id, event="validation_failed", status=400)
            return jsonify(error="group_code має бути SE-<дві цифри>, submission_key непорожній",
                           request_id=g.request_id), 400

        conn = db()
        row = conn.execute("SELECT id FROM submissions WHERE submission_key = ?", (key,)).fetchone()
        if row:
            g.submission_id = row["id"]
            log.write(request_id=g.request_id, event="duplicate", status=200, submission_id=row["id"])
            return jsonify(id=row["id"], duplicate=True, request_id=g.request_id), 200

        try:
            cur = conn.execute(
                "INSERT INTO submissions (group_code, submission_key, created_at, created_by) "
                "VALUES (?, ?, ?, ?)", (group, key, now_iso(), VERSION),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            # той самий ключ встиг записати інший процес
            row = conn.execute("SELECT id FROM submissions WHERE submission_key = ?", (key,)).fetchone()
            g.submission_id = row["id"]
            log.write(request_id=g.request_id, event="duplicate", status=200, submission_id=row["id"])
            return jsonify(id=row["id"], duplicate=True, request_id=g.request_id), 200

        g.submission_id = cur.lastrowid
        log.write(request_id=g.request_id, event="db_saved", submission_id=cur.lastrowid)
        return after_save(cur.lastrowid)

    def after_save(submission_id):
        # v2: після запису надсилаємо підтвердження
        try:
            send_confirmation(submission_id, fail_confirmation)
        except ConfirmationError as e:
            log.write(request_id=g.request_id, event="confirmation_failed", status=503,
                      submission_id=submission_id, error=str(e))
            return jsonify(error="не вдалося надіслати підтвердження", request_id=g.request_id), 503
        log.write(request_id=g.request_id, event="confirmation_sent", submission_id=submission_id)
        return jsonify(id=submission_id, request_id=g.request_id), 201

    @app.get("/submissions/<int:submission_id>")
    def get_submission(submission_id):
        row = db().execute("SELECT * FROM submissions WHERE id = ?", (submission_id,)).fetchone()
        if row is None:
            return jsonify(error="не знайдено"), 404
        return jsonify(dict(row))

    return app

