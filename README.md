# Weather-Aware Truck Routing

Compare three truck routes by arrival weather, load, and travel time. The screen shows the recommendation, the other two routes, checkpoints, and a corridor forecast from departure through 48 hours.

The React app sends each comparison to Django. Set `VITE_USE_MOCK=true` to answer from the local sample instead.

## Run the app

Node.js 20 or newer.

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Start the backend as well, then open http://localhost:5173. The sample trip is filled in. Choose **Compare routes**.

```bash
npm run lint
npm run build
```

## Environment

Copy `frontend/.env.example` to `frontend/.env`. Do not commit that file.

| Variable | Purpose |
| --- | --- |
| `VITE_MAPBOX_ACCESS_TOKEN` | Public Mapbox token used to draw the map. |
| `VITE_API_BASE_URL` | API origin. Default `http://localhost:8000/api`. |
| `VITE_USE_MOCK` | `true` uses the local sample. `false` sends `POST /route-analyses/` to the API. |

The request and response keep the same shape either way. A timeout, a service that cannot be reached, a validation error, or an unexpected body is shown on the routes card with **Try again**.

Set `VITE_USE_MOCK=true` to use the local sample without Django.

## Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py runserver
```

`GET http://localhost:8000/api/health/` returns `{"status": "ok", "debugEnabled": true}`.

`POST http://localhost:8000/api/route-analyses/` compares the routes and returns the recommendation, checkpoints, and a 49-hour corridor. A known routing or forecast problem comes back as `detail` with status 400. An unexpected failure is status 500 with `detail` set to “The analysis service failed.” The screen sends this request while `VITE_USE_MOCK` is false.

```bash
pytest
```

Local commands use `config.settings.dev`. Production sets `DJANGO_SETTINGS_MODULE=config.settings.prod` and requires `SECRET_KEY`, `ALLOWED_HOSTS`, and `CORS_ALLOWED_ORIGINS`. Analyses are not stored. Copy `backend/.env.example` and do not commit the filled `.env`.

Each client can request 8 analyses an hour. A later request returns status 429 and `detail` says when to try again. The server log records each Mapbox and Tomorrow.io call with a status and a duration. The log does not include either key.

Forecasts are stored by 0.5° cell for 60 minutes in `backend/.cache`, which is not committed. One analysis fetches at most 20 new cells and at most 3 requests a second. A repeat inside that hour reuses the cells. If Tomorrow.io returns 429, further cells are skipped and the screen shows that the forecast provider is limiting requests. Set `REDIS_URL` only when production should share that cache across processes.

Before a walkthrough, warm the demo trip so those cells are already cached:

```bash
python manage.py seed_demo
```

That compares Chicago, IL to Detroit, MI at 25,000 lb and a 25-mile interval, departing at the next hour. Set the form to that same departure. Mapbox still looks up the roads. Tomorrow.io is not called again until the cache expires.

## What the screen does

- The form asks for origin, destination, a departure within the next 48 hours, load weight, and a checkpoint interval of 10, 25, or 50 miles.
- Three routes are compared. The recommended route stays marked even if another route is selected.
- Selecting a card or a line selects that route on the map. A new comparison selects the recommended route again.
- Checkpoint markers use the risk at the truck’s arrival. The popup shows distance, ETA, wind, rain, and snow.
- The slider picks an hour from 0 through 48. Corridor shading uses the preloaded risk for that hour. Marker colors do not move with the slider. A new comparison returns the slider to departure.

The mock accepts any origin and destination text, then draws one Chicago–Detroit corridor. The banner still shows the names that were typed.

## How a route is chosen

Checkpoint risk is the worst of wind, rain, and snow. Miles belong to the segment between two checkpoints, and that segment uses the worse endpoint. Average risk is weighted by those miles: Low is 1, Moderate is 2, High is 3, Severe is 4, and No travel is 5.

Eligible routes have no no-travel miles. The sort is:

1. Fewest no-travel miles
2. Fewest severe miles
3. Fewest high miles
4. Lowest average risk
5. Shortest travel time

A shared boundary uses the higher band. Rain of 0.25 in/hr is High. Wind of 25 mph is Moderate. Rain of 1.00 in/hr and snow of 3.0 in/hr stay Severe, because No travel is only strictly above those values.

Wind, before the load adjustment:

| Wind | Risk |
| --- | --- |
| under 25 mph | Low |
| 25 mph and above | Moderate |
| 35 mph and above | High |
| 45 mph and above | Severe |
| 55 mph and above | No travel |

Load changes wind only. At 55 mph or more, every load is No travel. From 45 mph through 54 mph, a load above 30,000 lb is No travel. From 35 mph through 44 mph, a load above 40,000 lb is Severe.

| Rain | Risk |
| --- | --- |
| under 0.10 in/hr | Low |
| 0.10 in/hr and above | Moderate |
| 0.25 in/hr and above | High |
| 0.50 in/hr and above | Severe |
| above 1.00 in/hr | No travel |

| Snow | Risk |
| --- | --- |
| under 0.5 in/hr | Low |
| 0.5 in/hr and above | Moderate |
| 1 in/hr and above | High |
| 2 in/hr and above | Severe |
| above 3 in/hr | No travel |

On the sample trip at 25,000 lb, I-69 via Fort Wayne wins because it has no severe miles. I-94 is shorter and has severe miles. I-80 via Toledo has no-travel miles, so it is ineligible. At 45,000 lb the I-94 wind becomes no-travel, and Fort Wayne still wins on no-travel miles.
