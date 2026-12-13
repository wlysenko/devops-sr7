#!/usr/bin/env bash
# Відкат: зупинити v2, весь трафік іде на v1 (та сама база, дані v2 лишаються).
set -euo pipefail
cd "$(dirname "$0")"
docker compose -f compose.prod.yml --env-file prod.env stop v2
curl -sf http://127.0.0.1:8081/health; echo
echo "v2 зупинено, клієнт шле все на v1 (loadtest/run.py --v2-every 0)"
