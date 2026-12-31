# Disaster Preparedness For Schools — Detailed Technical Documentation

> **Scope & Disclaimer:** This prototype is designed for **demonstration, preparedness research, and software evaluation**. Modeled campus features and demo flood scenarios illustrate software behavior and do not establish real-world coordinate accuracy, flood-detection accuracy, or route safety without independent field surveys, authoritative hazard feeds, school approval, and supervised drills.

---

## 1. Objectives
1. Create a **web dashboard (3D Command Center)** and **Flutter Android mobile prototype (`SchoolEvac.apk`)** for organizing school evacuation information.
2. Demonstrate how **Survey of India (SoI) CORS-supported GNSS surveys** can map fixed campus features (perimeter, buildings, exit gates, walkways, and assembly points).
3. Display **candidate evacuation routes** from selected school origins (e.g., 2nd Floor, Ground Lobby, Main Gate) to modeled assembly points using **3D A\* pathfinding**.
4. Show how **modeled hazard scenarios** (rising water surface elevation) and **blocked exits** dynamically affect route availability, trigger alerts, or display a no-passable-route state.
5. Clearly identify what **verified data, authoritative feeds, and supervised field testing** are required before the system can support real evacuation planning.

---

## 2. Methodology
The prototype uses a **Python FastAPI** backend to inspect SoI CORS RINEX data (`Order_7.zip`), parse and convert Android GNSS Logger files into **RINEX 3.04**, apply differential corrections (`RTKLIB rnx2rtkp` or built-in `PYTHON_DGNSS` fallback), model campus features and candidate routes on a 3D graph, and stream scenario updates over **WebSockets (`/ws/alerts`)** to both the web dashboard and the Flutter Android application.

- **Campus Graph Modeling:** Connects modeled school origins, interior/exterior walkways, exit gates, and assembly areas in metric UTM (`EPSG:32644`) and Mean Sea Level (MSL) orthometric coordinates.
- **Simulated Inputs (Clearly Labeled):** Because school-verified campus surveys, approved evacuation plans, and a live CWC/NRSC flood feed are not connected in this prototype, modeled campus layouts and demo flood scenarios are used to demonstrate route recomputation and blocked-exit handling.
- **Planned Next Step:** Replace modeled inputs with school-approved campus geometry, CORS-supported GNSS field surveys, and dated official flood/water-level data validated through supervised school drills.

---

## 3. System Workflow & Flowchart

```text
SoI CORS Reference Data (LAKH RINEX 2.11) + Compatible GNSS Rover Log (.txt / .obs)
        │
        ▼
Survey & Map Fixed Campus Features (Perimeter, Buildings, Exits, Assembly Points)
        │
        ▼
Load School-Approved Buildings, Exits, Paths & Assembly Zones
        │
        ▼
Apply Modeled / Dated Flood Hazard Information (Water Surface Elevation m MSL)
        │
        ▼
Assess Candidate Paths, Gate Clearances (< 0.30 m) & Assembly Capacities
        │
        ▼
Display Candidate 3D A* Routes (or No-Passable-Route State) in Web & Flutter App
        │
        ▼
Verify Coordinates & Test Evacuation Plans with School Staff via Supervised Drills
```

---

## 4. Dataset Used

### 4.1 Real Survey of India CORS Data (`data/cors/Order_7.zip`)
| Parameter | Observed Value |
| :--- | :--- |
| **Order & Station** | Order ID `225920` (Order `#7`), Station **`LAKHIMPUR` (`LAKH`)** |
| **Files** | `LAKH191I.26o` (Obs), `LAKH191I.26n` (GPS Nav), `LAKH191I.26g` (GLONASS Nav), `LAKH191I.txt` |
| **Format & Window** | RINEX 2.11 Mixed (GPS + GLONASS), `10-07-2026 08:00:00` – `10:00:00` GPS |
| **Epochs & Interval** | `120` available epochs at `60 s` interval (`0` missing epochs) |
| **Receiver / Antenna** | `TRIMBLE ALLOY` / `TRM159900.00 SCIS` |
| **Fixed ECEF XYZ** | `(900439.8830, 5564992.7065, 2973560.8762)` m |
| **WGS84 & Geoid** | `27.969552° N, 80.808952° E`, Ellipsoidal `75.167 m`, Geoid $N \approx -63.2\text{ m}$ (`~138.4 m MSL`) |

### 4.2 Generated Rover Logs & Modeled School Catalogue
- **Generated Rover Logs (`data/rover/`):** `gnss_log_lakh_lps_gola_walk.txt` and `gnss_log_upload_test.txt` in Android `GnssMeasurement` (`Raw` + `Fix`) format, converted to RINEX 3.04 (`data/outputs/*_rover.obs`).
- **Approximate Local School Catalogue (`data/reference/lakhimpur_schools.json`):**
  1. `lakh_greenfield` — Green Field Academy (`1.952 km` from `LAKH`, `78m × 105m`, `720` est. occupancy)
  2. `lakh_lps_gola` — Lucknow Public School (`2.019 km` from `LAKH`, `85m × 120m`, `950` est. occupancy)
  3. `lakh_kv_ssb` — Kendriya Vidyalaya (`3.846 km` from `LAKH`, `95m × 135m`, `1100` est. occupancy)
  4. `lakh_childrens_academy` — Children's Academy (`4.436 km` from `LAKH`, `72m × 96m`, `680` est. occupancy)
  5. `lakh_ajmani_intl` — Ajmani International School (`5.194 km` from `LAKH`, `90m × 128m`, `880` est. occupancy)
