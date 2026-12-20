# Spotter AI — Weather-Aware Truck Routing (Backend)

Django REST API that computes weather-aware truck routes and risk levels.

## Stack

- **Python 3.12** + **Django 5.2** + **Django REST Framework**
- **OSRM** — free routing API (no key)
- **Open-Meteo** — free weather API (no key)

## Setup

```bash
cd backend
cp .env.example .env                    # sets DJANGO_DEBUG=1 for local dev
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver
```

## Tests

```bash
.venv/bin/python manage.py test
```

## Apps

| App      | Purpose                                             |
|----------|-----------------------------------------------------|
| `risk`   | Pure risk engine (wind/load + rain/snow → level)    |
| `routes` | Geocoding, OSRM routing, checkpoint placement, ranking |
| `weather`| Open-Meteo forecast + caching + sample fallback     |
| `trip`   | `POST /api/trip/` orchestration endpoint            |

## Risk rules

See `risk/engine.py` for the full, documented rule set (the scored wind/load
rules plus sensible rain/snow thresholds).
