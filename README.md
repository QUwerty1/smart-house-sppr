# smart-house-sppr

Учебный прототип экспертной СППР для снижения энергопотребления умного дома.

## Быстрый запуск

```bash
python -m venv .venv
. .venv/bin/activate
uv sync --extra dev --extra clips
PYTHONPATH=src python -m pytest -q
python -m smart_house_sppr
```

HTTP-приложение создаётся через `smart_house_sppr.api:create_app`:

```bash
uvicorn smart_house_sppr.api:app --host 127.0.0.1 --port 8000
```

В отдельном терминале для frontend:

```bash
cd frontend
npm install
npm run dev
```

Интерфейс откроется на `http://localhost:5173`.

## Состав MVP

- `domain.py` — типизированные доменные модели и явный `UNKNOWN`;
- `rules.py` — закрытый JSON DSL, трёхзначная семантика и безопасный рендеринг CLIPS;
- `data/initial_rules.json` — 58 валидируемых правил R01–R58;
- `expert.py` — консультация и inference trace без утечки объектов CLIPS;
- `energy.py` — расчёт `E = P × t / 1000`, ограничения и bounded optimizer;
- `ruleset.py` — атомарная публикация версий знаний;
- `api.py` — FastAPI-адаптер с seed-домом, optimizer flow и SQLite snapshot storage;
- `frontend/` — Vue 3 + TypeScript + Vite интерфейс консультаций, дома, истории и базы знаний.

`clipspy` подключается через extra `clips` и проверен на Python 3.14 (`clipspy 1.0.6`). Для сохранения консультаций задайте `SPPR_DATABASE=/path/to/consultations.sqlite`; без переменной используется in-memory режим. Python evaluator остаётся fallback, а DSL не допускает произвольный Python/CLIPS-код.
