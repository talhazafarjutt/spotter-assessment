from math import asin, cos, radians, sin, sqrt

import requests
from django.conf import settings

from router.models import FuelStation, GeocodeCache

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
HEADERS = {"User-Agent": "spotter-fuel-route/1.0"}
EARTH_RADIUS_MILES = 3958.8


def haversine_miles(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    d_lat = lat2 - lat1
    d_lon = lon2 - lon1
    a = sin(d_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(d_lon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(a))


def geocode(place):
    cleaned = place.strip()
    cached = GeocodeCache.objects.filter(query__iexact=cleaned).first()
    if cached:
        return {"lat": cached.lat, "lon": cached.lon, "name": cached.display_name}

    params = {
        "q": cleaned,
        "format": "json",
        "limit": 1,
        "countrycodes": "us",
    }
    response = requests.get(NOMINATIM_URL, params=params, headers=HEADERS, timeout=15)
    response.raise_for_status()
    results = response.json()
    if not results:
        return None

    top = results[0]
    found = {
        "lat": float(top["lat"]),
        "lon": float(top["lon"]),
        "name": top["display_name"],
    }
    GeocodeCache.objects.create(
        query=cleaned,
        display_name=found["name"],
        lat=found["lat"],
        lon=found["lon"],
    )
    return found


def get_route(start, finish):
    coords = f"{start['lon']},{start['lat']};{finish['lon']},{finish['lat']}"
    url = f"{OSRM_URL}/{coords}"
    params = {"overview": "full", "geometries": "geojson"}
    response = requests.get(url, params=params, headers=HEADERS, timeout=20)
    response.raise_for_status()
    data = response.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        return None

    route = data["routes"][0]
    geometry = route["geometry"]["coordinates"]
    distance_miles = route["distance"] / 1609.34
    return {"distance_miles": distance_miles, "geometry": geometry}


def measure_route(geometry):
    points = []
    total = 0.0
    prev = None
    for lon, lat in geometry:
        if prev is not None:
            total += haversine_miles(prev[1], prev[0], lat, lon)
        points.append({"lat": lat, "lon": lon, "mile": total})
        prev = (lon, lat)
    return points, total


def sample_points(points, spacing_miles=3):
    sampled = []
    last_mile = None
    for point in points:
        if last_mile is None or point["mile"] - last_mile >= spacing_miles:
            sampled.append(point)
            last_mile = point["mile"]
    if points and sampled[-1] is not points[-1]:
        sampled.append(points[-1])
    return sampled


def stations_near_route(points):
    lats = [p["lat"] for p in points]
    lons = [p["lon"] for p in points]
    margin = 0.5
    candidates = FuelStation.objects.filter(
        lat__gte=min(lats) - margin,
        lat__lte=max(lats) + margin,
        lon__gte=min(lons) - margin,
        lon__lte=max(lons) + margin,
    )

    scan = sample_points(points)
    corridor = settings.ROUTE_CORRIDOR_MILES
    on_route = []
    for station in candidates:
        best_distance = None
        best_mile = None
        for point in scan:
            d = haversine_miles(station.lat, station.lon, point["lat"], point["lon"])
            if best_distance is None or d < best_distance:
                best_distance = d
                best_mile = point["mile"]
        if best_distance is not None and best_distance <= corridor:
            on_route.append({
                "station": station,
                "mile": best_mile,
                "off_route_miles": best_distance,
            })

    on_route.sort(key=lambda item: item["mile"])
    return on_route


def plan_fuel_stops(stations, total_miles):
    max_range = settings.VEHICLE_MAX_RANGE_MILES
    mpg = settings.VEHICLE_MILES_PER_GALLON

    if total_miles <= max_range:
        if not stations:
            return [], None
        cheapest = min(stations, key=lambda s: s["station"].retail_price)
        return [], cheapest

    stops = []
    position = 0.0
    while position + max_range < total_miles:
        reachable = [s for s in stations if position < s["mile"] <= position + max_range]
        if not reachable:
            return None, None
        choice = min(reachable, key=lambda s: (s["station"].retail_price, -s["mile"]))
        stops.append(choice)
        position = choice["mile"]

    return stops, None


def fuel_cost(stops, single_fill, total_miles):
    mpg = settings.VEHICLE_MILES_PER_GALLON
    gallons = total_miles / mpg

    if not stops:
        if single_fill is None:
            return None, gallons
        return round(gallons * single_fill["station"].retail_price, 2), gallons

    cost = 0.0
    first = stops[0]
    cost += (first["mile"] / mpg) * first["station"].retail_price
    for current, nxt in zip(stops, stops[1:]):
        leg = nxt["mile"] - current["mile"]
        cost += (leg / mpg) * current["station"].retail_price
    last = stops[-1]
    cost += ((total_miles - last["mile"]) / mpg) * last["station"].retail_price
    return round(cost, 2), gallons


def build_trip(start_place, finish_place):
    start = geocode(start_place)
    if not start:
        return {"error": f"Could not find location: {start_place}"}, 400
    finish = geocode(finish_place)
    if not finish:
        return {"error": f"Could not find location: {finish_place}"}, 400

    route = get_route(start, finish)
    if not route:
        return {"error": "Could not build a route between those locations"}, 400

    points, total_miles = measure_route(route["geometry"])
    stations = stations_near_route(points)
    stops, single_fill = plan_fuel_stops(stations, total_miles)
    if stops is None:
        return {"error": "No fuel stations found close enough to complete this route"}, 400

    cost, gallons = fuel_cost(stops, single_fill, total_miles)

    return {
        "start": {"query": start_place, "name": start["name"], "lat": start["lat"], "lon": start["lon"]},
        "finish": {"query": finish_place, "name": finish["name"], "lat": finish["lat"], "lon": finish["lon"]},
        "route": {
            "distance_miles": round(total_miles, 1),
            "geometry": route["geometry"],
        },
        "fuel_stops": [serialize_stop(s) for s in stops],
        "gallons_used": round(gallons, 1),
        "total_fuel_cost": cost,
    }, 200


def serialize_stop(stop):
    station = stop["station"]
    return {
        "name": station.name,
        "address": station.address,
        "city": station.city,
        "state": station.state,
        "price_per_gallon": station.retail_price,
        "lat": station.lat,
        "lon": station.lon,
        "mile_marker": round(stop["mile"], 1),
        "off_route_miles": round(stop["off_route_miles"], 1),
    }
