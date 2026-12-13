import json
import subprocess

import cli


def write_log(path, records):
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")


def test_stats_counts_only_finished_records(tmp_path, capsys):
    log = tmp_path / "app.jsonl"
    write_log(log, [
        {"version": "1.0.0", "event": "db_saved", "request_id": "a"},
        {"version": "1.0.0", "event": "request_finished", "path": "/submissions", "status": 201},
        {"version": "1.0.0", "event": "request_finished", "path": "/submissions", "status": 201},
        {"version": "2.0.0", "event": "request_finished", "path": "/submissions", "status": 503},
    ])
    assert cli.main(["stats", str(log)]) == 0
    out = capsys.readouterr().out
    assert "1.0.0    201     2" in out
    assert "2.0.0    503     1" in out
    assert "усього: 3" in out


def test_stats_missing_file(tmp_path, capsys):
    code = cli.main(["stats", str(tmp_path / "nema.jsonl")])
    assert code == 2
    assert "файл журналу не знайдено" in capsys.readouterr().err


def test_run_tests_timeout(monkeypatch):
    def fake_run(cmd, timeout):
        raise subprocess.TimeoutExpired(cmd, timeout)
    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    assert cli.run_tests(1, ["tests/unit"]) == 2


def test_run_tests_failed(monkeypatch):
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, timeout: subprocess.CompletedProcess(cmd, 1))
    assert cli.run_tests(10, ["tests/unit"]) == 1
