# SchoolEvac — Disaster Preparedness For Schools (SoI CORS + 3D Evacuation)

> **Problem Statement:** *Build an evacuation planning app using CORS to mark safe routes and assembly points for natural disasters.*

## Our Proposed Solution

**SchoolEvac** is our team's end-to-end **Backend Server & 3D Command Center + Android Mobile App (`SchoolEvac.apk`)** powered by **Survey of India (SoI) CORS** (`LAKHIMPUR` / `LAKH`, `Order_7.zip`) and **Android Raw GNSS**. Our solution computes true Mean Sea Level (MSL) campus elevations, detects flood risk in real time, computes **3D A\* shortest safe routes** around flooded/blocked exits, and broadcasts live alerts over WebSockets to teachers' Android phones.

---

## Key Features

- **SoI CORS + Differential GNSS (`Order_7.zip`)**: Ingests real SoI RINEX 2.11 observations (`LAKH191I.26o/.26n/.26g`, `120` epochs, `27.969552° N, 80.808952° E`) and converts Android raw `GnssMeasurement` logs to **RINEX 3.04** for `RTKLIB` / `PYTHON_DGNSS` post-processing.
- **MSL Flood Clearance Detection**: Converts ellipsoidal height to orthometric MSL ($H = h - N$, $N \approx -63.2\text{ m}$) and computes `Clearance = Elevation (MSL) - Water Level (MSL)`.
  - Exit clearance `< 0.30 m` → Exit marked **CLOSED** (**Red Flag pin**).
  - Min clearance `< 1.50 m` → Auto-escalates to **`WATCH`**.
  - Min clearance `< 0.50 m` → Auto-escalates to **`EVACUATE`** + phone vibration.
- **3D A\* Safe Route Engine**: Routes *inside* each school campus, avoiding flooded or fire-blocked gates and guiding users to verified elevated Assembly Zones (`+X.Xm DRY`).
- **3D Command Center (`http://localhost:8001/`)**: Clean Blue & White web console with 5 unique Lakhimpur schools (`1.95–5.19 km` from `LAKH` CORS), interactive **3D/2D Campus Spatial Twin**, flood-level slider, gate overrides, and **CORS-Verified Safe Zone Proof Cards**.
- **Android Mobile App (`SchoolEvac.apk`)**: Zero-bloat Flutter app with live WebSocket alerts (`/ws/alerts`), interactive 3D/2D map, 1-tap location chips, **GNSS Field Survey** uploader, and **on-device offline route caching** (`schoolevac_last_state.json`).
- **QGIS Export**: Generates `data/outputs/campus_graph.geojson` and `campus_graph.qml` with embedded `LAKH` CORS metadata.

---

## How the Web App & Mobile App Work

### 1. Web App — 3D Command Center (`http://localhost:8001/`)
- **Control & Monitoring Desk:** Runs on the backend server (`app/static/host_simulator.html`) for school administrators and disaster-response operators.
- **School & Flood Simulation:** Switch between 5 Lakhimpur Kheri schools (each showing its CORS baseline distance from `LAKH`), adjust the **River Water Surface (m MSL)** slider, or toggle **Gate / Exit Overrides** (`NORMAL` / `WATCH` / `EVACUATE`).
- **Interactive 3D/2D Spatial Twin:** Drag to orbit/tilt, scroll to zoom, and toggle 3D/2D views. Displays realistic multi-story school buildings, rising floodwater, **Bright Green** A\* safe routes, **`✚` Safe Zone beacons (`+X.Xm DRY`)**, and **Red Flag pins (`⚑`)** on closed/at-risk exits.
- **CORS-Verified Safe Zone Proof:** Displays live height above water (`+X.XX m`), student capacity, area (`m²`), and `VERIFIED SAFE` / `FLOOD RISK` badges, plus **Export GeoJSON** for QGIS.

