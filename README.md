# Fuel Route Planner

A Django REST Framework API that plans a driving route between two US
locations, picks cost-effective fuel stops along the way, and reports the
total fuel cost.

The vehicle has a maximum range of 500 miles and does 10 miles per gallon,
so longer trips show several fuel stops.

## How it works

- Geocoding uses Nominatim (OpenStreetMap), which is free and needs no API key.
- Routing uses OSRM (OpenStreetMap), which is free and needs no API key.
- Fuel stations come from `data/fuel-prices.csv`. Each station is placed on the
  map using its city and state, matched against a bundled US city coordinate
  file (`data/us_cities.csv`, from GeoNames).
- Stations within 10 miles of the route are considered. Walking the route, the
  planner keeps choosing the cheapest reachable station before the tank would
  run dry, so the chosen stops are the cost-effective ones.

## Setup

```
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp .env.example .env
venv/bin/python manage.py migrate
venv/bin/python manage.py load_data
venv/bin/python manage.py runserver
```

Open `.env` and set `DJANGO_SECRET_KEY` to a long random value, for example:

```
python -c "import secrets;print(secrets.token_urlsafe(50))"
```

The real `.env` is git-ignored; only `.env.example` is committed.

`data/fuel-prices.csv` is a sample file with the same columns as the official
fuel price file (OPIS Truckstop ID, Truckstop Name, Address, City, State,
Rack ID, Retail Price). To use the official file, drop it in as
`data/fuel-prices.csv` (or pass `--file path`) and run `load_data` again.

## API

Built with Django REST Framework. The endpoint is an `APIView` and the query
parameters are validated by a serializer.

`GET /api/route?start=<location>&finish=<location>`

Example:

```
curl -G "http://127.0.0.1:8000/api/route" \
  --data-urlencode "start=New York, NY" \
  --data-urlencode "finish=Los Angeles, CA"
```

(A plain URL must have its spaces encoded, e.g.
`...?start=New%20York,%20NY&finish=Los%20Angeles,%20CA`. The `-G` form above
lets curl do that for you.)

Response:

```json
{
  "start": {"query": "...", "name": "...", "lat": 0, "lon": 0},
  "finish": {"query": "...", "name": "...", "lat": 0, "lon": 0},
  "route": {"distance_miles": 2793.9, "geometry": [[lon, lat], ...]},
  "fuel_stops": [
    {"name": "...", "city": "...", "state": "..", "price_per_gallon": 3.0,
     "lat": 0, "lon": 0, "mile_marker": 461.5, "off_route_miles": 2.1}
  ],
  "gallons_used": 279.4,
  "total_fuel_cost": 843.89
}
```

The `route.geometry` is the map of the route (GeoJSON coordinate list).

## Security

The app follows Django's security best practices:

- `DEBUG` is off by default and read from `DJANGO_DEBUG`.
- `SECRET_KEY` is read from `DJANGO_SECRET_KEY` (never commit a real key).
- `ALLOWED_HOSTS` is read from `DJANGO_ALLOWED_HOSTS` (defaults to localhost).
- Security middleware is enabled, sending `X-Frame-Options: DENY`,
  `X-Content-Type-Options: nosniff`, and a `same-origin` referrer policy.
- The map page is served with a Content-Security-Policy header.
- CSRF protection middleware is enabled; the API is read-only and only
  accepts GET requests.
- User input is length-limited and request body size is capped.
- External map services are called with timeouts, and failures return a
  clean 502 instead of leaking a stack trace.
- CDN scripts use Subresource Integrity hashes.

For an HTTPS deployment, set these so TLS protections turn on:

```
export DJANGO_DEBUG=false
export DJANGO_SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(50))')"
export DJANGO_ALLOWED_HOSTS=your-domain.com
export DJANGO_SSL_REDIRECT=true
python manage.py check --deploy
```

With those set, `check --deploy` reports no issues. HSTS, SSL redirect, and
secure cookies are only enabled under HTTPS so local HTTP testing still works.

## Map view

Open `http://127.0.0.1:8000/` in a browser for a simple form that draws the
route and fuel stops on a Leaflet map.
```
