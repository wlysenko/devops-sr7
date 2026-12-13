#!/usr/bin/env bash
# Доставка артефакту з CI: staging -> перевірка -> робочий стенд.
# Використання: deploy/deliver.sh <run-id> <v1|v2>
#   FAIL_CONFIRMATION=1 deploy/deliver.sh <run-id> v2   # навчальний збій лише для v2 на робочому стенді
set -euo pipefail
RUN_ID="$1"; SLOT="$2"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# Python з pytest і testinfra: .venv у корені репозиторію або на рівень вище
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || PY="$ROOT/../.venv/bin/python"
[ -x "$PY" ] || { echo "немає .venv, див. README"; exit 1; }
REPO="${REPO:-wlysenko/devops-sr7}"
cd "$(dirname "$0")"
DIR="../artifacts/$RUN_ID"

if [ ! -f "$DIR/image.tar.gz" ]; then
  gh run download "$RUN_ID" -R "$REPO" -n sr7-image -D "$DIR"
fi

echo "== перевірка SHA-256"
(cd "$DIR" && shasum -a 256 -c image.tar.gz.sha256)
docker load -i "$DIR/image.tar.gz"
IMAGE="$(cat "$DIR/image-ref.txt")"
# ID образу в CI = digest конфігурації; беремо його з manifest.json архіву
# (локальний Docker з containerd показує в .Id digest маніфесту, тому порівнюємо так)
ID="sha256:$(tar -xzOf "$DIR/image.tar.gz" manifest.json | python3 -c 'import json,sys;print(json.load(sys.stdin)[0]["Config"].split("/")[-1])')"
[ "$ID" = "$(cat "$DIR/image-id.txt")" ] || { echo "ID образу не збігається з CI"; exit 1; }
echo "образ $IMAGE, ID конфігурації $ID (як у CI), коміт $(cat "$DIR/commit.txt")"
echo "локальний ідентифікатор: $(docker image inspect --format '{{.Id}}' "$IMAGE")"

echo "== staging"
STAGING_IMAGE="$IMAGE" docker compose -f compose.staging.yml up -d --force-recreate
until curl -sf http://127.0.0.1:8090/health; do sleep 1; done; echo
(cd .. && "$PY" -m pytest -v -s tests/infra --hosts=docker://sr7-staging-app-1)
(cd .. && BASE_URL=http://127.0.0.1:8090 "$PY" -m pytest -q -s tests/staging)

echo "== робочий стенд: $SLOT"
VAR="$(echo "$SLOT" | tr a-z A-Z)_IMAGE"
touch prod.env
grep -v "^$VAR=" prod.env > prod.env.tmp || true
echo "$VAR=$IMAGE" >> prod.env.tmp && mv prod.env.tmp prod.env
FAIL_CONFIRMATION="${FAIL_CONFIRMATION:-0}"
[ "$SLOT" = v2 ] || FAIL_CONFIRMATION=0
FAIL_CONFIRMATION="$FAIL_CONFIRMATION" docker compose -f compose.prod.yml --env-file prod.env up -d --force-recreate "$SLOT" prometheus
PORT=$([ "$SLOT" = v1 ] && echo 8081 || echo 8082)
until curl -sf "http://127.0.0.1:$PORT/health"; do sleep 1; done; echo
echo "FAIL_CONFIRMATION для $SLOT: $FAIL_CONFIRMATION"
