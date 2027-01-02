# Singapore Smart City Dashboard

A React and FastAPI application for Singapore that presents near real-time transport, weather, health, and city-service data on interactive maps. Redis shares queried results across API workers so browser refreshes do not multiply requests to Data.gov.sg, LTA DataMall, or OneMap.

## Table of contents

- [How it works](#how-it-works)
- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [Routes](#routes)
- [Project structure](#project-structure)
- [Getting started](#getting-started)
- [Data sources](#data-sources)
- [Cache behavior](#cache-behavior)
- [Configuration](#configuration)
  - [Optional hosted dataset assistant](#optional-hosted-dataset-assistant)
- [Quality and security](#quality-and-security)
- [How development is structured](#how-development-is-structured)
- [Known limitations](#known-limitations)
- [Deployment](#deployment)
- [Acknowledgement](#acknowledgement)
- [License](#license)

## How it works

The TypeScript client in `frontend/` calls versioned JSON endpoints under `/api/v1`. The FastAPI service in `backend/` validates query parameters, normalizes provider responses, and uses Redis for cache-aside reads, distributed refresh locks, TTL jitter, and bounded stale fallback. Provider credentials remain in the API container and are never sent to the browser.

Nginx serves the built React application and proxies `/api` to FastAPI from
the same origin. `compose.yaml` starts Nginx, the API, and Redis together.
The React presentation preserves the original dashboard's compact Open Sans
styling, gradient banner, glossy navigation, slate panels, and OneMap
night map while keeping route-level code splitting and typed data fetching.

## Architecture

The production stack has three services:

- **Web (`web`)**: Nginx serves the compiled React files and forwards `/api/*`
  requests to the API service. It is the only service exposed to the host on
  port `8080`.
- **API (`api`)**: FastAPI owns input validation, provider authentication,
  response normalization, cache policy, and the versioned `/api/v1` contract.
  It is reachable only inside the Compose network on port `8000`.
- **Cache (`redis`)**: Redis stores shared, expiring JSON query results and
  short-lived refresh locks. It is reachable only by the API service.

```mermaid
flowchart LR
    Browser["Browser<br/>React + TypeScript"] --> Web["Web<br/>Nginx"]
    Web --> API["API<br/>FastAPI"]
    API --> Features["Feature packages<br/>routes + services"]
    Features --> Redis["Cache<br/>Redis"]
    Features --> Providers["Data providers<br/>Data.gov.sg · LTA DataMall · OneMap"]
```

### Request flow

1. A React page loads its typed query through TanStack Query. Browser state
   covers navigation and UI controls; it never contains provider credentials or
   connects to Redis.
2. The browser requests the same-origin URL, for example
   `/api/v1/weather/realtime`. Nginx forwards that request to FastAPI.
3. FastAPI validates parameters and dispatches to the owning feature route.
   The route delegates domain orchestration to its colocated service, which
   checks the shared cache using normalized request parameters.
4. On a cache hit, FastAPI reuses the cached provider result. On a miss, one
   request acquires a short Redis lock and queries the upstream provider.
   Concurrent requests wait for the cached result rather than duplicating the
   upstream call.
5. Feature routes delegate domain and cross-domain orchestration to colocated
   services. Feature-owned presenters transform provider payloads into stable
   view models that the API returns with cache metadata.
6. React renders the result. Live-data panels can show loading, refresh,
   stale, empty, or error states.

### Data ownership and resilience

- **React** owns presentation and short-lived browser query state. TanStack
  Query reduces unnecessary refetches but Redis remains the cross-user and
  cross-worker cache.
- **FastAPI** handles provider API requests and owns `BACKEND_*` credentials.
  The browser loads public assets, such as OneMap tiles, directly. Provider
  field changes stay isolated from UI components.
- **Redis** is a cache, not the system of record. It contains no credentials,
  no browser sessions, and no traffic-camera image bytes. The `redis-data`
  Docker volume preserves cache contents across normal container restarts.
- If an upstream provider fails after a successful request, FastAPI can return
  a bounded stale cached response with `meta.stale=true`. If Redis is optional
  and unavailable, the API degrades to uncached provider reads and reports the
  degraded state in response metadata.

## Tech stack

| Layer | Technology | Purpose |
| --- | --- | --- |
| Web | React, TypeScript, Vite, React Router, TanStack Query | Typed dashboard UI, routing, and browser-side query state |
| Maps / charts | React Leaflet, Plotly React | Interactive maps and data visualizations |
| API | Python **≥ 3.12**, FastAPI, Pydantic, HTTPX | Validation, provider access, normalization, and JSON APIs |
| Dataset assistant | LangGraph, OpenAI Decisions API | Typed intent classification and Data.gov.sg lookup |
| Shared cache | Redis 7 | Shared expiring results, refresh locks, and stale fallback |
| Package managers | [uv](https://docs.astral.sh/uv/) and npm | Dependency installation and lockfiles |
| Tests | pytest, Vitest, Testing Library | Backend and frontend automated tests |
| Quality / security | Ruff, mypy, Bandit, pip-audit, ESLint, TypeScript, npm audit, GitHub CodeQL | Static analysis, dependency auditing, and CI checks |
| Deploy | Docker Compose and Nginx | Local and containerized runtime |

## Routes

React Router lazy-loads each view. Every route has typed loading, error,
refreshing, stale-data, and empty states. Maps use OneMap tiles through React
Leaflet and can be zoomed with the mouse wheel. Charts use a lazy route-level
Plotly basic bundle rather than loading the full chart library on every page.

### Main Dashboard (`/`)

![Main Dashboard with Woodlands and Tuas checkpoint cameras, the live conditions map, and weather, forecast, incident, and disease-cluster summaries](assets/img/main_page.jpg)

Operational overview. Checkpoint cameras (Woodlands Causeway and Tuas Second
Link) sit beside a map that starts empty; taxi, camera, incident, and
variable-message-sign layers are opt-in. A compact rail-status panel beside
the live-data indicator shows the network status, update time when available,
and a **View all lines** dropdown. The right rail shows flood and lightning
counts, average PSI, the next 24-hour forecast, incident and faulty-light
counts, and dengue/Zika cluster counts.

### Ask and Visualise Data.Gov datasets (`/datasets/visualise`)

Use **Search with assistant** (or press Enter) with a topic, dataset ID, official
dataset link, or a request such as “Find a public dataset on cycling paths and
show it on the map.” Results come from Data.gov.sg, ranked within each batch
by matching terms in titles, agencies, and formats. Use **Load more datasets**
to check more catalog pages.

The badge beside **Search datasets** shows whether the backend has the hosted
assistant enabled, not whether the provider is reachable. When disabled, the
button says **Search datasets** and uses keyword search without contacting a
hosted model. When enabled, the assistant classifies the request and suggests a
view. If classification is unavailable, search automatically shows keyword
results with a notice. When the assistant identifies an unrelated request or an
unsupported source, it stops without searching. Search only reads catalog
metadata; select a result to load a preview into the Visualisation dashboard.

The workspace provides a Singapore map for supported spatial data, bar and
line charts, and a data table. Filter by text, number, date, or Boolean value,
and choose count, sum, or average to explore the loaded preview. Results
identify the original dataset; previews and aggregations may cover only part
of it.

### Weather Metrics (`/weather/realtime`)

![Weather Metrics with averaged temperature, rainfall, humidity, wind, lightning, flood, and WBGT readings beside the sensor map](assets/img/weather_metrics.jpg)

Averaged temperature, rainfall, humidity, wind, lightning, flood, and WBGT
readings sit beside a map. Each sensor type has its own location toggle, and
markers stay hidden until that toggle is selected. On desktop, the metric
cards stretch to the height of the map panel. A view toggle switches the sensor
map to the latest georeferenced 70 km weather-radar image.

### Weather Forecast (`/weather/forecast`)

Shows one Data.gov.sg/NEA forecast at a time in this tab order: **Next 2 hours**,
**Next 24 hours**, and **Next 4 days**. Use Left/Right Arrow, Home, or End to
switch tabs with the keyboard. The 4-day outlook comes from NEA's
[Data.gov.sg forecast dataset](https://data.gov.sg/datasets/d_f131f6e343bf8168e4057a04c4326a0a/view).
`GET /api/v1/weather/forecasts` returns all available horizons,
their individual cache metadata, and per-period errors; the existing
`GET /api/v1/weather/forecasts/{period}` endpoint remains available for one
period at a time. The home dashboard continues to show its compact 24-hour
summary.

### Daily Health & Environment (`/environment`)

![Daily Health and Environment with the UV chart, dengue and Zika cluster lists, and the regional PSI map](assets/img/daily_health_env_watch.jpg)

The regional PSI map sits between the dengue and Zika cluster lists and the
right rail, where the Exposure (UV) chart sits above air quality, the PSI
legend, and pollutant health bands. On desktop, the layout adapts to viewport
height and longer lists and details scroll inside their panels. On smaller
screens, panels stack. Map toggles control PSI and cluster markers; selecting
a mapped cluster from its list enables its layer and centres the map on it.

### Healthcare Wait Times (`/healthcare`)

![Healthcare wait times table for NHG and NUHS emergency departments](assets/img/healthcare_wait_times.jpg)

Official emergency-department queue estimates in a hospital-by-row table. Each
hospital name links to its official source page. **LAST UPDATED (from data
source)** shows the date and time reported there, not the dashboard's fetch
time. Data limitations appear in a status banner.

### Road & Transport (`/transport`)

![Road and Transport network map with live counts and current road advisories](assets/img/road_transport.jpg)

An operations map with taxi, live traffic-camera, speed-camera, road-incident,
variable-message-sign, faulty-traffic-light, and live traffic-speed layers.
Cameras, road alerts, and faulty traffic lights are enabled by default; speed
cameras and traffic speed bands are optional. Speed-band lines are fetched from
LTA DataMall only when enabled at zoom level 15 or closer. The backend caches
the five-minute feed and filters it to the visible map bounds.
Fault-light coordinates are converted from SVY21, with blackout alarms shown
in red and flashing-yellow alarms in yellow. Speed-camera markers refresh from
Data.gov.sg at API startup, with `data/speed_camera.json` as a fallback. The optional
**Bridges / Underpasses / Flyovers** layer displays LTA's polygon structures
with a consistent style and hover details. Network metrics and road advisories
sit to the left of the map; rail advisories sit to the right. On desktop, the
Current incidents panel fills the space below the network summary alongside
the map.

### Expressway travel times (`/transport/travel-times`)

![Estimated expressway travel times grouped by expressway, direction, and route](assets/img/estimated_travel_times.jpg)

Point-to-point estimates from LTA DataMall are grouped into separate cards
by expressway and direction. Each card shows only **Direction**, **Route**,
and **Estimate**, using compass headings such as Eastbound and Southbound
for supported expressways.

### Traffic cameras (`/transport/cameras`)

![Traffic camera gallery showing named checkpoint and expressway feeds](assets/img/traffic_conditions_from_lta_traffic_cameras.jpg)

A dense gallery of traffic-camera images. Names come from
`data/lta_camera_id_mapping.json`.

### Station crowding (`/transit/crowding`)

MRT/LRT realtime station crowding as a station list with one colour indicator
per station. The line selector on the right of the panel header limits the
list to one MRT or LRT line. The shared reporting period is centred above
the grid. Station names come from
`data/MRTLRTStations.json`. CE1 is Bayfront (CC34) and CE2 is Marina Bay (CC33).

### Station crowd forecast (`/transit/crowding/forecast`)

![MRT and LRT station crowd forecast with a colour cell for each 30-minute interval](assets/img/station_crowd_forecast.jpg)

The same station colour-indicator grid as realtime crowding, extended across
LTA's 30-minute forecast intervals from 00:00 to 23:30. The line selector on
the right of the panel header limits the grid to one MRT or LRT line.

### Bus arrivals (`/transit/buses`)

![Bus arrival timings for a stop code, with a service search and the OneMap night map](assets/img/bus_arrival_search.jpg)

Bus arrival timings for a five-digit stop code, with soonest or service-number
sorting and a service filter. Service badges use operator colours: purple for
SBS Transit, red for SMRT, yellow for Go-Ahead, and green for Tower Transit.
An unrecognised or missing operator uses the default blue badge.
The arrival queue also presents services left to right from soonest to latest,
with each operator-coloured service number shown in an arrow and its estimate
below. Destination text such as “Towards …” wraps to fit the arrival card.

Arrival times use white text and a load colour: green for seats available
(`SEA`), yellow for standing available (`SDA`), red for limited standing
(`LSD`), and grey when load data is unavailable. Each bus can show a
single-deck, double-deck, or bendy-bus icon and a wheelchair icon when LTA
reports `WAB`. A missing arrival estimate displays **No Est. Available**.

Service-route search displays one independently scrollable stop table per
direction, with its operator at the top right and the same arrival chips.
Stops are numbered 1..N independently in each direction, and the same number
appears on the corresponding route-stop map marker. On desktop, the direction
cards share the available height beside the map.
The map also plots the latest LTA-reported positions for buses in the selected
stop arrivals or searched service, using a common bus symbol and an
operator-coloured service-number badge. Searched route stops and bus-marker
backgrounds use red for direction 1 and orange for direction 2 instead of
connecting lines. It refreshes every 30 seconds for a stop search and every
two minutes for a service search. These are reported snapshots, not continuous
vehicle tracking. Use **Show All Singapore Bus Stops** above the map to plot
the stop directory.

### Nearby Facilities (`/nearby`)

![Nearby facilities for a selected address, with bus-stop service numbers and map markers for enabled facility layers](assets/img/nearby_facilities.jpg)

Address search and Use my location stay visible. The map pans to a suggested
address after it is selected. Getting around, Park and charge, and Food &
Amenities lists, plus map markers, appear only after a postal address or
location is selected. Bus stops, taxi stands, carparks, bicycle parking, and
EV chargers come from LTA DataMall. The Getting around tab omits separate
MRT/LRT station markers because the base map already shows those lines.
Park and charge layers start off; select carparks or bicycle parking to show
them on the map. Active toggles show a check indicator and appear in the map
legend. The map no longer displays a prompt to enable a layer.
Nearby bus-stop listings show service-number badges only and are not limited
to five stops. Each stop and its map popup show the stop identifier, name,
road/location, distance, and service numbers without arrival estimates. Each
facility type has a show/hide toggle. The map plots returned facilities within
2 km only for enabled layers in the selected tab, and the legend shows those
enabled layers. If they have no mapped facilities, the map displays a notice.

## Project structure

```
backend/
  main.py              # Stable ASGI entry point (uvicorn backend.main:app)
  agents/              # LangGraph orchestrator and dataset processor
  conf/                # Backend configuration
    data_source_config.yml # Static provider URLs and dataset configuration
    settings.py            # Runtime environment settings
  contracts/           # Shared API responses and provider data shapes
  exceptions/          # Shared error types and handlers
  infra/               # Runtime infrastructure
    cache/             # Redis-backed JSON cache
    http/              # Shared HTTP client for upstream providers
    startup/           # FastAPI assembly, service registry, and resource lifecycle
  features/            # Domain packages colocating routes, services, and presenters
    dashboard/          # Cross-domain dashboard aggregation
    datasets/           # Data.gov.sg catalog and selected-dataset previews
    environment/        # Environmental indices and disease clusters
    health/             # Liveness and readiness endpoints
    healthcare/         # Emergency-department wait times
    locations/          # OneMap search and nearby transit lookups
    nearby/             # Nearby page aggregation across domains
    transport/          # Road transport, cameras, travel times
    transit/            # Buses, rail status, and crowding
    weather/            # Weather observations, forecasts, and radar
    shared/             # Cross-feature provider, paging, and presenter helpers
frontend/              # Strict TypeScript React application
docker/                # API/web images, Nginx, and build-only data utilities
  scripts/             # Camera mapping refresh utility and parser dependency
compose.yaml           # Web, API, and Redis development/production stack
data/
  lta_camera_id_mapping.json # Traffic-camera ID to display-name mapping
  speed_camera.json          # Static speed-camera locations
  MRTLRTStations.json        # MRT/LRT station names and coordinates
tests/
  api/                 # FastAPI route and presenter tests
  integration/         # Provider-backed route tests
  contract/            # OpenAPI contract tests
  fixtures/            # Sanitized provider responses
```

## Data sources

Provider URLs and dataset IDs remain centralized in
`backend/conf/data_source_config.yml` and are loaded with `yaml.safe_load`.

- **Data.gov.sg**: realtime temperature, rainfall, humidity, wind, lightning,
  flood alerts, 70 km weather-radar images, PSI, UV, WBGT, 2-hour/24-hour/4-day
  forecasts, taxi availability, traffic cameras, dengue/Zika clusters, and
  public amenities (parks, sports fields, recycling bins, and hawker centres),
  speed-camera location data, plus the LTA vehicular bridge, underpass, and
  flyover GeoJSON dataset. Speed-camera locations are fetched from the
  [speed-camera dataset](https://data.gov.sg/datasets/d_983804de2bc016f53e44031d85d1ec8a/view)
  at API startup; `data/speed_camera.json` is the fallback snapshot used if
  Data.gov.sg is unavailable.
- **LTA DataMall**: traffic incidents, faulty traffic lights, variable message
  signs, travel times, carpark availability, taxi stands, bicycle parking,
  EV chargers (EVCBatch), bus stops/services/arrivals, train status,
  crowding, and crowd forecasts. Traffic-camera display names are generated
  from [Annex G of the DataMall API User Guide](https://datamall.lta.gov.sg/content/dam/datamall/datasets/LTA_DataMall_API_User_Guide.pdf).
- **OneMap**: address search, authentication, and night map tiles. Starting
  zoom and enabled layers vary by page.

Provider payloads are converted to stable frontend view models; React does not
depend on provider-specific field names.

## Cache behavior

Redis keys are versioned and parameter-aware. Live arrivals use a short TTL,
most realtime feeds use two minutes, crowd data uses longer TTLs, and reference
or dataset responses use hourly/daily TTLs. Fresh values receive TTL jitter to
avoid synchronized expiry. A short distributed lock coalesces concurrent cache
misses, while a bounded stale copy is returned when a provider fails. Responses
include cache state, fetch time, age, stale state, and Redis degradation metadata.

## Getting started

Recommended: Docker Desktop with Compose. For native development, install
Python 3.12+, [uv](https://docs.astral.sh/uv/getting-started/installation/),
Node.js 22+, and Redis 7.

### Environment variables

Copy `.env.example` to `.env` and add the provider credentials required by the
feeds you want to use:

```env
BACKEND_DATA_GOV_API_KEY=your_data_gov_api_key_here
BACKEND_LTA_API_KEY=your_lta_api_key_here
BACKEND_ONEMAP_EMAIL=your_onemap_email_here
BACKEND_ONEMAP_EMAIL_PASSWORD=your_onemap_password_here
```

| Variable | Where to get it | Used for |
| --- | --- | --- |
| `BACKEND_DATA_GOV_API_KEY` | [Request a key](https://guide.data.gov.sg/developer-guide/api-overview/how-to-request-an-api-key) | Weather, environment, taxis, cameras, and datasets |
| `BACKEND_ONEMAP_EMAIL` / `BACKEND_ONEMAP_EMAIL_PASSWORD` | [OneMap register](https://www.onemap.gov.sg/apidocs/register) | Address search |
| `BACKEND_LTA_API_KEY` | [DataMall request form](https://datamall.lta.gov.sg/content/datamall/en/request-for-api.html) | Road, bus, and rail feeds |
| `BACKEND_REDIS_URL` | Local or managed Redis | Shared expiring query cache |

Compose passes OneMap credentials to the API container at runtime; they are
not Docker build arguments. A non-empty `BACKEND_ONEMAP_API_KEY` takes
precedence over email/password, so clear it if you want the backend to obtain
tokens with your OneMap account. After changing `.env`, recreate the API
container with `docker compose up -d api`. Without OneMap credentials, address
search returns `503`; public map tiles do not require these credentials.

See [Configuration](#configuration) for runtime settings and for the
provider URLs in `backend/conf/data_source_config.yml`.

### Programming language and frameworks

- **Python 3.12+**: FastAPI, Pydantic, HTTPX, and Redis.
- **TypeScript**: React, Vite, React Router, TanStack Query, React Leaflet,
  and Plotly React.
- **Infrastructure**: Docker Compose, Nginx, and Redis 7.

### Steps to start locally

Clone the repository and create the environment file:

```bash
git clone https://github.com/qzq92/Land-Transport-Weather-Dashboard.git
cd Land-Transport-Weather-Dashboard
cp .env.example .env
```

In PowerShell, use `Copy-Item .env.example .env` for the last step. Add your
provider credentials to `.env`, then start the stack:

```bash
docker compose up --build
```

The API image build fetches the latest DataMall API User Guide, parses Annex G,
and refreshes the image's `data/lta_camera_id_mapping.json` before packaging it.
The build fails if the PDF cannot be fetched or its Annex G table cannot be
validated, rather than silently using an old mapping. To refresh the checked-in
JSON before a local build, run:

```bash
uv run --no-project --with-requirements \
  docker/scripts/requirements-camera-mapping.txt \
  python docker/scripts/update_camera_mapping.py
```

The script updates `data/lta_camera_id_mapping.json` atomically and leaves the
existing file unchanged if fetching or parsing fails.

Open [http://localhost:8080](http://localhost:8080). Compose persists Redis
data in the named `redis-data` volume and waits for API/Redis health checks.
FastAPI port 8000 is internal to the Compose network; use
`http://localhost:8080/api/v1/docs` for API documentation.

For native development, start FastAPI from the repository root:

```bash
uv sync --all-groups
uv run uvicorn backend.main:app --reload --port 8000
```

In a second terminal at the repository root, start the frontend:

```bash
cd frontend
npm ci
npm run dev
```

The Vite server runs at `http://localhost:5173` and proxies API requests to
FastAPI. Start a local Redis instance or set `BACKEND_REDIS_URL`; the API can
degrade to uncached provider reads when Redis is optional.

`uv.lock` and `frontend/package-lock.json` record resolved dependencies.
The API image installs from the frozen uv lockfile, and the web image uses
`npm ci` with the npm lockfile.

`compose.yaml` is the standard Docker Compose entry point. It builds and
networks the web and API images, starts Redis, applies health checks, and
provides the named cache volume.

### Tests and lint

```bash
uv sync --all-groups
uv run pytest
uv run ruff check backend tests
uv run mypy backend
uv run bandit -r backend -c pyproject.toml -ll
uv run pip-audit --skip-editable
cd frontend
npm ci
npm audit --audit-level=high
npm run lint
npx tsc -b --pretty false
npm test
npm run build
```

## Configuration

Runtime settings are defined in `backend/conf/settings.py` and come from
environment variables (see `.env.example`). Compose injects them into the API
container. Static provider URLs live in `backend/conf/data_source_config.yml`
and are loaded with `yaml.safe_load`. Credentials are never written there.

The defaults below describe the Compose setup and `.env.example` unless noted.

| Parameter | Default | Purpose |
| --- | --- | --- |
| `WEB_PORT` | `8080` | Host port published by the Nginx container |
| `BACKEND_APP_NAME` | Land Transport, Weather and Healthcare Dashboard API | OpenAPI service title |
| `BACKEND_API_PREFIX` | `/api/v1` | URL prefix for versioned JSON routes |
| `BACKEND_CORS_ORIGINS` | `["http://localhost:5173"]` | Exact browser origins allowed when Vite calls the API directly. Production traffic is same-origin through Nginx |
| `BACKEND_HTTP_TIMEOUT_SECONDS` | `15` | Timeout for one upstream provider request |
| `BACKEND_HTTP_MAX_CONNECTIONS` | `100` | Maximum open HTTP connections to providers |
| `BACKEND_HTTP_MAX_KEEPALIVE_CONNECTIONS` | `20` | Idle connections kept open for reuse |
| `BACKEND_REDIS_URL` | `redis://localhost:6379/0` | Redis address. Compose overrides this to `redis://redis:6379/0` |
| `BACKEND_REDIS_REQUIRED` | `false` | When `true`, the API refuses to start without Redis. When `false`, it serves uncached provider reads if Redis is down |
| `BACKEND_REDIS_TIMEOUT_SECONDS` | `1` | Timeout for one Redis command |
| `BACKEND_CACHE_VERSION` | `v1` | Key prefix. Change it to retire cached payloads after a response-shape change |
| `BACKEND_CACHE_TTL_SECONDS` | `120` | Default fresh lifetime when a route does not set its own TTL |
| `BACKEND_CACHE_STALE_SECONDS` | `3600` | Extra time a previous payload is kept for stale fallback |
| `BACKEND_CACHE_TTL_JITTER_RATIO` | `0.1` | Random spread applied to fresh TTLs so keys do not expire together |
| `BACKEND_CACHE_LOCK_SECONDS` | `15` | How long one worker may hold the refresh lock |
| `BACKEND_CACHE_LOCK_WAIT_SECONDS` | `1` | How long other workers wait for that refresh before using a stale copy |
| `BACKEND_DATA_GOV_API_KEY` | empty | Sent to Data.gov.sg feeds when configured |
| `BACKEND_LTA_API_KEY` | empty | LTA DataMall credential. Required for road, bus, and rail feeds |
| `BACKEND_ONEMAP_EMAIL` | empty | OneMap account email used to obtain a search token |
| `BACKEND_ONEMAP_EMAIL_PASSWORD` | empty | OneMap account password used with the email above |
| `BACKEND_ONEMAP_API_KEY` | empty | Pre-issued OneMap token. Used instead of email and password when set |
| `VITE_API_BASE_URL` | empty | Optional absolute API origin for the frontend. Leave empty so the browser calls same-origin `/api` |
| `BACKEND_ASSISTANT_ENABLED` | `false` | Enables hosted interpretation for the dataset workspace |
| `BACKEND_OPENAI_API_KEY` | empty | Server-only API key required for Decisions API classification when the assistant is enabled |
| `BACKEND_DECISION_MODEL` | `gpt-6-luna` | OpenAI Decisions model used for scope and view classification |
| `BACKEND_RATE_LIMIT_PER_MINUTE` | `20` | Maximum Decisions API calls per process per minute |

### Optional hosted dataset assistant

Set `BACKEND_OPENAI_API_KEY` in your local `.env`, then set
`BACKEND_ASSISTANT_ENABLED=true` and restart the local API, or run
`docker compose up -d api` to apply the updated environment to the API
container. The Decisions API classifies the original query; the workflow then
uses the Data.gov.sg lookup tool to search that query directly. If no datasets
match, there is no second model request. Only the query text is sent to the
Decisions API; dataset records, geometries, and Data.gov.sg credentials are
not sent. The same workspace action still supports ranked keyword and exact
ID/link lookup when the hosted assistant is disabled or unavailable.

### Display settings

Bus operator codes, badge colours, and display names are defined in
[`frontend/src/config/busOperators.ts`](frontend/src/config/busOperators.ts).
These settings do not affect the load colours used for arrival times.

### Provider URLs

Each key in `backend/conf/data_source_config.yml` is a public endpoint.
Update it there when a provider moves a feed; do not hardcode the URL in a
route or client.

| Key | Purpose |
| --- | --- |
| `DATA_GOV_REALTIME_API_BASE` | Data.gov.sg v2 realtime API root, including weather sensor readings |
| `SPEED_CAMERAS_DATASET_API_URL` | Published Data.gov.sg speed-camera records loaded at API startup |
| `TAXI_API_URL` | Available-taxi locations |
| `TRAFFIC_IMAGES_API_URL` | Traffic-camera image metadata |
| `WEATHER_2H_FORECAST_URL` | Two-hour area weather forecast |
| `WEATHER_24H_FORECAST_URL` | Next 24-hour forecast |
| `WEATHER_4D_FORECAST_URL` | Four-day weather outlook |
| `WEATHER_RADAR_70KM_URL` | Latest georeferenced 70 km weather-radar image |
| `FLOOD_ALERTS_URL` | Flood alerts |
| `LIGHTNING_URL` | Lightning observations |
| `PSI_URL` | Pollutant Standards Index readings |
| `UV_URL` | Ultraviolet index |
| `WBGT_URL` | Wet-bulb globe temperature (heat stress) |
| `TRAFFIC_INCIDENTS_URL` | Road incidents |
| `TRAFFIC_SPEED_BANDS_URL` | LTA live road speed segments |
| `FAULTY_TRAFFIC_LIGHTS_URL` | Faulty traffic lights |
| `VMS_URL` | Variable message signs |
| `EV_CHARGING_URL` | EV charging points |
| `EV_CHARGING_BATCH_URL` | Batched EV charger feed (`EVCBatch`) |
| `BUS_STOPS_URL` | Bus-stop catalogue |
| `TAXI_STANDS_URL` | Taxi stands |
| `BICYCLE_PARKING_URL` | Bicycle parking |
| `BUS_SERVICES_URL` | Bus-service catalogue |
| `BUS_ROUTES_URL` | Bus-route stop sequences |
| `BUS_ARRIVAL_URL` | Live bus arrivals for one stop |
| `CARPARK_AVAILABILITY_URL` | Carpark availability |
| `EST_TRAVEL_TIMES_URL` | Expressway travel-time estimates |
| `PCD_REALTIME_URL` | Realtime MRT/LRT station crowding |
| `PCD_FORECAST_URL` | Forecast MRT/LRT station crowding |
| `TRAIN_SERVICE_ALERTS_URL` | Aggregate train-service status |
| `TTSH_EMERGENCY_WAIT_URL` | Tan Tock Seng Hospital emergency-queue page |
| `WOODLANDS_EMERGENCY_WAIT_URL` | Woodlands Health emergency-care page |
| `KTPH_EMERGENCY_WAIT_URL` | Khoo Teck Puat Hospital emergency-queue page |
| `NUHS_EMERGENCY_WAIT_URL` | NUHS emergency-department wait-time page |
| `ONEMAP_TOKEN_URL` | OneMap authentication |
| `ONEMAP_SEARCH_URL` | Address search |
| `ONEMAP_NEAREST_BUS_STOPS_URL` | Nearest bus stops |
| `ONEMAP_NEAREST_MRT_STOPS_URL` | Nearest MRT stops |
| `PARKS_POLL_DOWNLOAD_URL` | Parks dataset |
| `SPORTS_FIELDS_POLL_DOWNLOAD_URL` | Sports-fields dataset |
| `RECYCLING_BINS_POLL_DOWNLOAD_URL` | Recycling-bin dataset |
| `HAWKER_CENTRES_POLL_DOWNLOAD_URL` | Hawker-centre dataset |
| `DENGUE_POLL_DOWNLOAD_URL` | Dengue-cluster dataset |
| `ZIKA_POLL_DOWNLOAD_URL` | Zika-cluster dataset |
| `VEHICULAR_STRUCTURES_POLL_DOWNLOAD_URL` | LTA vehicular bridge, underpass, and flyover GeoJSON dataset |

## Quality and security

GitHub Actions with native tooling and
GitHub’s built-in code scanning:

| Workflow | Checks |
| --- | --- |
| [`.github/workflows/lint.yml`](.github/workflows/lint.yml) | Ruff, mypy, Bandit, pip-audit, pytest, OpenAPI contract, ESLint, `tsc`, Vitest, production build, `npm audit`, Docker Compose smoke test (Redis required) |
| [`.github/workflows/codeql.yml`](.github/workflows/codeql.yml) | CodeQL static analysis for Python (`backend/`, `tests/`, `conf/`) and JavaScript/TypeScript (`frontend/`) on push, pull request, and weekly schedule |
| [`.github/workflows/code-quality-suggestions.yml`](.github/workflows/code-quality-suggestions.yml) | Advisory PR review: Ruff and ESLint inline comments on changed lines, plus a sticky summary (does not block merge) |
| [`.github/dependabot.yml`](.github/dependabot.yml) | Weekly dependency update PRs for uv, npm, and GitHub Actions |

CI runs on every push and pull request to `main`. CodeQL findings appear under
the repository **Security** tab when GitHub Advanced Security or the public
repository CodeQL feature set is enabled for your org.

## How development is structured

- Keep provider URLs centralized in `backend/conf/data_source_config.yml`.
- Keep route handlers thin; provider access belongs in backend clients and
  normalization/caching belongs in services.
- Keep React server state in TanStack Query and local interaction state inside
  the smallest relevant component.
- Keep TypeScript strict and do not use `any` to bypass API contracts.
- Keep script files at or under 700 lines.
- Add or update a unit test with each behaviour change.
- Never connect the browser directly to Redis or expose provider credentials.

## Known limitations

- Live bus arrivals require a bus stop code. The service box looks up the
  route, and the filter on the arrival board only narrows services already
  calling at that stop.
- Healthcare wait times are read from official hospital pages on the server
  and cached for 30 minutes. Hospital coverage and fields vary by page;
  estimates are informational and should not be used to delay emergency
  care.
- A cold catalog lookup searches a bounded set of metadata pages. Continue
  searching for more results. CSV previews are limited to 200 rows; maps
  support coordinate columns or bounded GeoJSON previews. Large GeoJSON and
  unsupported formats link to the original dataset, and charts and filters
  operate only on the loaded preview. There is no cross-dataset joining,
  address geocoding, or saved-dashboard builder.
- Some LTA traffic-camera images may be unavailable as feeds are retired.
  Unmapped camera IDs fall back to the provider ID when
  `data/lta_camera_id_mapping.json` has no name.
- The rail banner uses LTA's aggregate train-status value. "View all lines"
  lists each line, but a disruption is not attributed to a specific line.
- Crowd realtime and forecast grids stay empty when LTA DataMall returns
  HTTP 403 for the configured key. The station-by-time grid renders once
  that feed is authorized.
- Road and nearby pages do not yet include ERP gantries. The speed-camera
  source dataset covers January–December 2019 and was last updated in June 2024,
  so startup refreshes reproduce the currently published data rather than
  guaranteeing camera deployments are current.
- Cache refresh is request-driven. A dedicated refresh worker should be added
  only if production measurements show unacceptable cold-cache latency.

## Deployment

With provider credentials configured in `.env`, build and start the stack in
the background:

```bash
docker compose up --build -d
docker compose ps
```

Verify Nginx at `/healthz` and API readiness at `/api/v1/health/ready` on
the configured `WEB_PORT`. Redis keeps its cache in the named `redis-data`
volume across normal container rebuilds and restarts. See [DEPLOYMENT.md](DEPLOYMENT.md)
for operational details and rollback guidance.

## Acknowledgement

This dashboard uses public services and data provided by:

- [Data.gov.sg](https://data.gov.sg/) for weather, environmental, healthcare,
  and public-data feeds.
- [LTA DataMall](https://datamall.lta.gov.sg/content/datamall/en.html) for
  transport, traffic, bus, and rail data.
- [OneMap](https://www.onemap.gov.sg/) for address search, authentication, and
  map tiles.

![OneMap](assets/img/om_logo.jpg)

Provider terms, attribution requirements, availability, and rate limits remain
applicable to each service.

## License

This project is licensed under the [GNU General Public License v3.0](LICENSE).
