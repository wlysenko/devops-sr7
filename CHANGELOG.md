# Журнал змін

## v2.0.0
- Після запису подання сервіс імітує надсилання підтвердження (`send_confirmation`).
- `FAIL_CONFIRMATION=1` вмикає навчальний збій: запис зберігається, відповідь 503, /health працює.
- У журналі нові події `confirmation_sent` і `confirmation_failed`, /health показує стан прапорця.
- Схема бази не змінилась, v1 і v2 працюють з однією базою.

## v1.0.0
- POST /submissions: перевірка group_code (`SE-\d\d`), унікальний submission_key у базі, повтор ключа повертає 200 і той самий номер.
- GET /submissions/{id}, GET /health з версією, GET /metrics для Prometheus.
- Структурований JSON-журнал з request_id і номером подання.
- CLI: `test` (pytest з лімітом часу) і `stats` (підрахунок відповідей у журналі).
- Dockerfile, compose для staging і робочого стенда, CI з артефактом образу і SHA-256.
