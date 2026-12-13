# Журнал змін

## v1.0.0
- POST /submissions: перевірка group_code (`SE-\d\d`), унікальний submission_key у базі, повтор ключа повертає 200 і той самий номер.
- GET /submissions/{id}, GET /health з версією, GET /metrics для Prometheus.
- Структурований JSON-журнал з request_id і номером подання.
- CLI: `test` (pytest з лімітом часу) і `stats` (підрахунок відповідей у журналі).
- Dockerfile, compose для staging і робочого стенда, CI з артефактом образу і SHA-256.