- **Regional Water Bodies (Demo Datums):** Ul River (`138.4 m` normal, `140.2 m` warning, `141.5 m` danger) and Sharda Sahayak Feeder Canal (`139.1 m` normal).

> **Note:** Campus features—including building and gate locations, elevations, capacities, assembly areas, water levels, and routes—are modeled/demo inputs and have not been verified through school visits or independent surveys. No live CWC or NRSC flood feed is connected.

---

## 5. Software Modules & Technical Implementation

### 5.1 Backend Services (`app/services/`)
| Module | Responsibility & Key Methods | Libraries Used |
| :--- | :--- | :--- |
| `cors_ingestor.py` | Extracts `.zip` SoI CORS archives; parses RINEX 2.11 headers (`_parse_rinex_header`) & summaries (`_parse_soi_summary_txt`). | `zipfile`, `georinex`, `hatanaka` |
| `gnss_logger_parser.py` | Parses Android `Raw`/`Fix` logs (`FullBiasNanos`, `TimeNanos`, `ReceivedSvTimeNanos`) and exports dual-frequency RINEX 3.04 `.obs`. | `numpy`, `pandas` |
| `rtklib_ppk.py` | Executes `rnx2rtkp` when installed; falls back to `PYTHON_DGNSS` using `LAKH` pseudorange corrections & `.26n` ephemeris. | `numpy`, `scipy`, `subprocess` |
| `geodesy.py` | `ecef_to_wgs84`, `make_coordinate_3d` ($H_{\text{MSL}} = h - N$), and `get_utm_transformers` (`EPSG:32644`). | `pyproj`, `geographiclib`, `geopy` |
| `school_discovery.py` | Queries Overpass/Open-Elevation when online with fallback to `lakhimpur_schools.json`; builds per-school exits & assembly zones. | `httpx`, `json` |
| `campus_analyzer.py` | Computes metric campus dimensions, multi-wing building footprints, clearances (`elev - water_elev`), and risk (`SAFE`/`CAUTION`/`CRITICAL`). | `shapely` |
| `evacuation_graph.py` | Runs 3D A\* (`_astar_shortest_path`) avoiding blocked/flooded exits (`< 0.30 m` clearance); exports `campus_graph.geojson` & `.qml`. | `heapq`, `shapely` |
| `disaster_state.py` | Manages live simulation state (`DisasterStateManager.apply_update`), auto-escalates `WATCH` (`< 1.5 m`) & `EVACUATE` (`< 0.5 m`), broadcasts `/ws/alerts`. | `fastapi.WebSocket`, `socket` |

### 5.2 API Endpoints (`app/api/routes.py`)
- `GET /` — Serves the 3D Command Center (`app/static/host_simulator.html`).
- `GET /api/v1/health` — Server status, `rnx2rtkp` availability, and active CORS station.
- `GET /api/v1/schools/nearby` — Lists nearby schools with baseline distance from `LAKH`.
- `POST /api/v1/cors/upload` / `POST /api/v1/campus/process-upload` — Upload custom SoI CORS `.zip` or Android GNSS walk `.txt` files.
- `GET /api/v1/live/state` & `POST /api/v1/live/simulate` — Read/update modeled hazard scenarios (`water_surface_elevation_msl_m`, `blocked_exit_ids`, `disaster_type`).
- `WS /ws/alerts` — Real-time WebSocket push stream to connected clients.
- `GET /api/v1/campus/geojson` & `GET /api/v1/campus/qgis-style` — Export QGIS-ready GeoJSON and `.qml` style.
- `GET /api/v1/app/android-apk` — Serves `data/outputs/SchoolEvac.apk` for wireless Android installation.

### 5.3 Web Dashboard & Flutter Android App (`app/static/`, `flutter_app/`)
- **Web 3D Command Center (`host_simulator.html`):** Blue & White interface with interactive 3D/2D canvas (orbit, zoom, 2D/3D toggle), KPI summary cards, school switcher, water-level slider, gate overrides, and CORS-verified assembly proof cards.
- **Flutter Android App (`flutter_app/`):** MVVM architecture with zero third-party dependencies (`pubspec.yaml`), 60fps `CustomPainter` 3D/2D map (`campus_map_painter.dart`), `HostApiService` WebSocket client with on-device offline cache (`schoolevac_last_state.json`), `GnssPlatformService` (`MethodChannel` for `GnssMeasurement` & haptics), and a **GNSS Field Survey** tab.

---

## 6. Outcomes
- Provides a working **web dashboard** and **Flutter Android app** demonstrating CORS and GNSS file processing, campus scenario display, candidate 3D A\* routes to assembly points, and dynamic route updates (including no-passable-route states) when demo water levels or exit statuses change.
- **Validation Boundary:** These outcomes demonstrate software behavior; they do **not** establish real-world coordinate accuracy, flood-detection accuracy, or route safety until validated by independent surveys, authoritative hazard feeds, school-approved plans, and supervised drills.

---

## 7. Applications & Deployment Prerequisites
With verified inputs and school approval, the system can help school and district staff map campus evacuation features, review candidate routes to assembly points, rehearse blocked-exit and flood scenarios, and communicate evacuation plans to teachers and students.

**Required Before Operational Use:**
1. School/district approval of campus geometry and evacuation plans.
2. Connection to current, authoritative hazard/flood feeds (e.g., CWC / NRSC / local gauges).
3. Validation of coordinate and vertical height references via independent field surveys.
4. Accessibility, capacity, and privacy review.
5. Testing of all routes and assembly zones through **supervised evacuation drills**.
