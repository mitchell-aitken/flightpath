"""Build the standalone Cavvy 2027 route study.

Reads facilities.csv, checks coordinates against the KMZ, solves a
south-to-north annual driving order plus the extra frequency-3 trips,
prices them with Mapbox Directions, and writes route_data.js plus a
gitignored token.js. Does not touch the Flask app.
"""

import base64
import csv
import json
import math
import ssl
import time
import zipfile
import xml.etree.ElementTree as ET
from itertools import permutations
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # flight-path/
CSV_PATH = HERE / "facilities.csv"
KMZ_PATH = Path.home() / "Downloads" / (
    "2027 Fugitive Emissions Surveys Cavvy - Facilities Only.csv_3387.kmz"
)
CACHE_PATH = HERE / "cache.json"
DATA_PATH = HERE / "route_data.js"
TOKEN_PATH = HERE / "token.js"
CA_BUNDLE_PATH = HERE / "windows-ca.pem"

START_SITE = "12-09-003-30W4"
END_SITE = "14-36-061-13W6"
EAST_SPUR = "06-15-004-29W4"
WATERTON_GP = "02-20-004-30W4"
FOOTHILLS_SITES = ["16-09-022-06W5", "12-18-030-07W5", "03-16-034-03W5"]
NORTH_SITES = ["08-24-057-06W6", "10-11-060-11W6", "14-36-061-13W6"]
OVERNIGHT_KM = 80.0

GROUPS = [
    ("waterton", "Waterton / Pincher Creek / Crowsnest", "#c2410c"),
    ("jumping_pound", "Jumping Pound / Kananaskis / Cochrane West", "#0369a1"),
    ("foothills", "Burnt Timber / Benjamin", "#7c3aed"),
    ("caroline", "Caroline / Clearwater / Ram Falls", "#15803d"),
    ("central", "Nordegg / Brazeau / Hinton", "#b45309"),
    ("north", "Grande Cache / Kakwa", "#0f766e"),
]
GROUP_LABEL = {gid: label for gid, label, _ in GROUPS}
GROUP_COLOR = {gid: color for gid, _, color in GROUPS}

DRAFT_LEGS = [
    ("Pincher Creek & Crowsnest Pass", [
        (49.19805213, -113.9903525),
        (49.23058432, -114.0262711),
        (49.25608921, -114.0485999),
        (49.27075373, -114.0317849),
        (49.29659661, -113.8276513),
        (49.30728723, -113.9997686),
        (49.30729361, -114.0039408),
        (49.29625565, -114.0596118),
        (49.30707994, -114.0765173),
        (49.30706262, -114.0876265),
    ]),
    ("Lundbreck to Kananaskis / Bragg Creek", [
        (49.30706262, -114.0876265),
        (49.32168348, -114.1435487),
        (49.35874011, -114.1604394),
        (49.35094081, -114.1828804),
        (49.3659069, -114.1995206),
        (49.38775017, -114.2332869),
        (49.45687451, -114.2836094),
        (49.43862224, -114.0876079),
        (50.82116189, -114.5987775),
        (50.8610958, -114.7660346),
    ]),
    ("Elbow Valley to Ghost / Cochrane West", [
        (50.8610958, -114.7660346),
        (50.89021402, -114.7600394),
        (50.93412927, -114.8185129),
        (51.0796781, -114.7080529),
        (51.11965531, -114.7370265),
        (51.12705518, -114.713779),
        (51.14145254, -114.7602641),
        (51.15973436, -114.7719404),
        (51.18146683, -114.8066237),
        (51.13771672, -114.5800818),
    ]),
    ("Cochrane West to Sundre / Ya Ha Tinda", [
        (51.13771672, -114.5800818),
        (51.13410735, -114.5918481),
        (51.1159982, -114.5568509),
        (51.42938791, -115.0591539),
        (51.57098308, -114.9827599),
        (51.78223192, -115.2975255),
        (51.81494774, -115.2975296),
        (51.82960507, -115.3510306),
        (51.96408638, -114.7545279),
        (51.9678502, -114.6424164),
    ]),
    ("Caroline / Sundre to Clearwater / Ram Falls", [
        (51.9678502, -114.6424164),
        (51.94246509, -114.5595343),
        (51.92056145, -114.5653711),
        (51.91340547, -114.3707151),
        (51.84408488, -114.5360197),
        (52.0115729, -115.528026),
        (52.0443229, -115.6825645),
        (52.14624302, -115.3969661),
        (52.15348807, -115.3255625),
        (52.18620394, -115.9443329),
    ]),
    ("Nordegg / Brazeau to Robb / Hinton South", [
        (52.18620394, -115.9443329),
        (52.49587943, -115.935155),
        (52.65577697, -116.1750277),
        (52.7325103, -116.5127196),
        (52.73974003, -116.5068238),
        (52.88162904, -116.5734068),
        (52.86701336, -116.2531229),
        (52.8670138, -116.2467802),
        (53.44468945, -117.6832866),
    ]),
    ("Grande Cache area", [
        (53.44468945, -117.6832866),
        (53.93942863, -118.746635),
        (53.94304252, -118.7466351),
        (54.17574273, -119.53437),
        (54.32477838, -119.8154895),
    ]),
]


