# smart-house-sppr

Учебный прототип экспертной СППР для снижения энергопотребления умного дома.

## Быстрый запуск

```bash
python -m venv .venv
. .venv/bin/activate
uv sync --extra dev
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
- `inference.py` — value DTO результатов CLIPS-вывода;
- `data/initial_rules.json` — JSON DSL с 58 правилами R01–R58; `knowledge.py` валидирует и компилирует его в CLIPS;
- `data/rules.clp` — исполняемая доверенная база CLIPS;
- `clips_runtime.py` — изолированный `clipspy` runtime и преобразование результатов в DTO;
- `expert.py` — консультация и inference trace без утечки объектов CLIPS;
- `energy.py` — расчёт `E = P × t / 1000`, ограничения и bounded optimizer;

- `api.py` — FastAPI-адаптер с seed-домом, optimizer flow и SQLite snapshot storage;
- `frontend/` — Vue 3 + TypeScript + Vite интерфейс консультаций, домов и истории.

Механизм вывода реализован через `clipspy`: на каждую консультацию создаётся изолированный `clips.Environment`, загружается доверенный `data/rules.clp`, а наружу передаются только Python DTO. `clipspy` входит в основные зависимости проекта. `data/initial_rules.json` используется как начальный ruleset; API предоставляет `/api/knowledge/schema`, `/api/rules`, `/api/rules/validate` и `/api/rulesets/publish` для ограниченного DSL. Для сохранения консультаций задайте `SPPR_DATABASE=/path/to/consultations.sqlite`; без переменной используется in-memory режим. Физическое управление устройствами и авторизация не входят в прототип.
