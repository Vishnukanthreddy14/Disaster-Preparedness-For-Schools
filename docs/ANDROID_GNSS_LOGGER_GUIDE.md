# Android Raw GNSS Logger Guide & School Evacuation Survey Checklist

This document lists **every requirement** to record a valid Android `GNSS Logger` file for post-processing against your Survey of India (SoI) CORS station (`LAKHIMPUR` / `LAKH`, `27.969552° N, 80.808952° E`) and building a complete **School Evacuation Application** (`campus_graph.geojson`).

---

## 1. What Is Required to Create a Real Android GNSS Logger File

### A. Phone & Android Developer Settings
1. **Supported Phone**: Android 8.0+ phone supporting **Raw GNSS Measurements** (dual-frequency `L1 + L5` strongly preferred for PPK/DGNSS accuracy).
2. **Disable GNSS Duty Cycling** *(Critical)*:
   - Enable **Developer Options** on Android.
   - Turn **ON** `Force full GNSS measurements` so carrier phase (`AccumulatedDeltaRangeMeters`) stays continuous without 1-second sleep gaps.
3. **App**: Install **Google GNSS Logger** (or **Geo++ RINEX Logger**).

### B. Settings Inside Google GNSS Logger
Enable these toggles before pressing **Start Log**:
- `Measurements` (`Raw` rows — provides `TimeNanos`, `FullBiasNanos`, `ReceivedSvTimeNanos`, `AccumulatedDeltaRangeMeters`, `CarrierFrequencyHz`, `Cn0DbHz`)
- `Location` (`Fix` rows — provides approximate lat/lon/alt + timestamps)
- `Navigation Messages` (optional backup ephemeris)
- Keep the phone upright with a clear view of the sky (avoid holding it against your chest; a selfie stick or tripod above head height reduces multipath).

### C. Time-Window Synchronization with SoI CORS (`Order_7.zip`)
- Your uploaded CORS archive (`LAKH191I.26o`) covers:
  - **Station**: `LAKHIMPUR` (`LAKH`)
  - **GPS Window**: `2026-07-10 08:00:00` to `10:00:00` GPS (`13:30` to `15:30` IST)
  - **Interval**: `60 s`
- For a real field walk, the SoI CORS RINEX observation file you download **must cover the exact same UTC/GPS date & time window** as your Android walk, and the school must be within **< 15 km** of the CORS station (`Lucknow Public School, Lakhimpur Kheri` is `2.02 km` from `LAKH`).

---

## 2. Points to Walk for a Complete School Evacuation Application

Dwell **30–60 seconds stationary** at each point (or tag the timestamp/label) so the post-processing solver averages out noise:

| Waypoint Role | Where to Stand / Log | Attributes Needed by Evacuation App |
|---|---|---|
| `perimeter` | All 4+ corners of the school boundary wall | Campus **width (m)**, **length (m)**, **perimeter (m)**, **area (m²)** |
| `building_corner` | 4 exterior ground corners of each school block | Building footprint, base **MSL elevation (m)**, **height above water surface (m)** |
| `building_roof` | Top terrace / highest accessible floor of each block | Exact **building height (m)** (`roof_msl - base_msl`) & floor count |
| `room_origin` | Ground & upper-floor classroom corridor / stairwell exits | Floor number, occupancy count, **vertical stair descent distance** |
| `exit` | Every campus gate & building exit door | `gate_width_m`, `wheelchair_accessible`, blocked/open status, **flood clearance (m)** |
| `walkway` | Key courtyard & driveway path junctions | `walkway_width_m`, surface passability, shortest-path graph edges |
| `assembly_point` | Main sports ground & any elevated courtyard/platform | `area_sqm`, `capacity_students` (~0.55 m²/student), **height above water surface (m)** |
| `water_surface` | Nearest river/canal bank water edge (or gauge reading) | Reference **water surface elevation (MSL m)** for freeboard & flood-tier checks |

---

## 3. Ready-to-Use Modeled GNSS Logger File (Included)

Because you do not yet have a field-walked file, we generated a physically valid, CORS-synchronized Google GNSS Logger file for the nearby school **Lucknow Public School (LPS), Lakhimpur Kheri** (`2.02 km` from `LAKH` CORS):

- **File**: `data/rover/gnss_log_lakh_lps_gola_walk.txt`
- **How it was constructed**: Uses the **real GPS satellites, broadcast ephemeris (`LAKH191I.26n`), and SoI CORS Pseudorange Corrections (`LAKH191I.26o`)** across 17 evacuation survey epochs (`2026-07-10 08:00:00`–`08:16:00` GPS) covering perimeter, Main Academic Block corners & roof, 2nd-floor & ground-floor stairwell origins, walkways, gates, and 2 assembly points.
- **Converted RINEX 3.04 Output**: `data/outputs/gnss_log_lakh_lps_gola_walk_rover.obs`
- **Verified Evacuation Graph**: `data/outputs/campus_graph.geojson` + `data/outputs/campus_graph.qml`
