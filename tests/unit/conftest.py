import sqlite3

import pytest

from app.service import create_app


@pytest.fixture
def db_path(tmp_path):
    # окрема база для кожного тесту
    return tmp_path / "test.db"


@pytest.fixture
def client(db_path):
    app = create_app(db_path=str(db_path), fail_confirmation=False)
    app.config["TESTING"] = True
    return app.test_client()


@pytest.fixture
def count_rows(db_path):
    def _count(key=None):
        with sqlite3.connect(db_path) as conn:
            if key is None:
                return conn.execute("SELECT COUNT(*) FROM submissions").fetchone()[0]
            return conn.execute(
                "SELECT COUNT(*) FROM submissions WHERE submission_key = ?", (key,)
            ).fetchone()[0]
    return _count
