"""Після відкату: знайти подання, яке v2 записала під час збою, і повторити його на v1.

python loadtest/find_v2_submission.py results/canary.csv results/app.jsonl
"""
import csv
import json
import sys
import urllib.request
from pathlib import Path

V1 = "http://127.0.0.1:8081"


def call(method, path, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(V1 + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status, json.loads(resp.read())


def main(csv_path, log_path):
    failed = next(r for r in csv.DictReader(open(csv_path, encoding="utf-8"))
                  if r["version"] == "v2" and r["status"] == "503")
    rid = failed["request_id"]
    print(f"спроба на v2 зі статусом 503: request_id={rid}, ключ={failed['submission_key']}")

    print(f"\nжурнал за request_id={rid}:")
    saved = []
    for line in Path(log_path).read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        if rec.get("request_id") == rid:
            print(" ", line)
            if rec["event"] == "db_saved":
                saved.append(rec["submission_id"])
    if len(saved) != 1:
        sys.exit(f"ПОМИЛКА: у журналі {len(saved)} записів db_saved, очікував один (чи той це журнал?)")
    saved_id = saved[0]

    status, rec = call("GET", f"/submissions/{saved_id}")
    print(f"\nGET {V1}/submissions/{saved_id} -> {status}: {rec}")
    if rec["submission_key"] != failed["submission_key"] or not rec["created_by"].startswith("2."):
        sys.exit("ПОМИЛКА: подання з бази не те, що у CSV")
    status, rep = call("POST", "/submissions", {"group_code": rec["group_code"], "submission_key": rec["submission_key"]})
    print(f"повтор POST на v1 з тим самим ключем -> {status}: {rep}")
    if status != 200 or rep["id"] != saved_id:
        sys.exit("ПОМИЛКА: повтор дав інший результат")
    print("номер той самий")

if __name__ == "__main__":
    main(*sys.argv[1:3])
