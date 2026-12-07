import json
import math
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

EARTH_RADIUS_M = 6371000.0

GEOJSON_PATHS = [
    Path("data/sensitive_pois.geojson"),
    Path("../data/sensitive_pois.geojson"),
    Path("C:/vs/URBANPULSE/data/sensitive_pois.geojson"),
]

POI_RADII = {
    "school_access": 250.0,
    "hospital_access": 300.0,
    "transit_hub": 250.0,
    "market_arterial": 200.0,
}

POI_TYPE_ALIASES = {
    "school": "school_access",
    "school_access": "school_access",
    "hospital": "hospital_access",
    "hospital_access": "hospital_access",
    "clinic": "hospital_access",
    "transit": "transit_hub",
    "transit_hub": "transit_hub",
    "metro_station": "transit_hub",
    "market": "market_arterial",
    "market_arterial": "market_arterial",
    "fire_station": "hospital_access",
    "major_junction": "market_arterial",
}

LOCATION_SCORES = {
    "low_exposure": 20.0,
    "residential": 40.0,
    "market_arterial": 65.0,
    "transit_hub": 80.0,
    "school_access": 100.0,
    "hospital_access": 100.0,
}

_cached_pois = None


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_M * c


def load_pois() -> list[dict[str, Any]]:
    global _cached_pois
    if _cached_pois is not None:
        return _cached_pois

    for path in GEOJSON_PATHS:
        if path.exists():
            try:
                with path.open("r", encoding="utf-8") as f:
                    data = json.load(f)
                pois = []
                for feat in data.get("features", []):
                    coords = feat.get("geometry", {}).get("coordinates", [0, 0])
                    props = feat.get("properties", {})
                    pois.append({
                        "name": props.get("name", "Unknown POI"),
                        "poi_type": props.get("poi_type", "school_access"),
                        "lat": coords[1],
                        "lng": coords[0],
                    })
                _cached_pois = pois
                logger.info(f"[Location Risk] Loaded {len(pois)} POIs from {path}")
                return _cached_pois
            except Exception as e:
                logger.warning(f"[Location Risk] Could not parse POIs from {path}: {e}")

    # Fallback built-in POIs for Greater Noida / NCR demo area
    _cached_pois = [
        {"name": "ABC Public School", "poi_type": "school_access", "lat": 28.4506, "lng": 77.5842},
        {"name": "Apollo Clinic", "poi_type": "hospital_access", "lat": 28.4485, "lng": 77.5810},
        {"name": "Knowledge Park Metro Station", "poi_type": "transit_hub", "lat": 28.4590, "lng": 77.5720},
        {"name": "Jagat Farm Central Market", "poi_type": "market_arterial", "lat": 28.4680, "lng": 77.5110},
    ]
    return _cached_pois


def _infer_context_from_text(location_context: str | None) -> str | None:
    if not location_context:
        return None
    low = location_context.lower()
    if any(k in low for k in ("hospital", "clinic", "medical center", "trauma", "aiims")):
        return "hospital_access"
    if any(k in low for k in ("school", "university", "college", "academy", "vidyalaya", "campus")):
        return "school_access"
    if any(k in low for k in ("metro", "railway station", "bus stand", "transit hub", "junction")):
        return "transit_hub"
    if any(k in low for k in ("market", "mandi", "bazaar", "commercial")):
        return "market_arterial"
    return None


def compute_location_risk(
    lat: float | None = None,
    lng: float | None = None,
    location_context: str | None = None,
    extra_pois: list[dict[str, Any]] | None = None,
) -> tuple[float, str, dict[str, Any] | None]:
    """
    Computes Location Risk (L: 0-100) from unified GeoJSON + DB POIs or location context.
    Returns: (L_score, context_key, nearest_poi_dict)
    """
    if location_context and location_context in LOCATION_SCORES:
        return LOCATION_SCORES[location_context], location_context, None

    matched_contexts: list[tuple[float, str, dict[str, Any]]] = []

    if lat is not None and lng is not None:
        all_pois = list(load_pois())
        if extra_pois:
            all_pois.extend(extra_pois)

        for poi in all_pois:
            dist_m = haversine_meters(lat, lng, poi["lat"], poi["lng"])
            raw_type = str(poi.get("poi_type", "school_access")).lower()
            p_type = POI_TYPE_ALIASES.get(raw_type, raw_type)
            radius_m = float(poi.get("radius_m") or POI_RADII.get(p_type, 250.0))

            if dist_m <= radius_m:
                score = LOCATION_SCORES.get(p_type, 100.0)
                matched_contexts.append((score, p_type, {**poi, "poi_type": p_type, "distance_m": round(dist_m, 1)}))

    if not matched_contexts:
        inferred = _infer_context_from_text(location_context)
        if inferred:
            return LOCATION_SCORES[inferred], inferred, {"name": "Context Landmark", "poi_type": inferred}
        return LOCATION_SCORES["low_exposure"], "low_exposure", None

    # Pick the highest-priority matching sensitive context
    matched_contexts.sort(key=lambda x: x[0], reverse=True)
    best_score, best_ctx, best_poi = matched_contexts[0]
    return best_score, best_ctx, best_poi