def haversine_km(lon1, lat1, lon2, lat2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def ca_bundle():
    """Certifi plus the Windows trust store, so a corporate proxy cert verifies."""
    if CA_BUNDLE_PATH.exists() and CA_BUNDLE_PATH.stat().st_size > 0:
        return str(CA_BUNDLE_PATH)
    parts = []
    try:
        import certifi
        parts.append(Path(certifi.where()).read_text(encoding="utf-8"))
    except ImportError:
        pass
    for store in ("ROOT", "CA"):
        for cert_bytes, encoding, trust in ssl.enum_certificates(store):
            if encoding != "x509_asn" or trust is False:
                continue
            body = base64.encodebytes(cert_bytes).decode("ascii")
            parts.append("-----BEGIN CERTIFICATE-----\n" + body + "-----END CERTIFICATE-----\n")
    CA_BUNDLE_PATH.write_text("".join(parts), encoding="utf-8")
    return str(CA_BUNDLE_PATH)


def load_token():
    candidates = [ROOT / ".env", ROOT / "flightpath" / ".env"]
    for path in candidates:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == "MAPBOX_ACCESS_TOKEN":
                token = value.strip().strip('"').strip("'")
                if token:
                    print(f"Using Mapbox token from {path.name} at {path.parent.name or path.parent}")
                    return token
    raise SystemExit("MAPBOX_ACCESS_TOKEN was not found in .env")


def read_facilities():
    with CSV_PATH.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    cleaned = []
    for row in rows:
        item = {key: (value or "").strip() for key, value in row.items()}
        item["Latitude"] = float(item["Latitude"])
        item["Longitude"] = float(item["Longitude"])
        item["Site Frequency"] = int(item["Site Frequency"])
        item["Controlled Tank"] = item["Controlled Tank"].lower() == "true"
        cleaned.append(item)
    if len(cleaned) != 60:
        raise SystemExit(f"Expected 60 facilities, found {len(cleaned)}")
    return cleaned


def kmz_coordinates():
    if not KMZ_PATH.exists():
        raise SystemExit(f"KMZ not found: {KMZ_PATH}")
    with zipfile.ZipFile(KMZ_PATH) as archive:
        kml_name = next(name for name in archive.namelist() if name.lower().endswith(".kml"))
        text = archive.read(kml_name)
    root = ET.fromstring(text)
    ns = {"kml": "http://www.opengis.net/kml/2.2"}
    coords = []
    for node in root.findall(".//kml:Point/kml:coordinates", ns):
        parts = (node.text or "").strip().split(",")
        if len(parts) < 2:
            continue
        lon, lat = float(parts[0]), float(parts[1])
        coords.append((lon, lat))
    return coords


def check_kmz(rows):
    kmz_pts = kmz_coordinates()
    if len(kmz_pts) != len(rows):
        raise SystemExit(f"KMZ has {len(kmz_pts)} points, CSV has {len(rows)}")
    unused = set(range(len(kmz_pts)))
    worst = 0.0
    for row in rows:
        best_i = None
        best_d = 1e9
        for i in unused:
            lon, lat = kmz_pts[i]
            dist = haversine_km(row["Longitude"], row["Latitude"], lon, lat)
            if dist < best_d:
                best_d = dist
                best_i = i
        if best_i is None or best_d > 0.05:
            raise SystemExit(f"No KMZ match for {row['Site Location']} ({best_d:.3f} km)")
        unused.remove(best_i)
        worst = max(worst, best_d)
    print(f"KMZ check: {len(rows)} facilities matched, worst offset {worst * 1000:.1f} m")


def assign_group(row):
    site = row["Site Location"]
    area = row["Area"]
    if site in ("12-18-030-07W5", "16-28-028-08W5"):
        return "foothills"
    if site == "11-02-037-10W5":
        return "caroline"
    if area == "Waterton":
        return "waterton"
    if area == "Jumping Pound":
        return "jumping_pound"
    if area == "Caroline":
        return "caroline"
    if area == "Northern Alberta":
        return "north"
    if area == "Central Alberta":
        return "central"
    raise SystemExit(f"No group for {site} ({area})")


def collapse_stops(rows):
    grouped = {}
    for row in rows:
        grouped.setdefault(row["Site Location"], []).append(row)
    stops = []
    for site, facilities in grouped.items():
        lats = {round(item["Latitude"], 5) for item in facilities}
        lons = {round(item["Longitude"], 5) for item in facilities}
        if len(lats) != 1 or len(lons) != 1:
            raise SystemExit(f"{site} has facilities at different coordinates")
        group = assign_group(facilities[0])
        if any(assign_group(item) != group for item in facilities):
            raise SystemExit(f"{site} facilities fall in different groups")
        stops.append({
            "id": site,
            "lon": facilities[0]["Longitude"],
            "lat": facilities[0]["Latitude"],
            "group": group,
            "groupLabel": GROUP_LABEL[group],
            "color": GROUP_COLOR[group],
            "frequency": max(item["Site Frequency"] for item in facilities),
            "controlledTank": any(item["Controlled Tank"] for item in facilities),
            "largeGasPlant": any(item["Comments"] == "Large gas plant" for item in facilities),
            "facilities": [
                {
                    "siteLocation": item["Site Location"],
                    "area": item["Area"],
                    "field": item["Field"],
                    "facilityType": item["Facility Type"],
                    "facilityId": item["Facility ID/UWI"],
                    "frequency": item["Site Frequency"],
                    "ec": item["EC"],
                    "foreman": item["Foreman"],
                    "controlledTank": item["Controlled Tank"],
                    "cc": item["CC"],
                    "account": item["Account"],
                    "comments": item["Comments"],
                }
                for item in facilities
            ],
        })
    if len(stops) != 58:
        raise SystemExit(f"Expected 58 driving stops, found {len(stops)}")
    freq3 = [stop for stop in stops if stop["frequency"] == 3]
    if len(freq3) != 7:
        raise SystemExit(f"Expected 7 frequency-3 stops, found {len(freq3)}")
    if any(stop["frequency"] == 3 and not stop["controlledTank"] for stop in stops):
        raise SystemExit("A frequency-3 stop is missing Controlled Tank")
    if any(stop["frequency"] != 3 and stop["controlledTank"] for stop in stops):
        raise SystemExit("Controlled Tank is set on a stop that is not frequency 3")
    print(f"Collapsed to {len(stops)} stops, {len(freq3)} frequency-3")
    return stops


def by_id(stops):
    return {stop["id"]: stop for stop in stops}


def hav_stops(a, b):
    return haversine_km(a["lon"], a["lat"], b["lon"], b["lat"])


def distance_matrix(stops):
    n = len(stops)
    dist = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i != j:
                dist[i][j] = hav_stops(stops[i], stops[j])
    return dist


def _unset_bits(mask, n):
    remaining = ((1 << n) - 1) ^ mask
    while remaining:
        bit = remaining & -remaining
        yield bit.bit_length() - 1
        remaining ^= bit


def held_karp(dist, start, end):
    """Open path visiting every index once, from start to end. Exact."""
    n = len(dist)
    if n == 1:
        if start != 0 or end != 0:
            raise ValueError("single-point path index")
        return [0], 0.0
    if start == end:
        raise ValueError("start and end are the same")
    size = 1 << n
    inf = 1e18
    dp = [inf] * (size * n)
    parent = [-1] * (size * n)
    dp[(1 << start) * n + start] = 0.0
    start_bit = 1 << start
    for mask in range(size):
        if (mask & start_bit) == 0:
            continue
        base = mask * n
        for v in range(n):
            cost = dp[base + v]
            if cost >= inf or (mask & (1 << v)) == 0:
                continue
            for u in _unset_bits(mask, n):
                nmask = mask | (1 << u)
                cand = cost + dist[v][u]
                slot = nmask * n + u
                if cand < dp[slot]:
                    dp[slot] = cand
                    parent[slot] = v
    full = size - 1
    if dp[full * n + end] >= inf:
        raise RuntimeError("no open path")
    path = []
    mask = full
    node = end
    while True:
        path.append(node)
        if node == start and mask == start_bit:
            break
        prev = parent[mask * n + node]
        mask ^= 1 << node
        node = prev
        if node < 0:
            raise RuntimeError("broken held-karp reconstruction")
    path.reverse()
    if len(path) != n or len(set(path)) != n:
        raise RuntimeError("held-karp path missed a stop")
    return path, dp[full * n + end]


def best_open_order(stops):
    """Shortest open haversine tour. Direction is chosen later by driving km."""
    n = len(stops)
    if n <= 1:
        return list(stops)
    dist = distance_matrix(stops)
    best = None
    for start in range(n):
        for end in range(n):
            if start == end:
                continue
            order, cost = held_karp(dist, start, end)
            if best is None or cost < best[0]:
                best = (cost, order)
    return [stops[i] for i in best[1]]


def closest_toward(origin, target, exclude):
    best = None
    best_d = 1e18
    for stop in origin:
        if stop["id"] in exclude:
            continue
        dist = min(hav_stops(stop, other) for other in target)
        if dist < best_d:
            best_d = dist
            best = stop
    if best is None:
        raise RuntimeError("no gate candidate")
    return best


def driving_matrix(stops, token, cache):
    """Metre matrix from Mapbox. None if the Matrix API is unavailable."""
    cache.data.setdefault("matrices", {})
    key = _coord_key(stops)
    if key in cache.data["matrices"]:
        return cache.data["matrices"][key]
    coords = ";".join(f"{stop['lon']},{stop['lat']}" for stop in stops)
    url = f"https://api.mapbox.com/directions-matrix/v1/mapbox/driving/{coords}"
    params = {"access_token": token, "annotations": "distance"}
    try:
        response = requests.get(url, params=params, timeout=60, verify=ca_bundle())
    except requests.RequestException as exc:
        print(f"  Matrix request failed ({exc.__class__.__name__}); ordering this group in a straight line")
        return None
    if response.status_code != 200:
        print(f"  Matrix HTTP {response.status_code}; ordering this group in a straight line")
        return None
    payload = response.json()
    distances = payload.get("distances")
    if not distances:
        print(f"  Matrix returned no distances ({payload.get('code')}); ordering this group in a straight line")
        return None
    cache.data["matrices"][key] = distances
    cache.save()
    return distances


def solve_group(stops, start, end, token=None, cache=None):
    index = {stop["id"]: i for i, stop in enumerate(stops)}
    if start["id"] not in index or end["id"] not in index:
        raise RuntimeError("gate is outside the group")
    if len(stops) == 1:
        return list(stops)
    if start["id"] == end["id"]:
        raise RuntimeError(f"start and end collapsed in {start['group']}")
    dist = distance_matrix(stops)
    if token and cache and len(stops) > 2:
        meters = driving_matrix(stops, token, cache)
        if meters:
            dist = []
            for i, row in enumerate(meters):
                dist.append([
                    (row[j] / 1000.0) if isinstance(row[j], (int, float)) else hav_stops(stops[i], stops[j]) * 1.3
                    for j in range(len(stops))
                ])
                dist[i][i] = 0.0
            print(f"    ordered on driving distances")
    order, _ = held_karp(dist, index[start["id"]], index[end["id"]])
    return [stops[i] for i in order]


def solve_annual(stops, token, cache):
    lookup = by_id(stops)
    buckets = {gid: [] for gid, _, _ in GROUPS}
    for stop in stops:
        buckets[stop["group"]].append(stop)
    ordered_groups = [(gid, buckets[gid]) for gid, _, _ in GROUPS]
    expected = {"waterton": 17, "jumping_pound": 13, "foothills": 2, "caroline": 14, "central": 8, "north": 4}
    for gid, group in ordered_groups:
        if len(group) != expected[gid]:
            raise SystemExit(f"{gid} has {len(group)} stops, expected {expected[gid]}")

    starts = {gid: None for gid, _ in ordered_groups}
    ends = {gid: None for gid, _ in ordered_groups}
    starts["waterton"] = lookup[START_SITE]
    ends["north"] = lookup[END_SITE]
    for (gid, group), (next_id, nxt) in zip(ordered_groups, ordered_groups[1:]):
        ends[gid] = closest_toward(group, nxt, exclude=set())
        starts[next_id] = closest_toward(nxt, group, exclude=set())
    starts["waterton"] = lookup[START_SITE]
    ends["north"] = lookup[END_SITE]

    ids = [gid for gid, _ in ordered_groups]
    for gid, group in ordered_groups:
        if starts[gid]["id"] != ends[gid]["id"] or len(group) == 1:
            continue
        if gid == "north":
            starts[gid] = closest_toward(group, buckets["central"], exclude={ends[gid]["id"]})
        else:
            nxt = buckets[ids[ids.index(gid) + 1]]
            ends[gid] = closest_toward(group, nxt, exclude={starts[gid]["id"]})

    annual = []
    for gid, group in ordered_groups:
        print(f"  {gid}: {starts[gid]['id']} -> {ends[gid]['id']} ({len(group)} stops)")
        t0 = time.time()
        path = solve_group(group, starts[gid], ends[gid], token, cache)
        print(f"    path in {time.time() - t0:.1f}s")
        annual.extend(path)

    if [stop["id"] for stop in annual].count(EAST_SPUR) != 1:
        raise SystemExit("east spur missing from annual path")
    spur_at = next(i for i, stop in enumerate(annual) if stop["id"] == EAST_SPUR)
    neighbors = [annual[i] for i in (spur_at - 1, spur_at + 1) if 0 <= i < len(annual)]
    nearest = min(
        (stop for stop in annual if stop["id"] != EAST_SPUR and stop["group"] == "waterton"),
        key=lambda stop: hav_stops(stop, annual[spur_at]),
    )
    neighbor_gap = min(hav_stops(stop, annual[spur_at]) for stop in neighbors)
    if neighbor_gap > hav_stops(nearest, annual[spur_at]) * 1.25 + 1:
        print("  repairing east spur so it stays an out-and-back off the Pincher cluster")
        reduced = [stop for stop in annual if stop["id"] != EAST_SPUR]
        # Only reorder inside Waterton; keep other groups intact.
        waterton = [stop for stop in reduced if stop["group"] == "waterton"]
        spur = annual[spur_at]
        best_at = None
        best_add = 1e18
        for i in range(len(waterton) - 1):
            added = hav_stops(waterton[i], spur) + hav_stops(spur, waterton[i + 1]) - hav_stops(waterton[i], waterton[i + 1])
            if added < best_add:
                best_add = added
                best_at = i + 1
        waterton.insert(best_at, spur)
        rebuilt = []
        replaced = False
        for stop in annual:
            if stop["group"] == "waterton":
                if not replaced:
                    rebuilt.extend(waterton)
                    replaced = True
                continue
            rebuilt.append(stop)
        annual = rebuilt

    if len(annual) != 58 or len({stop["id"] for stop in annual}) != 58:
        raise SystemExit("annual path does not visit each stop once")
    if annual[0]["id"] != START_SITE or annual[-1]["id"] != END_SITE:
        raise SystemExit("annual path does not keep the fixed start and end")
    # Groups stay contiguous and in corridor order.
    seen = []
    for stop in annual:
        if not seen or seen[-1] != stop["group"]:
            seen.append(stop["group"])
    if seen != [gid for gid, _, _ in GROUPS]:
        raise SystemExit(f"groups are not a single south-to-north pass: {seen}")
    return annual


def match_coord(stops, lat, lon):
    best = None
    best_d = 1e9
    for stop in stops:
        dist = haversine_km(lon, lat, stop["lon"], stop["lat"])
        if dist < best_d:
            best_d = dist
            best = stop
    if best is None or best_d > 0.05:
        raise SystemExit(f"Draft coordinate {lat}, {lon} matched nothing ({best_d:.3f} km)")
    return best


def build_draft(stops):
    path = []
    legs = []
    for name, coords in DRAFT_LEGS:
        indexes = []
        for lat, lon in coords:
            stop = match_coord(stops, lat, lon)
            if path and path[-1]["id"] == stop["id"]:
                indexes.append(len(path) - 1)
                continue
            path.append(stop)
            indexes.append(len(path) - 1)
        legs.append({"name": name, "start": indexes[0], "end": indexes[-1]})
    if len(path) != 58 or {stop["id"] for stop in path} != {stop["id"] for stop in stops}:
        raise SystemExit(f"Draft path has {len(path)} stops and does not cover the CSV")
    return path, legs


class Cache:
    def __init__(self, path):
        self.path = path
        self.data = {"directions": {}}
        if path.exists():
            self.data = json.loads(path.read_text(encoding="utf-8"))
            self.data.setdefault("directions", {})

    def save(self):
        self.path.write_text(json.dumps(self.data), encoding="utf-8")


def _coord_key(stops):
    return ";".join(f"{stop['lon']:.6f},{stop['lat']:.6f}" for stop in stops)


def price_path(stops, token, cache):
    """Mapbox driving kilometres and road geometry for an ordered stop list."""
    if len(stops) <= 1:
        return {
            "stopIds": [stop["id"] for stop in stops],
            "legsKm": [],
            "km": 0.0,
            "coordinates": [[stops[0]["lon"], stops[0]["lat"]]] if stops else [],
        }
    key = _coord_key(stops)
    cached = cache.data["directions"].get(key)
    if cached is None:
        cached = fetch_directions(stops, token)
        cache.data["directions"][key] = cached
        cache.save()
    return {
        "stopIds": [stop["id"] for stop in stops],
        "legsKm": cached["legsKm"],
        "km": cached["km"],
        "coordinates": cached["coordinates"],
    }


def fetch_directions(stops, token):
    max_waypoints = 25
    max_legs = max_waypoints - 1
    num_legs = len(stops) - 1
    legs_km = [None] * num_legs
    geometry = []
    for start_leg in range(0, num_legs, max_legs):
        end_leg = min(start_leg + max_legs, num_legs)
        chunk = stops[start_leg:end_leg + 1]
        coords = ";".join(f"{stop['lon']},{stop['lat']}" for stop in chunk)
        url = f"https://api.mapbox.com/directions/v5/mapbox/driving/{coords}"
        params = {
            "access_token": token,
            "geometries": "geojson",
            "overview": "full",
        }
        payload = None
        for attempt in range(3):
            if start_leg or attempt:
                time.sleep(0.35)
            try:
                response = requests.get(url, params=params, timeout=60, verify=ca_bundle())
            except requests.RequestException as exc:
                print(f"  Directions request failed ({exc.__class__.__name__}), attempt {attempt + 1}/3")
                continue
            if response.status_code == 429:
                time.sleep(min(int(response.headers.get("Retry-After", "2")), 10))
                continue
            if response.status_code != 200:
                print(f"  Directions HTTP {response.status_code} for legs {start_leg + 1}-{end_leg}")
                continue
            payload = response.json()
            if payload.get("routes"):
                break
            print(f"  Directions returned no route ({payload.get('code')} {payload.get('message')})")
            payload = None
        if not payload or not payload.get("routes"):
            raise SystemExit(f"Mapbox Directions failed for stops {start_leg + 1}-{end_leg + 1}")
        route = payload["routes"][0]
        route_legs = route.get("legs") or []
        for offset, leg in enumerate(route_legs):
            meters = leg.get("distance")
            if meters is None or start_leg + offset >= num_legs:
                continue
            legs_km[start_leg + offset] = meters / 1000.0
        line = route.get("geometry", {}).get("coordinates") or []
        if geometry and line:
            line = line[1:]
        geometry.extend(line)
    if any(km is None for km in legs_km):
        raise SystemExit("Mapbox did not return every driving leg")
    total = float(sum(legs_km))
    print(f"  priced {len(stops)} stops, {total:.1f} km")
    return {"legsKm": legs_km, "km": total, "coordinates": geometry}


def best_driving_trip(stops, token, cache):
    """Every visit order of a 3-stop trip, priced on the road network."""
    if len(stops) != 3:
        raise ValueError("extra trips are 3 stops")
    best = None
    for perm in permutations(stops):
        routed = price_path(list(perm), token, cache)
        if best is None or routed["km"] < best["km"]:
            best = routed
    return best


def chain_trip(stops, token, cache):
    forward = best_open_order(stops)
    reverse = list(reversed(forward))
    priced_forward = price_path(forward, token, cache)
    priced_reverse = price_path(reverse, token, cache)
    if priced_reverse["km"] < priced_forward["km"]:
        return priced_reverse
    return priced_forward


def slice_km(legs_km, start, end):
    return float(sum(legs_km[start:end]))


def group_breakdown(path, legs_km):
    groups = []
    connectors = []
    current = None
    for index, km in enumerate(legs_km):
        a, b = path[index], path[index + 1]
        if a["group"] == b["group"]:
            if current is None or current["id"] != a["group"]:
                current = {"id": a["group"], "label": a["groupLabel"], "km": 0.0, "color": a["color"]}
                groups.append(current)
            current["km"] += km
        else:
            current = None
            connectors.append({
                "from": a["groupLabel"],
                "to": b["groupLabel"],
                "fromId": a["id"],
                "toId": b["id"],
                "km": km,
                "overnight": km >= OVERNIGHT_KM,
            })
    for item in groups:
        item["km"] = round(item["km"], 1)
    for item in connectors:
        item["km"] = round(item["km"], 1)
    return groups, connectors


def order_names(route, lookup):
    names = []
    for site_id in route["stopIds"]:
        stop = lookup[site_id]
        ids = ", ".join(facility["facilityId"] for facility in stop["facilities"])
        names.append(f"{stop['id']} ({ids})")
    return names


def build_payload(stops, annual, draft, draft_legs, annual_route, draft_route, foothills_route, north_route, chain_route):
    lookup = by_id(stops)
    annual_index = {site_id: i + 1 for i, site_id in enumerate(annual_route["stopIds"])}
    draft_index = {site_id: i + 1 for i, site_id in enumerate(draft_route["stopIds"])}
    draft_leg_for = {}
    for leg_number, leg in enumerate(draft_legs, start=1):
        for index in range(leg["start"], leg["end"] + 1):
            draft_leg_for[draft[index]["id"]] = {"number": leg_number, "name": leg["name"]}
    foothills_ids = set(foothills_route["stopIds"])
    north_ids = set(north_route["stopIds"])
    chain_ids = set(chain_route["stopIds"])
    _, connectors = group_breakdown(annual, annual_route["legsKm"])
    overnight_from = {item["fromId"] for item in connectors if item["overnight"]}

    public_stops = []
    for stop in stops:
        roles = []
        if stop["id"] == WATERTON_GP:
            roles.append("watertonGp")
        if stop["id"] in foothills_ids:
            roles.append("foothills")
        if stop["id"] in north_ids:
            roles.append("north")
        if stop["id"] in chain_ids:
            roles.append("chain")
        public_stops.append({
            **stop,
            "annualOrder": annual_index[stop["id"]],
            "draftOrder": draft_index[stop["id"]],
            "draftLeg": draft_leg_for[stop["id"]]["number"],
            "draftLegName": draft_leg_for[stop["id"]]["name"],
            "roles": roles,
            "overnightAfter": stop["id"] in overnight_from,
        })

    groups, connectors = group_breakdown(annual, annual_route["legsKm"])
    draft_leg_rows = []
    for leg in draft_legs:
        draft_leg_rows.append({
            "name": leg["name"],
            "km": round(slice_km(draft_route["legsKm"], leg["start"], leg["end"]), 1),
            "stops": leg["end"] - leg["start"] + 1,
        })

    spur_at = annual_route["stopIds"].index(EAST_SPUR)
    spur_neighbors = []
    for index in (spur_at - 1, spur_at + 1):
        if 0 <= index < len(annual_route["stopIds"]):
            neighbor = lookup[annual_route["stopIds"][index]]
            spur_neighbors.append(neighbor["id"])

    notes = [
        "Waterton GP (ABGP0001056) is frequency 3. The Waterton compressor at 01-03-005-02W5 is frequency 1 and stays on the annual tour only.",
        "Two colocated pairs are one driving stop each: Jumping Pound 04-35-021-05W5 and Caroline 05-12-033-10W5.",
        f"East spur {EAST_SPUR} is visited between {' and '.join(spur_neighbors)}.",
        "Kilometres are Mapbox driving distances between stops. Deadhead from a hotel or town is not included.",
        "Josh Storle covers Hinton and the northern frequency-3 sites. The Hinton connector is the practical overnight before Grande Cache.",
    ]

    return {
        "stops": public_stops,
        "routes": {
            "annual": annual_route,
            "draft": draft_route,
            "foothills": foothills_route,
            "north": north_route,
            "chain": chain_route,
        },
        "summary": {
            "annualKm": round(annual_route["km"], 1),
            "draftKm": round(draft_route["km"], 1),
            "draftLegs": draft_leg_rows,
            "groups": groups,
            "connectors": connectors,
            "extras": {
                "watertonGp": {
                    "km": 0.0,
                    "label": "Waterton GP only",
                    "order": order_names({"stopIds": [WATERTON_GP]}, lookup),
                    "note": "Two extra visits are a local plant visit. No multi-site loop.",
                },
                "foothills": {
                    "km": round(foothills_route["km"], 1),
                    "label": "McLean South, Burnt Timber, Caroline battery",
                    "order": order_names(foothills_route, lookup),
                },
                "north": {
                    "km": round(north_route["km"], 1),
                    "label": "Findley gas gathering, Lynx, Palliser",
                    "order": order_names(north_route, lookup),
                    "note": "The Findley battery next to the gathering system is frequency 1 and is not on this trip.",
                },
                "chain": {
                    "km": round(chain_route["km"], 1),
                    "label": "All seven frequency-3 sites in one trip",
                    "order": order_names(chain_route, lookup),
                    "note": "One-way through the seven sites, with no drive back to the start. The 3,299 km / 37 hour figure is the longer there-and-back estimate.",
                },
            },
            "notes": notes,
            "annualIds": annual_route["stopIds"],
        },
    }


def main():
    token = load_token()
    rows = read_facilities()
    check_kmz(rows)
    stops = collapse_stops(rows)
    cache = Cache(CACHE_PATH)
    print("Solving annual corridor...")
    annual = solve_annual(stops, token, cache)
    draft, draft_legs = build_draft(stops)
    print(f"Draft order covers {len(draft)} stops in {len(draft_legs)} legs")

    print("Pricing annual route...")
    annual_route = price_path(annual, token, cache)
    print("Pricing draft route...")
    draft_route = price_path(draft, token, cache)

    lookup = by_id(stops)
    print("Pricing foothills extra trip...")
    foothills_route = best_driving_trip([lookup[site] for site in FOOTHILLS_SITES], token, cache)
    print("Pricing northern extra trip...")
    north_route = best_driving_trip([lookup[site] for site in NORTH_SITES], token, cache)
    freq3 = [stop for stop in stops if stop["frequency"] == 3]
    print("Pricing seven-site chain...")
    chain_route = chain_trip(freq3, token, cache)

    payload = build_payload(
        stops, annual, draft, draft_legs,
        annual_route, draft_route, foothills_route, north_route, chain_route,
    )
    DATA_PATH.write_text(
        "window.ROUTE_DATA = " + json.dumps(payload, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    TOKEN_PATH.write_text(
        "window.MAPBOX_TOKEN = " + json.dumps(token) + ";\n",
        encoding="utf-8",
    )
    summary = payload["summary"]
    print(f"Annual {summary['annualKm']} km | Draft {summary['draftKm']} km")
    print(f"Foothills extra {summary['extras']['foothills']['km']} km | "
          f"North extra {summary['extras']['north']['km']} km | "
          f"Seven-site chain {summary['extras']['chain']['km']} km")
    print(f"Wrote {DATA_PATH.name} and local token.js")


if __name__ == "__main__":
    main()
