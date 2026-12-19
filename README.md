# Spotter AI — Weather-Aware Truck Routing

A full-stack app that plans the **safest truck route** between two cities by
combining road routing, weather forecasts, and a configurable risk engine.

Built as a take-home assessment: **React (frontend) + Django REST API
(backend)**.

![stack](https://img.shields.io/badge/React-18-blue) ![django](https://img.shields.io/badge/Django-5.2-0c4b33) ![python](https://img.shields.io/badge/Python-3.12-3776ab)

---

## What it does

1. **Input** — origin, destination, departure date/time, and load weight (lb).
2. **3 routes** — computed by the free [OSRM](https://project-osrm.org/)
   routing API (no API key, no hand-rolled routing engine).
3. **Weather checkpoints** — placed every **10 / 25 / 50 miles** (chosen by
   route length). Each checkpoint has an **ETA**, and we fetch the
   [Open-Meteo](https://open-meteo.com/) forecast (free, no key) for **wind,
   rain, and snow** at that ETA hour.
4. **Risk levels** — every checkpoint *and* segment is scored
   **Low / Moderate / High / Severe / No Travel**.
5. **Recommendation** — ranks routes by:
   1. fewest **Severe** miles, 2. fewest **High** miles, 3. lowest **average
   risk**, 4. shortest **travel time** — with an explanation.
6. **Map UI** — Leaflet map, routes color-coded by risk, checkpoint markers
   with ETA + risk, and summary cards with a "Recommended" badge.
7. **Heatmap + slider** — a distance × time risk heatmap and a **0–48 h**
   forecast slider that live-updates the heatmap and map.

---

## Architecture

```
React (Vite + TS + Leaflet)  ──HTTP──►  Django REST API
  form, map, cards, heatmap     ◄─JSON──   /api/trip/
                                                 │
                              ┌──────────────────┴──────────────────┐
                              │ OSRM (routes)    Open-Meteo (weather)│
                              └─────────────────────────────────────┘
```

- **Backend** owns all scored logic (routing, checkpoints, weather, risk,
  recommendation) so it is unit-testable and keeps any API logic off the
  client.
- **Frontend** only renders what the backend returns.

### Backend apps

| App       | Responsibility                                              |
|-----------|-------------------------------------------------------------|
| `risk`    | Pure risk engine (wind/load + rain/snow → level) + tests    |
| `routes`  | Geocoding, OSRM routing, checkpoint placement, recommendation|
| `weather` | Open-Meteo forecast + cache + deterministic sample fallback |
| `trip`    | The `/api/trip/` endpoint that orchestrates everything      |

### API

`POST /api/trip/`

```json
{
  "origin": "Denver, CO",
  "destination": "Salt Lake City, UT",
  "departure": "2026-12-20T08:00:00Z",
  "load_weight_lbs": 45000
}
```

Returns origin/destination, the 3 routes (geometry, checkpoints, segments,
risk summary, heatmap grid), and the recommendation. `GET /api/health/` is a
liveness check for deployment.

---

## Risk rules

See [`backend/risk/engine.py`](backend/risk/engine.py) for the fully
documented rules. The **scored** wind/load rules:

| Wind | Load | Risk |
|------|------|------|
| ≥ 55 mph | any | **No Travel** |
| 45–54 mph | > 30,000 lb | **No Travel** |
| 35–44 mph | > 40,000 lb | **Severe** |

Plus sensible rain/snow thresholds (heavy rain → Severe, heavy snow → No
Travel, etc.). A checkpoint's overall risk is the **worst** of its wind,
rain, and snow hazards.

---

## Running locally

### Backend (Django)

```bash
cd backend
uv venv .venv --python 3.12            # or: python3.12 -m venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver    # http://127.0.0.1:8000
```

### Frontend (React / Vite)

```bash
cd frontend
npm install
npm run dev                             # http://127.0.0.1:5173 (or next port)
```

The Vite dev server proxies `/api` to `127.0.0.1:8000`, so no CORS setup is
needed in development.

### Tests

```bash
cd backend
.venv/bin/python manage.py test
```

39 tests cover the risk rules (wind/load thresholds + rain/snow), checkpoint
spacing/placement, and recommendation ranking.

---

## Deployment

- **Backend** → [Render](https://render.com) (free tier). A
  [`render.yaml`](render.yaml) blueprint is included; or create a **Web
  Service** with build `pip install -r requirements.txt` and start
  `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT`. Set
  `DJANGO_DEBUG=0`, a `DJANGO_SECRET_KEY`, and `CORS_ALLOWED_ORIGINS` to your
  frontend URL.
- **Frontend** → [Vercel](https://vercel.com) (or Netlify). Build command
  `npm run build`, output directory `dist`. Set `VITE_API_BASE_URL` to your
  deployed backend origin.

> **Tip:** deploy early and smoke-test `GET /api/health/` from the browser —
> don't wait until the last day.

---

## Demo fallback

If OSRM or Open-Meteo is unreachable, the backend returns deterministic
sample routes and sample weather (spanning all five risk levels), so the demo
**never shows an empty screen**.

---

## Project structure

```
backend/   Django project (config/) + apps (risk, routes, weather, trip)
frontend/  React + TypeScript + Vite + Leaflet
render.yaml  Render deploy blueprint
```