### 2. Mobile App — Android Evacuation Guide (`flutter_app/` → `SchoolEvac.apk`)
- **Real-Time WebSocket Sync (`/ws/alerts`):** Connects over local Wi-Fi/Hotspot (or USB `adb reverse`) showing **`● LIVE`**. Automatically receives alert updates, triggers **emergency vibration** on `EVACUATE NOW`, and displays hazard-specific safety precautions.
- **3D/2D Interactive Map & Location Chips:** Teachers/staff can drag to orbit 3D, pinch to zoom, and tap **`2nd Floor`**, **`Ground Lobby`**, **`Main Gate`**, or **`GPS Auto`** to immediately see their **Shortest Safe Route** (`Distance`, `Walk Time`, `Clearance`).
- **Offline Resilience:** Caches the latest verified campus graph and A\* routes on-device (`schoolevac_last_state.json`) so evacuation guidance continues working even if Wi-Fi or cellular drops.
- **Built-in GNSS Field Survey:** Behind the top-right compass icon, surveyors can record raw campus walks (tagging Perimeter, Exits, Buildings, Assembly Points) and upload them directly to `POST /api/v1/campus/process-upload`.

---

## Project Structure

```text
GNSS Logger/
├── app/
│   ├── main.py                        # FastAPI app & static routes
│   ├── api/routes.py                  # REST + WebSocket (/ws/alerts) + APK endpoints
│   ├── services/
│   │   ├── cors_ingestor.py           # SoI CORS .zip / RINEX 2.11 parser
│   │   ├── gnss_logger_parser.py      # Android GnssMeasurement -> RINEX 3.04
│   │   ├── rtklib_ppk.py              # RTKLIB rnx2rtkp + Python DGNSS solver
│   │   ├── geodesy.py                 # ECEF <-> WGS84, UTM, Geoid -> MSL
│   │   ├── school_discovery.py        # 5 Lakhimpur schools & Overpass/DEM lookup
│   │   ├── campus_analyzer.py         # Campus geometry, buildings & flood clearance
│   │   ├── evacuation_graph.py        # 3D A* routing & QGIS GeoJSON export
│   │   ├── disaster_state.py          # Live alert state & auto-escalation
│   │   └── pipeline.py                # End-to-end campus processing pipeline
│   └── static/host_simulator.html     # Blue & White 3D Command Center (3D/2D)
├── flutter_app/                       # Flutter Android app (SchoolEvac.apk)
│   └── lib/                           # Clean MVVM: 3D CustomPainter, WebSocket, GNSS walk
├── data/
│   ├── cors/Order_7.zip               # Real SoI CORS archive (LAKHIMPUR)
│   ├── reference/lakhimpur_schools.json
│   └── outputs/
│       ├── SchoolEvac.apk             # Ready-to-install Android release APK
│       └── campus_graph.geojson       # QGIS-ready campus evacuation graph
├── docs/
│   ├── PROJECT_DOCUMENTATION.md       # Full technical documentation (objectives, methodology, dataset, outcomes)
│   ├── SchoolEvac_Presentation.pdf    # 15-slide hackathon & evaluation presentation deck
│   └── ANDROID_GNSS_LOGGER_GUIDE.md
├── tests/                             # Pytest API, geodesy, PPK & A* test suite
└── requirements.txt                   # Python backend dependencies
```

---

## Quick Start

### Option A — Windows (PowerShell / Command Prompt)
```powershell
# 1. Create & activate virtual environment (optional, recommended)
python -m venv .venv
.venv\Scripts\activate

# 2. Install backend dependencies & start server
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8001
```
- Open **`http://localhost:8001/`** in Chrome/Edge to explore the **3D Command Center** (API docs: `http://localhost:8001/docs`).
- Find your Windows Wi-Fi IPv4 address with `ipconfig` (so your Android phone can connect at `http://<WINDOWS_IPv4>:8001`).
- *(If Windows Firewall prompts, allow Python on Private/Public networks so phones on the same Wi-Fi can reach port `8001`.)*

