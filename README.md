# СР7 DevOps: сервіс прийому подань з canary-релізом і відкатом

Лисенко Олександр Анатолійович, ПДМ-51.

Сервіс приймає запис про здачу роботи (`group_code` вигляду `SE-01` і `submission_key`).
Дві версії: v1 відповідає 201 одразу після запису, v2 після запису ще «надсилає підтвердження».
Змінна `FAIL_CONFIRMATION=1` вмикає навчальний збій у v2: запис у базі є, але відповідь 503.

## Структура
- `app/service.py` — Flask-сервіс, SQLite, журнал, метрики
- `cli.py` — `test` і `stats`
- `tests/unit` — pytest, `tests/infra` — Testinfra, `tests/staging` — тестове подання по HTTP
- `deploy/` — compose для staging і робочого стенда, Prometheus, `deliver.sh`, `rollback.sh`
- `loadtest/` — клієнт навантаження на urllib.request і перевірка подання після відкату
- `docs/thresholds.md` — пороги, записані до прогонів

## Запуск локально
```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python cli.py test --timeout 120          # тести з лімітом часу
.venv/bin/python cli.py stats results/app.jsonl     # відповіді за версіями і статусами
```

## Конвеєр
`.github/workflows/ci.yml`, три кроки один за одним (`needs`):
1. `test` — `python cli.py test`, якщо тест падає, крок повертає помилку;
2. `build` — збирає образ, робить `docker save | gzip`, SHA-256, ID образу, зберігає як артефакт `sr7-image`;
3. `staging-check` — бере той самий артефакт, звіряє SHA-256 і ID, запускає, Testinfra і тестове подання.

Runner `ubuntu-24.04-arm`, щоб образ був arm64 і так само запускався на моєму Mac.

## Доставка (повторюється однією командою)
```bash
deploy/deliver.sh <run-id> v1                       # staging -> перевірки -> v1 на :8081
FAIL_CONFIRMATION=1 deploy/deliver.sh <run-id> v2   # те саме для v2 на :8082, збій тільки на робочому стенді
```
Скрипт качає артефакт з CI (`gh run download`), перевіряє SHA-256 і ID образу, піднімає staging
(:8090, окрема база), запускає Testinfra і тестове подання, і тільки потім оновлює робочий стенд.
Приклад конфігурації: `deploy/prod.env.example`.

## Відкат
1. Рішення ухвалюю я (Олександр Лисенко) як відповідальний за реліз, за даними прогону canary
   (`results/canary.json`): якщо v2 не проходить хоч один поріг з `docs/thresholds.md`.
2. `deploy/rollback.sh` — зупиняє v2, v1 і база лишаються.
3. Клієнт шле весь трафік на v1: `python loadtest/run.py --run after --v2-every 0`.
4. Перевіряю, що подання, записані v2, читаються через v1 і повтор дає той самий номер:
   `python loadtest/find_v2_submission.py results/canary.csv results/app.jsonl`.
