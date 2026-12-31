# SchoolEvac — Flutter Android App (`flutter_app/`)

This folder contains the standalone **Flutter Android Mobile Application** for **SchoolEvac**, separated from the Python backend so you can inspect, build, and run the mobile app cleanly.

---

## Folder Structure

```text
flutter_app/
├── lib/
│   ├── main.dart                                  # App entry & navigation
│   ├── domain/models/evacuation_models.dart       # Data models & GeoJSON parser
│   ├── data/
│   │   ├── repositories/evacuation_repository.dart
│   │   └── services/
│   │       ├── host_api_service.dart              # REST + WebSocket (/ws/alerts) + offline cache
│   │       └── gnss_platform_service.dart         # Android GnssMeasurement MethodChannel + haptics
│   └── ui/
│       ├── core/campus_map_painter.dart           # 60fps 3D/2D Isometric Campus & Flood Twin
│       └── features/
│           ├── evacuation/                        # Live alerts, A* safe route & assembly points
│           └── gnss_walk/                         # Field GNSS Survey walk & upload
├── android/                                       # AndroidManifest, Gradle & MainActivity.kt
├── test/                                          # Widget & GeoJSON parser tests
└── pubspec.yaml                                   # Zero 3rd-party dependencies (Flutter SDK only)
```

---

## Build & Run (Windows / macOS / Linux)

```bash
cd flutter_app
flutter pub get
flutter analyze --no-pub
flutter build apk --release
```

The release APK is generated at `flutter_app/build/app/outputs/flutter-apk/app-release.apk`.

To install directly on a connected Android phone:
```bash
flutter install
# or
adb install build/app/outputs/flutter-apk/app-release.apk
```

---

## Connecting to the Backend Server
1. Start the backend server (`python -m uvicorn app.main:app --host 0.0.0.0 --port 8001`).
2. Open **SchoolEvac** on Android and tap the **`HOST`** pill at the top right.
3. Choose **Wi-Fi LAN** (`http://<SERVER_LAN_IP>:8001`) or **USB (`adb reverse`)** (`http://127.0.0.1:8001`) and tap **Connect & Sync Alerts**.