### Option B — macOS / Linux
```bash
pip install -r requirements.txt
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8001
```
Open **`http://localhost:8001/`** in your browser (API docs at `http://localhost:8001/docs`).

### Android Mobile App (`flutter_app/` — Dedicated Folder)
The complete Flutter Android source code lives in its own separate folder: **[`flutter_app/`](./flutter_app/)** (and on the `mobile-app-flutter` branch).
- **Over Wi-Fi (same network as server):** Open `http://<SERVER_LAN_IP>:8001/api/v1/app/android-apk` on your Android phone to download and install `SchoolEvac.apk`.
- **Build from Source (Windows / Mac):**
  ```bash
  cd flutter_app
  flutter pub get
  flutter build apk --release
  ```
- **Install via USB (Windows / Mac):**
  ```bash
  adb install data/outputs/SchoolEvac.apk
  adb reverse tcp:8001 tcp:8001   # optional: use http://127.0.0.1:8001 in app
  ```

### 3. Run Verification Tests
```bash
python3 -m pytest -v
cd flutter_app && flutter analyze --no-pub
```

---

## Key API Endpoints

| Method & Path | Description |
| :--- | :--- |
| `GET /` | 3D Command Center (Blue & White 3D/2D Simulator) |
| `GET /api/v1/health` | Server health, RTKLIB status, and active CORS (`LAKH`) |
| `GET /api/v1/schools/nearby` | List nearby schools with distance from `LAKH` CORS |
| `GET /api/v1/live/state` | Current alert level, clearances, A\* routes, and GeoJSON |
| `POST /api/v1/live/simulate` | Update water level, hazard type, or blocked gates & broadcast |
| `WS /ws/alerts` | Real-time WebSocket stream to Android clients |
| `POST /api/v1/campus/process-upload` | Upload Android GNSS walk log (`.txt`) + optional CORS `.zip` |
| `GET /api/v1/app/android-apk` | Download `SchoolEvac.apk` directly to Android |
| `GET /api/v1/campus/geojson` | Download `campus_graph.geojson` for QGIS |

---

## Why This Project Solves a Real Problem (Clear Justification)

1. **The Real-World Gap:** During monsoon floods in regions like Lakhimpur Kheri, river water levels rise by **1–2 meters**. Standard smartphone GPS has **10–15 meters of vertical height error**, making it impossible to know whether a school exit gate is safely above water or flooded. Furthermore, public map apps only route on public roads—not inside school campuses.
2. **How Our Prototype Solves It:**
   - Anchors all campus measurements to real **Survey of India CORS (`LAKH` — `Order_7.zip`)** observations (`27.969552° N, 80.808952° E`, `120` epochs).
   - Applies differential GNSS corrections (`DGNSS/PPK`) and local geoid conversion ($N \approx -63.2\text{ m}$) to obtain true **Mean Sea Level (MSL)** elevations.
   - Computes real-time flood clearance (`Elevation - Water Level`), blocks unsafe gates (`< 0.30 m`), runs **3D A\*** interior routing, and pushes live WebSocket alerts (`/ws/alerts`) to teachers' Android phones (with on-device offline caching).

## Simulation vs. Real Data (Transparent Scope)
- **100% Real Official Data:** Survey of India CORS archive (`Order_7.zip` / `LAKH`), Lakhimpur Kheri school locations and CORS baselines, and Ul River / Sharda Canal flood datums.
- **Simulated Components (and Why):** Because we could not physically travel to Lakhimpur Kheri to walk inside those campuses or install physical river-bank sensors on-site, on-campus GNSS rover walks and rising river water levels are simulated for this prototype.
- **Production Plug-and-Play:** The backend runs the **exact same** RINEX 3.04, DGNSS/PPK, MSL geodesy, and A\* routing pipeline on synthetic and real data—uploading any real Android GNSS walk (`POST /api/v1/campus/process-upload`) or connecting a live IoT/CWC river sensor (`POST /api/v1/live/simulate`) works immediately with zero code changes.
