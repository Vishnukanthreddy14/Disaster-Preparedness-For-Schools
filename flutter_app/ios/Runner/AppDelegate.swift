import CoreLocation
import Flutter
import UIKit

@main
@objc class AppDelegate: FlutterAppDelegate, CLLocationManagerDelegate {
  private let locationManager = CLLocationManager()
  private var eventSink: FlutterEventSink?
  private var fileHandle: FileHandle?
  private var activeFileURL: URL?
  private var isLogging = false
  private var taggedCount = 0
  private var lastLat: Double?
  private var lastLon: Double?
  private var lastAlt: Double?

  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    GeneratedPluginRegistrant.register(with: self)

    if let controller = window?.rootViewController as? FlutterViewController {
      let methodChannel = FlutterMethodChannel(
        name: "com.schoolpreparedness.evac/gnss",
        binaryMessenger: controller.binaryMessenger
      )
      let eventChannel = FlutterEventChannel(
        name: "com.schoolpreparedness.evac/gnss_stream",
        binaryMessenger: controller.binaryMessenger
      )
      eventChannel.setStreamHandler(StreamHandlerBridge(delegate: self))

      locationManager.delegate = self
      locationManager.desiredAccuracy = kCLLocationAccuracyBestForNavigation

      methodChannel.setMethodCallHandler { [weak self] call, result in
        guard let self = self else { return }
        switch call.method {
        case "startLogging":
          self.locationManager.requestWhenInUseAuthorization()
          let url = self.startGpsWalkLog()
          result(url?.path)
        case "tagWaypoint":
          let args = call.arguments as? [String: String]
          let role = args?["role"] ?? "perimeter"
          let label = args?["label"] ?? "Waypoint"
          self.tagWaypoint(role: role, label: label)
          result(nil)
        case "stopLogging":
          result(self.stopGpsWalkLog()?.path)
        default:
          result(FlutterMethodNotImplemented)
        }
      }
    }

    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  func setEventSink(_ sink: FlutterEventSink?) {
    eventSink = sink
    emitStatus()
  }

  private func startGpsWalkLog() -> URL? {
    let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first!
    let fileURL = docs.appendingPathComponent("gnss_log_ios_\(Int(Date().timeIntervalSince1970)).txt")
    let header = "# Version: v1.0.0 FlutteriOS CoreLocation\n" +
      "# Fix,Provider,LatitudeDegrees,LongitudeDegrees,AltitudeMeters,SpeedMps,AccuracyMeters,BearingDegrees,UnixTimeMillis,PointId,Role,Label\n"
    try? header.write(to: fileURL, atomically: true, encoding: .utf8)
    fileHandle = try? FileHandle(forWritingTo: fileURL)
    fileHandle?.seekToEndOfFile()
    activeFileURL = fileURL
    taggedCount = 0
    isLogging = true
    locationManager.startUpdatingLocation()
    emitStatus()
    return fileURL
  }

  private func tagWaypoint(role: String, label: String) {
    guard let lat = lastLat, let lon = lastLon else { return }
    let alt = lastAlt ?? 0.0
    taggedCount += 1
    let ms = Int(Date().timeIntervalSince1970 * 1000)
    let line = "Fix,GPS,\(lat),\(lon),\(alt),0.0,3.0,0.0,\(ms),\(role)_\(taggedCount),\(role),\(label)\n"
    if let data = line.data(using: .utf8) {
      fileHandle?.write(data)
    }
    emitStatus()
  }

  private func stopGpsWalkLog() -> URL? {
    locationManager.stopUpdatingLocation()
    try? fileHandle?.close()
    fileHandle = nil
    isLogging = false
    emitStatus()
    return activeFileURL
  }

  func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
    guard let loc = locations.last else { return }
    lastLat = loc.coordinate.latitude
    lastLon = loc.coordinate.longitude
    lastAlt = loc.altitude
    emitStatus()
  }

  private func emitStatus() {
    DispatchQueue.main.async { [weak self] in
      guard let self = self else { return }
      self.eventSink?([
        "isLogging": self.isLogging,
        "rawCount": 0,
        "taggedCount": self.taggedCount,
        "visibleSats": 0,
        "l5Count": 0,
        "lat": self.lastLat as Any,
        "lon": self.lastLon as Any,
        "alt": self.lastAlt as Any,
        "filePath": self.activeFileURL?.path as Any,
      ])
    }
  }
}

private final class StreamHandlerBridge: NSObject, FlutterStreamHandler {
  private weak var delegate: AppDelegate?
  init(delegate: AppDelegate) { self.delegate = delegate }
  func onListen(withArguments arguments: Any?, eventSink events: @escaping FlutterEventSink) -> FlutterError? {
    delegate?.setEventSink(events)
    return nil
  }
  func onCancel(withArguments arguments: Any?) -> FlutterError? {
    delegate?.setEventSink(nil)
    return nil
  }
}
