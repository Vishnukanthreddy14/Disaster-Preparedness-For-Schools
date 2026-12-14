# SchoolEvac — Cross-Platform Flutter App (iOS & Android)

Cross-platform **Flutter + Dart** mobile application for **Disaster Preparedness For Schools**, connecting over REST + WebSocket to your Mac Host (`http://<HOST_IP>:8001`).

## Tech Stack
- **Framework & Language**: Flutter + Dart (`>=3.3.0 <4.0.0`), zero external `pub.dev` dependencies (`dart:io` `HttpClient` + `WebSocket`, `dart:convert`, `CustomPainter` vector map).
- **Architecture**: Layered MVVM (`domain/models`, `data/services`, `data/repositories`, `ui/features/*/view_models`, `ui/features/*/views`) using `ChangeNotifier` + `ListenableBuilder`.
- **Platform Channels**:
  - **Android** (`MainActivity.kt`): `LocationManager.registerGnssMeasurementsCallback` (`L1 + L5` Raw GNSS measurements + GPS Fix) + `VIBRATE` + `usesCleartextTraffic="true"`.
  - **iOS** (`AppDelegate.swift`): `CLLocationManager` GPS Fix logging + `NSAllowsArbitraryLoads` for local Wi-Fi host connections.

## Installing & Running on Both iOS and Android

1. **Keep the Host Backend running on this Mac**:
   ```bash
   python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8001
   ```
2. **Initialize platform build files (one-time inside `flutter_app/`)**:
   ```bash
   cd flutter_app
   flutter create . --platforms=android,ios
   flutter pub get
   ```
   *(Running `flutter create .` preserves your `lib/`, `test/`, `android/app/src/main/kotlin/.../MainActivity.kt`, `AndroidManifest.xml`, `ios/Runner/AppDelegate.swift`, and `Info.plist` while generating the Gradle wrapper and Xcode Runner project files.)*
3. **Run on Android (Emulator or Physical Phone)**:
   ```bash
   flutter run -d android
   ```
   - Emulator host URL: `http://10.0.2.2:8001`
   - Physical Android phone (same Wi-Fi/hotspot): `http://<YOUR_MAC_LAN_IP>:8001`
   - Build APK for sharing/installation: `flutter build apk --release`
4. **Run on iOS (iOS Simulator or iPhone via Xcode)**:
   ```bash
   flutter run -d ios
   ```
   - iOS Simulator host URL: `http://localhost:8001`
   - Physical iPhone (same Wi-Fi/hotspot): `http://<YOUR_MAC_LAN_IP>:8001`
   - Build IPA for installation: `flutter build ipa` (or open `ios/Runner.xcworkspace` in Xcode)
