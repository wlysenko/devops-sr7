"""CLI для СР7: запуск тестів і підрахунок відповідей у журналі."""
import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path


def run_tests(timeout, pytest_args):
    cmd = [sys.executable, "-m", "pytest", *pytest_args]
    print("запуск:", " ".join(cmd), f"(ліміт {timeout} с)", flush=True)
    try:
        result = subprocess.run(cmd, timeout=timeout)
    except subprocess.TimeoutExpired:
        print(f"ПОМИЛКА: тести не вклались у {timeout} с", file=sys.stderr)
        return 2
    if result.returncode != 0:
        print(f"ПОМИЛКА: pytest завершився з кодом {result.returncode}", file=sys.stderr)
        return 1
    print("тести пройшли")
    return 0


def count_responses(path):
    """Рахує підсумкові записи request_finished за версією і статусом."""
    counts = Counter()
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("event") == "request_finished" and rec.get("path") == "/submissions":
                counts[(rec.get("version"), rec.get("status"))] += 1
    return counts


def stats(log_file):
    path = Path(log_file)
    if not path.is_file():
        print(f"ПОМИЛКА: файл журналу не знайдено: {path}", file=sys.stderr)
        return 2
    counts = count_responses(path)
    if not counts:
        print("у журналі немає записів request_finished")
        return 0
    print(f"{'версія':<8} {'статус':<7} кількість")
    for (version, status), n in sorted(counts.items(), key=lambda x: (str(x[0][0]), str(x[0][1]))):
        print(f"{version:<8} {status:<7} {n}")
    print(f"усього: {sum(counts.values())}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="cli.py")
    sub = parser.add_subparsers(dest="command", required=True)
    t = sub.add_parser("test", help="запустити pytest з обмеженням часу")
    t.add_argument("--timeout", type=int, default=120)
    t.add_argument("pytest_args", nargs=argparse.REMAINDER)
    s = sub.add_parser("stats", help="порахувати відповіді в JSONL-журналі")
    s.add_argument("log_file")
    args = parser.parse_args(argv)
    if args.command == "test":
        extra = [a for a in args.pytest_args if a != "--"]
        return run_tests(args.timeout, extra or ["tests/unit"])
    return stats(args.log_file)


if __name__ == "__main__":
    sys.exit(main())
