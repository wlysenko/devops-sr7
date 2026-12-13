import sys

from loadtest import run


def test_report_printed_when_v2_never_answers(tmp_path, monkeypatch, capsys):
    def fake_attempt(url, key, request_id, timeout):
        if url.endswith(":8082"):
            return None, None, 2000.0, "TimeoutError"
        return 201, 1, 3.0, ""

    monkeypatch.setattr(run, "attempt", fake_attempt)
    monkeypatch.setattr(sys, "argv", ["run.py", "--run", "t", "--v2-every", "10", "--out", str(tmp_path)])
    run.main()
    out = capsys.readouterr().out
    assert "н/д" in out
    assert "відкат на v1" in out
