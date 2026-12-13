# smart-house-sppr

Учебный прототип экспертной СППР для снижения энергопотребления умного дома.

## Быстрый запуск

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e .
PYTHONPATH=src python -m unittest discover -s tests -v
python -m smart_house_sppr
```

HTTP-приложение создаётся через `smart_house_sppr.api:create_app`:

```bash
uvicorn smart_house_sppr.api:app --host 127.0.0.1 --port 8000
```

## Состав MVP

- `domain.py` — типизированные доменные модели и явный `UNKNOWN`;
- `rules.py` — закрытый JSON DSL, трёхзначная семантика и безопасный рендеринг CLIPS;
- `data/initial_rules.json` — 58 валидируемых правил R01–R58;
- `expert.py` — консультация и inference trace без утечки объектов CLIPS;
- `energy.py` — расчёт `E = P × t / 1000`, ограничения и bounded optimizer;
- `ruleset.py` — атомарная публикация версий знаний;
- `api.py` — FastAPI-адаптер с in-memory хранилищем вертикального среза.

Поддержка `clipspy` вынесена в optional dependency: базовый Python evaluator используется как воспроизводимый fallback и тестовый контур, а DSL не допускает произвольный Python/CLIPS-код.
