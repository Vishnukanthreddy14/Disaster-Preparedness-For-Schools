# SchoolEvac — Changes Log (3D Animated Upgrade & Fixes)

This file lists all corrections, architectural improvements, and 3D animated visual upgrades made to the **Mac Host Backend** and **Android Mobile App (`SchoolEvac.apk`)**.

---

## 1. 3D Animated Isometric Evacuation & Flood View (Android App)
- **File**: `flutter_app/lib/ui/core/campus_map_painter.dart`
- **Changes**:
  - Replaced the static 2D `CustomPainter` with a 60fps `StatefulWidget` (`CampusMapWidget`) driven by an `AnimationController` and `_CampusMap3DPainter`.
  - **Realistic Multi-Story 3D School Building**: Renders sandstone/cream shaded walls, mid-floor cornice band, 2 floors of lit glass classroom windows, warm terracotta roof with a rooftop stairwell bulkhead, and ground drop shadow.
  - **Natural Campus Grounds & Landscape**: Grassy campus courtyard with 3D stone boundary curb, low-lying river/canal channel, paved approach road, and 3D swaying trees with ground shadows.
  - **Animated 3D Flood Water Plane**: Renders a translucent, elevation-accurate water slab at `waterSurfaceElevationMslM` with animated wave crests and color shifts (`NORMAL` -> `WATCH` -> `EVACUATE`).
  - **Animated A\* Safe Route & 3D Landmarks**: Draws the 3D-elevated A\* evacuation path with directional arrowheads and flowing white energy pulses, raised concrete `SAFE A` / `SAFE B` plazas with pulsing beacon poles, and twin 3D exit gate pillars (showing a red barrier when blocked/flooded).
  - **Interactive Controls**: Drag to orbit/tilt in 3D, pinch to zoom, top-left live water/clearance HUD pill, and top-right `3D`/`2D` toggle + `Reset View` button.

## 2. 3D Animated Isometric Simulator (Mac Host Console)
- **File**: `app/static/host_simulator.html`
- **Changes**:
  - Upgraded the Host Console `<canvas id="campusCanvas">` to a matching 60fps `requestAnimationFrame` 3D architectural & landscape renderer.
  - Includes multi-story 3D school building with windows & rooftop bulkhead, grassy courtyard with 3D boundary wall, river/canal embankment, paved approach road & concrete walkways, 3D swaying trees, raised assembly plazas, twin 3D gate pillars, rising floodwater waves, and animated A\* route pulses.
  - Added mouse drag to orbit/tilt, scroll wheel to zoom, `3D View` / `2D View` toggle button, and `Reset View` button.

## 3. Mac-to-Android Connection, Offline Cache & Code Fixes
- **File**: `flutter_app/lib/ui/features/evacuation/view_models/evacuation_view_model.dart`
  - Updated default `_hostUrl` from the expired `localhost.run` tunnel URL to the Mac's Wi-Fi LAN address (`http://172.22.181.248:8001`).
- **File**: `flutter_app/lib/ui/features/evacuation/views/evacuation_view.dart`
  - Passed `waterSurfaceM`, `minClearanceM`, and `alertLevel` to `CampusMapWidget` so the 3D water plane reacts live to Mac flood alerts.
  - Updated the Host Connection bottom sheet presets to `Wi-Fi LAN (Mac)` (`http://172.22.181.248:8001`), `USB (adb reverse)` (`http://127.0.0.1:8001`), and `Emulator Host` (`http://10.0.2.2:8001`).
  - Replaced all deprecated `.withOpacity(...)` calls with `.withValues(alpha: ...)`.
- **File**: `flutter_app/lib/data/services/host_api_service.dart`
  - Added local JSON state caching (`schoolevac_last_state.json` in temp storage) so the Android app retains and displays the last verified A\* safe route and assembly points even if network connectivity drops during an emergency.
- **File**: `flutter_app/test/widget_test.dart`
  - Removed unused `package:flutter/material.dart` import.

## 4. MNC Enterprise UI/UX & Non-Overlapping 3D/2D Map Overhaul
- **Mac Host Console (`app/static/host_simulator.html`)**:
  - Redesigned to a spacious, enterprise-grade Command Center layout (`24px` grid gaps, `22px` card padding, sticky glassmorphic navbar, refined slate surfaces, hairline borders, and clean KPI cards).
  - Upgraded the 3D/2D map canvas with spacious framing (`0.34` scale), collision-aware pill callouts (`SCHOOL BUILDING`, `SAFE ZONE A/B`, `MAIN EXIT`, `NORTH EXIT`, `BLOCKED`), bounded floodwater (river channel in normal state, expanding onto low ground during flood), and hid noisy intermediate waypoint dots.
- **Android App (`flutter_app/lib/ui/core/campus_map_painter.dart`, `evacuation_view.dart`)**:
  - Added collision-aware `_drawTag` pill callouts so location badges never overlap in 3D or 2D mode, spacious map framing (`0.33` scale, `365px` viewport), bounded floodwater visualization, and generous `18–20px` spacing with hairline borders across all cards.

## 5. Safe Zone Naming & Automatic Flood Alert Escalation Fixes
- **Distinct Safe Zone Labels** (`app/static/host_simulator.html`, `flutter_app/lib/ui/core/campus_map_painter.dart`):
  - Fixed a string-matching bug where `.contains('A')` matched the `'A'` in `"Assembly Point B..."`, causing both assembly zones to display as `SAFE ZONE A`.
  - Updated labels to distinct, unambiguous names: **`MAIN GROUND (A)`** and **`HIGH COURTYARD (B)`**.
