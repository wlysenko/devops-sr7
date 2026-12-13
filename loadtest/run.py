"""Клієнт навантаження: кожен N-й POST /submissions на v2, решта на v1.

Приклад: python loadtest/run.py --run canary --total 200 --v2-every 10
Результат: results/<run>.csv (кожна спроба) і results/<run>.json (підсумок).
"""
import argparse
import csv
import json
import math
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

P95_THRESHOLD_MS = 300      # поріг записано в docs/thresholds.md до прогонів
SLI_LIMIT_MS = 1000         # успішна спроба: 201 за <= 1 с
SLO = 0.99
CANARY_MIN_REQUESTS = 20
CANARY_MAX_ERROR_RATE = 0.05


def attempt(url, key, request_id, timeout):
    body = json.dumps({"group_code": "SE-01", "submission_key": key}).encode()
    req = urllib.request.Request(url + "/submissions", data=body, method="POST", headers={
        "Content-Type": "application/json", "X-Request-ID": request_id})
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status, payload = resp.status, resp.read()
    except urllib.error.HTTPError as e:
        status, payload = e.code, e.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        return None, None, round((time.perf_counter() - started) * 1000, 2), type(e).__name__
    ms = round((time.perf_counter() - started) * 1000, 2)
    try:
        sid = json.loads(payload).get("id")
    except ValueError:
        sid = None
    return status, sid, ms, ""


def p95(values):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]   # nearest-rank


def summarize(rows):
    responded = [r["duration_ms"] for r in rows if r["status"] != ""]
    errors_5xx = sum(1 for r in rows if r["status"] != "" and int(r["status"]) >= 500)
    no_resp = sum(1 for r in rows if r["status"] == "")
    n = len(rows)
    good = sum(1 for r in rows if r["status"] == 201 and r["duration_ms"] <= SLI_LIMIT_MS)
    return {
        "attempts": n, "5xx": errors_5xx, "no_response": no_resp,
        "error_rate_pct": round((errors_5xx + no_resp) / n * 100, 2) if n else 0,
        "p95_ms": p95(responded), "sli_pct": round(good / n * 100, 2) if n else 0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--total", type=int, default=200)
    ap.add_argument("--v2-every", type=int, default=0, help="0 - усе на v1")
    ap.add_argument("--v1", default="http://127.0.0.1:8081")
    ap.add_argument("--v2", default="http://127.0.0.1:8082")
    ap.add_argument("--timeout", type=float, default=2.0)
    ap.add_argument("--out", default="results")
    args = ap.parse_args()

    rows = []
    for i in range(1, args.total + 1):
        version = "v2" if args.v2_every and i % args.v2_every == 0 else "v1"
        url = args.v2 if version == "v2" else args.v1
        key = f"{args.run}-{i:03d}-{uuid.uuid4().hex[:6]}"
        rid = f"{args.run}-{i:03d}-{uuid.uuid4().hex[:6]}"
        status, sid, ms, err = attempt(url, key, rid, args.timeout)
        rows.append({"run": args.run, "n": i, "version": version, "request_id": rid, "submission_key": key,
                     "status": status if status is not None else "", "submission_id": sid if sid is not None else "",
                     "duration_ms": ms, "error": err})

    out = Path(args.out)
    out.mkdir(exist_ok=True)
    with (out / f"{args.run}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    summary = {"run": args.run, "p95_threshold_ms": P95_THRESHOLD_MS, "total": summarize(rows)}
    for v in ("v1", "v2"):
        part = [r for r in rows if r["version"] == v]
        if part:
            summary[v] = summarize(part)
    summary["slo_met"] = summary["total"]["sli_pct"] >= SLO * 100
    if "v2" in summary:
        s = summary["v2"]
        summary["canary_ok"] = (s["attempts"] >= CANARY_MIN_REQUESTS and s["error_rate_pct"] <= CANARY_MAX_ERROR_RATE * 100
                                and s["p95_ms"] is not None and s["p95_ms"] <= P95_THRESHOLD_MS)
        summary["decision"] = "збільшувати трафік на v2" if summary["canary_ok"] else "відкат на v1"
    (out / f"{args.run}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"прогін {args.run}: поріг p95 {P95_THRESHOLD_MS} мс, SLO {SLO*100:.0f}%")
    print(f"{'версія':<7}{'спроб':>6}{'5xx':>5}{'без відп.':>10}{'помилки %':>11}{'p95 мс':>9}{'SLI %':>8}")
    for name in ("v1", "v2", "total"):
        if name in summary:
            s = summary[name]
            print(f"{name:<7}{s['attempts']:>6}{s['5xx']:>5}{s['no_response']:>10}{s['error_rate_pct']:>11}"
                  f"{s['p95_ms'] if s['p95_ms'] is not None else 'н/д':>9}{s['sli_pct']:>8}")
    print("SLO виконано" if summary["slo_met"] else "SLO НЕ виконано")
    if "decision" in summary:
        print("рішення:", summary["decision"])


if __name__ == "__main__":
    main()
