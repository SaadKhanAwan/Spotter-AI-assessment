# Spotter AI — Weather-Aware Truck Routing

A full-stack app that plans the **safest truck route** between two cities by
combining road routing, weather forecasts, and a configurable risk engine.

Built as a take-home assessment: **React (frontend) + Django REST API
(backend)**.

![stack](https://img.shields.io/badge/React-18-blue) ![django](https://img.shields.io/badge/Django-5.2-0c4b33) ![python](https://img.shields.io/badge/Python-3.12-3776ab)

**🔗 Live demo:** https://spotter-ai-routing.netlify.app
**📼 Video walkthrough:** *(add your Loom link here)*

---

## Screenshots

> Drop screenshots into a `screenshots/` folder (or drag into the GitHub
> issue editor) and reference them like this:

![Route map with risk-colored routes](screenshots/map.png)
![Risk heatmap and 0–48h slider](screenshots/heatmap.png)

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
documented rules. The **scored** wind/load rules (plus sensible extensions so
every wind band has a level):

| Wind | Load | Risk |
|------|------|------|
| ≥ 55 mph | any | **No Travel** |
| 45–54 mph | > 30,000 lb | **No Travel** |
| 45–54 mph | ≤ 30,000 lb | **Severe** |
| 35–44 mph | > 40,000 lb | **Severe** |
| 35–44 mph | ≤ 40,000 lb | **High** |
| 25–34 mph | any | **Moderate** |
| < 25 mph | any | **Low** |

Sensible rain/snow thresholds: heavy rain (≥ 0.50 in/hr) → **Severe**, heavy
snow (≥ 0.50 in/hr) → **No Travel**, moderate snow → **Severe**, etc. A
checkpoint's overall risk is the **worst** of its wind, rain, and snow hazards.

**Average risk** is a distance-weighted score on a 0–4 scale
(0 = Low, 1 = Moderate, 2 = High, 3 = Severe, 4 = No Travel): the sum of each
segment's miles × its severity, divided by total miles. `0.19` ≈ "almost
entirely Low risk".

### Assumptions

- **ETAs use OSRM's routing duration**, which assumes passenger-car speeds. A
  loaded truck would be somewhat slower — this is a deliberate simplification
  (the scoring rules are weather-based, not speed-based).
- Route distances/times can vary between route options because the three
  options are genuinely different roads (OSRM `alternatives` + detour
  waypoints).

---

## Running locally

### Backend (Django)

```bash
cd backend
cp .env.example .env                    # sets DJANGO_DEBUG=1 for local dev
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

Live as of this commit:

| Service | URL |
|---------|-----|
| Frontend | https://spotter-ai-routing.netlify.app |
| Backend | https://spotter-backend-kzp3.onrender.com |

- **Backend** → [Render](https://render.com) (free tier). A
  [`render.yaml`](render.yaml) blueprint is included (or create a **Web
  Service** with build `pip install -r requirements.txt` and start
  `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT`). Set
  `DJANGO_DEBUG=0`, a `DJANGO_SECRET_KEY`, and `CORS_ALLOW_ALL_ORIGINS=1`.
  Pushes to `main` auto-redeploy via the blueprint.
- **Frontend** → [Netlify](https://netlify.com). Build command `npm run
  build`, output directory `dist`, and set `VITE_API_BASE_URL` to the backend
  origin. (Vercel works too — see `frontend/vercel.json`.)

> **Tip:** deploy early and smoke-test `GET /api/health/` from the browser —
> don't wait until the last day.

---

## Demo fallback

If OSRM or Open-Meteo is unreachable, the backend returns deterministic
sample routes and sample weather (spanning all five risk levels), so the demo
**never shows an empty screen**. The API flags this with `used_sample_data`,
and the UI shows a "sample data" banner so it's never mistaken for live data.

---

## Project structure

```
backend/   Django project (config/) + apps (risk, routes, weather, trip)
frontend/  React + TypeScript + Vite + Leaflet
render.yaml  Render deploy blueprint
```
