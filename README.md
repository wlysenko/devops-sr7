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
Потрібні: гілка `main` (скрипти доставки новіші за теги), `.venv` з кроку «Запуск локально», запущений Docker з
Compose і авторизований `gh` (`gh auth login`).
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
   Якщо зламалась і v1, повторна доставка попереднього артефакту: `deploy/deliver.sh 49125038047 v1`.
4. Перевіряю, що подання, записані v2, читаються через v1 і повтор дає той самий номер:
   `python loadtest/find_v2_submission.py results/canary.csv results/app.jsonl`.

## Повна послідовність демонстрації
Окрема тека `demo`, щоб не змішати з результатами в `results/`.
```bash
deploy/deliver.sh 49125038047 v1
python loadtest/run.py --run before --total 200 --out demo
FAIL_CONFIRMATION=1 deploy/deliver.sh 49125062056 v2
python loadtest/run.py --run canary --total 200 --v2-every 10 --out demo
deploy/rollback.sh
python loadtest/run.py --run after --total 200 --out demo
docker cp sr7-prod-v1-1:/data/app.jsonl demo/app.jsonl
python loadtest/find_v2_submission.py demo/canary.csv demo/app.jsonl
```

## Запуски CI і образи
| Версія | Коміт | Запуск CI | ID образу (digest конфігурації) | SHA-256 архіву |
|---|---|---|---|---|
| v1.0.0 | 748b514 | [успішний](https://github.com/wlysenko/devops-sr7/actions/runs/49125038047) | `sha256:29802ed6feb42afee544da88e3c8ba5988ed7d9808f43afbb191f1a58176697f` | `1249498965384d6a14df794fe7486ce18d6e64446b24ff30c27be18ee956af50` |
| v2.0.0 | 2f1ec69 | [успішний](https://github.com/wlysenko/devops-sr7/actions/runs/49125062056) | `sha256:1a586ee10b8f30240ece51244d6c628392d0923d0b8a175d861a59a08200b120` | `32c79e5b5dfa4feb953b746c9a4f020e8d340f7569aae2c4ed8db4f2a827ad7b` |

Невдалий запуск: [гілка ci-fail-demo](https://github.com/wlysenko/devops-sr7/actions/runs/49125064491).
Тест `test_repeat_same_key_returns_same_id` падає (`assert 200 == 201`), `cli.py test` повертає код 1,
крок `test` червоний, а `build` і `staging-check` мають статус skipped.

Ті самі значення є в журналах кроку «Архів образу і SHA-256» і у файлах артефакту `sr7-image`.
Артефакти зберігаються 90 днів (`retention-days: 90`), для довшого доступу до старих версій треба реєстр образів.

## Результати (13.12.2026, локальний стенд)
Таблиця: `results/summary.md`, сирі дані кожної спроби: `results/{before,canary,after}.csv`,
підсумки: `results/*.json`, знімки Prometheus: `results/prometheus_*.json`, журнал: `results/app.jsonl`.

| Прогін | Версія | Спроб | 5xx | Без відповіді | Помилки % | p95 мс |
|---|---|---|---|---|---|---|
| До оновлення | v1 | 200 | 0 | 0 | 0 | 2.77 |
| Canary | v1 | 180 | 0 | 0 | 0 | 5.84 |
| Canary | v2 | 20 | 20 | 0 | 100 | 5.99 |
| Після відкату | v1 | 200 | 0 | 0 | 0 | 2.11 |

SLI повних прогонів: 100%, 90%, 100%. SLO 99% не виконано тільки під час canary.
p95 у v2 вкладався в поріг, але частка помилок 100% при допустимих 5%, тому рішення — відкат.

Після відкату подання №210 (записала v2, клієнт отримав 503) читається через v1,
повтор з тим самим ключем дає 200 і номер 210.

**Висновок.** Причина: у v2 не працює надсилання підтвердження, запис у базу проходить, але клієнт
отримує 503. Відновлення: зупинив v2 і повернув весь трафік на v1, база спільна, тому подання не втратились.
Перед наступним релізом варто перевіряти на staging, що для тестового подання в журналі є
`confirmation_sent`, і дивитися `fail_confirmation` у /health перед пуском трафіку на v2.

## Пояснення фрагмента: що зупиняє збірку
```yaml
build:
  needs: test
```
`build` залежить від `test`. Крок `test` запускає `python cli.py test`, той повертає ненульовий код,
якщо pytest впав або вийшов за ліміт часу. GitHub Actions позначає `test` як failure і не запускає
`build`, а через `needs: build` не запускається і `staging-check`. У журналі невдалого запуску видно рядок
`ПОМИЛКА: pytest завершився з кодом 1` і `Process completed with exit code 1`, а `build` має статус skipped.

## Де допоміг ШІ і як я перевіряв
ШІ (Claude) допоміг написати каркас сервісу, тести, workflow і скрипти доставки та навантаження.
Перевіряв так: усі тести запускав локально і в CI, руками викликав кожен ендпоінт, перевірив,
що зламаний тест справді блокує збірку, а цифри в таблиці взяв з реальних прогонів (CSV у `results/`).
Під час доставки знайшов розбіжність ID образу між CI і моїм Docker (containerd показує інший ідентифікатор),
виправив звірку на digest конфігурації з `manifest.json`.