- **Automatic Alert Escalation & Live Broadcast** (`app/services/disaster_state.py`, `app/static/host_simulator.html`):
  - Fixed `DisasterStateManager.apply_update` so simulating a water level that triggers `CAUTION` or `CRITICAL` flood risk automatically escalates `alert_level` to `WATCH` or `EVACUATE` (instead of staying `NORMAL`).
  - Wired `change` listeners on the water slider, number input, school/hazard/alert dropdowns, and gate blockage checkboxes so any simulation change immediately broadcasts over `/ws/alerts` to all connected Android phones.

## 6. Per-School 3D Architecture, CORS Distance Clarity & Route Occlusion Fix
- **CORS-to-School Distance Label** (`app/static/host_simulator.html`):
  - Clarified school dropdown labels to explicitly show `(<km> km from LAKH CORS)`.
- **Per-School Rover Scoping** (`app/services/disaster_state.py`):
  - Scoped the default LPS Gola rover walk file (`gnss_log_lakh_lps_gola_walk.txt`) to `lakh_lps_gola` so switching to other schools uses each school's own footprint, elevation, capacity, and A\* routes.
- **Unique 3D Building Styles & Clean Route Layering** (`app/static/host_simulator.html`, `flutter_app/lib/ui/core/campus_map_painter.dart`, `evacuation_view.dart`):
  - Added distinct per-school 3D building styles (2-story vs 3-story, unique roof colors, wall palettes, and school-specific roof labels: `LPS MAIN BLOCK`, `GREEN FIELD WING`, `KV SSB CAMPUS`, `CHILDREN'S ACAD`, `AJMANI INTL BLOCK`).
  - Moved A\* route rendering **before** 3D building extrusion so ground evacuation paths never draw over building roofs.

## 7. Per-School Unique Layouts & Pure Blue-and-White Mac UI
- **Unique Exits, Assembly Points & Multi-Building Campuses** (`app/services/school_discovery.py`, `app/services/campus_analyzer.py`):
  - Customized every Lakhimpur school with distinct gate locations/names, assembly safe zone coordinates/names, and multi-building or uniquely positioned footprints (`Green Field Main Wing` + `Junior Science Wing`, `KV Senior Academic Block` + `Admin & Library Block`, `Ajmani International Block` + `Auditorium & Sports Wing`, `Children's Academy Block`, `Main Academic Block`).
- **Two-Color Blue & White Mac Command Center** (`app/static/host_simulator.html`):
  - Redesigned the localhost Command Center (`http://localhost:8001/`) using strictly **Blue & White** (`#FFFFFF`, `#F4F8FF`, `#2563EB`, `#1E3A8A`) across the navbar, cards, badges, tables, and the 3D/2D spatial canvas, with multi-building rendering and per-school exit/assembly labels.
- **Dynamic Exit & Assembly Labels in Android App** (`flutter_app/lib/ui/core/campus_map_painter.dart`):
  - Updated Flutter 3D/2D map callouts to dynamically display each school's own exit and assembly zone names.

## 8. Realistic Building Palette & Semantic Green/Red Safety Symbols
- **Realistic 3D Buildings inside Blue & White Command Center** (`app/static/host_simulator.html`):
  - Kept the Mac localhost Command Center UI in clean **Blue & White**, while restoring natural realistic building colors (sandstone walls, terracotta/slate/teal/ochre roofs, grassy courtyard, swaying green trees) inside the 3D/2D spatial canvas.
- **Green Safe Routes & Red Flag Risk Pins** (`app/static/host_simulator.html`, `flutter_app/lib/ui/core/campus_map_painter.dart`):
  - **Bright Green (`#22C55E`)** for the safest A\* evacuation route and safe assembly zones (`★ ... · SAFE`).
  - **Red (`#EF4444`)** dashed danger line for closed/flooded routes, and animated **3D Red Flag Location Pins** (`⚑ ... · RISK` / `CLOSED`) on any blocked exit or at-risk location.

## 9. Safe Assembly Point Visual & Proof Enhancements
- **Shelter Cross Beacon & Live Dry-Clearance Callout** (`app/static/host_simulator.html`, `flutter_app/lib/ui/core/campus_map_painter.dart`):
  - Added a white shelter cross (`✚`) inside the bright green Assembly Safe Zone beacon, raised 3D foundation skirt, and live `+X.Xm DRY` elevation clearance directly on the map pill.
- **CORS-Verified Safe Zone Proof Cards** (`app/static/host_simulator.html`, `flutter_app/lib/ui/features/evacuation/views/evacuation_view.dart`):
  - Added dedicated `VERIFIED SAFE` proof cards/rows displaying each assembly point's exact `+X.XX m above water`, student capacity, area (`m²`), and shield/flag status icon.

## 10. Verification & Build Outputs
- `flutter analyze --no-pub`: **0 issues found**.
- `flutter build apk --release --no-pub`: Built `flutter_app/build/app/outputs/flutter-apk/app-release.apk` (**49.9 MB**) and copied to `data/outputs/SchoolEvac.apk`.
- `python3 -m pytest -v`: **10 passed**.
- Mac Backend Server: Running on `http://0.0.0.0:8001` (Host Console: `http://localhost:8001/`, APK download: `http://172.22.181.248:8001/api/v1/app/android-apk`).
