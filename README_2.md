# job aggregator

backend-сервис на python + fastapi, который собирает вакансии с greenhouse и lever, фильтрует их по профилю разработчика и записывает подходящие в таблицу notion. запускается по расписанию, но можно дёрнуть вручную через api.

## стек

| инструмент | зачем |
|---|---|
| fastapi | web-фреймворк, REST API |
| httpx | async http-клиент для запросов к провайдерам |
| apscheduler | запуск синка по расписанию |
| sqlalchemy + aiosqlite | локальная БД для дедупликации и логов |
| notion-client | запись вакансий в страницу notion |
| pydantic-settings | конфиг из `.env` |
| docker | контейнеризация |

## как запустить

```bash
# зависимости
pip install -r requirements.txt

# запуск
python -m uvicorn app.main:app --reload --port 8000
```

или через docker:

```bash
docker compose up --build
```

## конфиг

создай `.env` в корне проекта:

```env
NOTION_TOKEN=
NOTION_PAGE_ID=
SYNC_INTERVAL=30
SCORE_THRESHOLD=50
DATABASE_URL=sqlite+aiosqlite:///./jobs.db
GREENHOUSE_ENABLED=true
LEVER_ENABLED=true
```

`NOTION_PAGE_ID` — id страницы из url notion (не базы данных). таблица создаётся автоматически при первом запуске синка.

## api

| метод | путь | описание |
|---|---|---|
| GET | `/health` | проверка что сервис живой |
| GET | `/health/notion` | проверка токена и доступа к странице |
| POST | `/jobs/sync` | запустить синк вручную |
| GET | `/jobs/sync/status` | статус последнего синка |
| GET | `/jobs/preview` | посмотреть что прошло фильтр, без записи |
| GET | `/config/filters` | текущие настройки фильтра |
| POST | `/config/filters` | обновить настройки фильтра |

## как работает фильтрация

вакансии проходят два уровня:

1. **rule-based** — жёсткие фильтры: название, локация, remote-флаг, ключевые слова, уровень, стек
2. **scoring** — оценка от 0 до 100 на основе совпадения стека, уровня, remote и общей релевантности

вакансии с `match_score` ниже `SCORE_THRESHOLD` не записываются.

хорошие сигналы: `react, typescript, frontend, full-stack, backend, nestjs, fastapi, django, node.js, next.js`

плохие сигналы: строго senior/staff/lead, 3d/webgl, onsite-only, нерелевантный стек (php, android, devops-only)

## структура проекта

```
app/
  main.py              — точка входа, scheduler
  core/
    config.py          — настройки из .env
    logging.py         — логирование
  providers/
    base.py            — абстрактный провайдер
    greenhouse.py      — greenhouse job board api
    lever.py           — lever postings api
  services/
    fetch_jobs.py      — оркестрация провайдеров
    filter_jobs.py     — фильтрация и скоринг
    notion_writer.py   — запись в notion
    deduplication.py   — проверка дублей
  models/              — sqlalchemy модели
  schemas/             — pydantic схемы
  api/routes/          — роуты fastapi
```

## дедупликация

перед записью в notion сервис проверяет локальную базу. первичный ключ — `source + source_job_id`. если id нет — `company + title + url`. notion не является источником истины.
