import 'dart:async';
import 'dart:io';

import 'package:flutter/services.dart';

import '../../domain/models/evacuation_models.dart';

class GnssPlatformService {
  static const MethodChannel _channel = MethodChannel('com.schoolpreparedness.evac/gnss');
  static const EventChannel _events = EventChannel('com.schoolpreparedness.evac/gnss_stream');

  StreamSubscription<dynamic>? _sub;
  final StreamController<GnssWalkStatus> _statusController =
      StreamController<GnssWalkStatus>.broadcast();

  Stream<GnssWalkStatus> get statusStream => _statusController.stream;

  GnssWalkStatus _latest = GnssWalkStatus(
    platformInfo: Platform.isAndroid
        ? 'Android (Raw GNSS L1+L5 + GPS)'
        : Platform.isIOS
            ? 'iOS (CoreLocation GPS + Evacuation Alerts)'
            : 'Desktop',
  );

  GnssWalkStatus get currentStatus => _latest;

  Future<String?> startLogging() async {
    _sub?.cancel();
    _sub = _events.receiveBroadcastStream().listen((dynamic event) {
      if (event is Map) {
        _latest = _latest.copyWith(
          isLogging: (event['isLogging'] as bool?) ?? _latest.isLogging,
          rawMeasurementsCount: (event['rawCount'] as num?)?.toInt() ?? _latest.rawMeasurementsCount,
          taggedWaypointsCount: (event['taggedCount'] as num?)?.toInt() ?? _latest.taggedWaypointsCount,
          visibleSatellites: (event['visibleSats'] as num?)?.toInt() ?? _latest.visibleSatellites,
          dualFreqL5Count: (event['l5Count'] as num?)?.toInt() ?? _latest.dualFreqL5Count,
          lastLat: (event['lat'] as num?)?.toDouble() ?? _latest.lastLat,
          lastLon: (event['lon'] as num?)?.toDouble() ?? _latest.lastLon,
          lastAltM: (event['alt'] as num?)?.toDouble() ?? _latest.lastAltM,
          logFilePath: (event['filePath'] as String?) ?? _latest.logFilePath,
        );
        _statusController.add(_latest);
      }
    });

    final String? path = await _channel.invokeMethod<String>('startLogging');
    _latest = _latest.copyWith(isLogging: true, logFilePath: path);
    _statusController.add(_latest);
    return path;
  }

  Future<void> tagWaypoint({required String role, required String label}) async {
    await _channel.invokeMethod<void>('tagWaypoint', <String, String>{
      'role': role,
      'label': label,
    });
  }

  Future<String?> stopLogging() async {
    final String? path = await _channel.invokeMethod<String>('stopLogging');
    await _sub?.cancel();
    _sub = null;
    _latest = _latest.copyWith(isLogging: false, logFilePath: path ?? _latest.logFilePath);
    _statusController.add(_latest);
    return _latest.logFilePath;
  }

  Future<void> triggerEvacuationHaptics() async {
    await HapticFeedback.heavyImpact();
    await Future<void>.delayed(const Duration(milliseconds: 180));
    await HapticFeedback.vibrate();
  }

  void dispose() {
    _sub?.cancel();
    _statusController.close();
  }
}
