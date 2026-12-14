import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';

import 'package:school_evac_flutter/data/repositories/evacuation_repository.dart';
import 'package:school_evac_flutter/data/services/gnss_platform_service.dart';
import 'package:school_evac_flutter/domain/models/evacuation_models.dart';

class EvacuationViewModel extends ChangeNotifier {
  EvacuationViewModel({
    required EvacuationRepository repository,
    required GnssPlatformService gnssService,
  })  : _repository = repository,
        _gnssService = gnssService {
    _stateSub = _repository.liveStateStream.listen((LiveEvacuationState? state) {
      final bool newlyEvacuating = state != null &&
          state.alertLevel == 'EVACUATE' &&
          state.updatedAtUtc != _lastTriggeredUpdate;
      if (newlyEvacuating) {
        _lastTriggeredUpdate = state.updatedAtUtc;
        _gnssService.triggerEvacuationHaptics();
      }
      _liveState = state;
      if (state != null && _selectedOriginId == null && state.routes.isNotEmpty) {
        _selectedOriginId = state.routes.first.originId;
      }
      notifyListeners();
    });

    _statusSub = _repository.connectionStatusStream.listen((ConnectionStatus s) {
      _connectionStatus = s;
      notifyListeners();
    });

    _errSub = _repository.errorStream.listen((String? err) {
      _errorMessage = err;
      notifyListeners();
    });

    _gnssSub = _gnssService.statusStream.listen((GnssWalkStatus st) {
      _userLat = st.lastLat;
      _userLon = st.lastLon;
      notifyListeners();
    });
  }

  final EvacuationRepository _repository;
  final GnssPlatformService _gnssService;

  StreamSubscription<LiveEvacuationState?>? _stateSub;
  StreamSubscription<ConnectionStatus>? _statusSub;
  StreamSubscription<String?>? _errSub;
  StreamSubscription<GnssWalkStatus>? _gnssSub;

  // Defaults to the Mac Host Wi-Fi LAN IP for direct local alerts
  String _hostUrl = 'http://172.22.181.248:8001';
  String get hostUrl => _hostUrl;

  LiveEvacuationState? _liveState;
  LiveEvacuationState? get liveState => _liveState;

  ConnectionStatus _connectionStatus = ConnectionStatus.disconnected;
  ConnectionStatus get connectionStatus => _connectionStatus;

  String? _errorMessage;
  String? get errorMessage => _errorMessage;

  String? _selectedOriginId;
  String? get selectedOriginId => _selectedOriginId;

  double? _userLat;
  double? get userLat => _userLat;
  double? _userLon;
  double? get userLon => _userLon;

  String? _lastTriggeredUpdate;

  void updateHostUrl(String value) {
    _hostUrl = value.trim();
  }

  Future<void> connect([String? overrideUrl]) async {
    if (overrideUrl != null && overrideUrl.trim().isNotEmpty) {
      _hostUrl = overrideUrl.trim();
      notifyListeners();
    }
    await _repository.connectToHost(_hostUrl);
  }

  void selectOrigin(String originId) {
    _selectedOriginId = originId;
    notifyListeners();
  }

  void autoSelectNearestOriginFromGps() {
    final LiveEvacuationState? st = _liveState;
    final double? lat = _userLat;
    final double? lon = _userLon;
    if (st == null || lat == null || lon == null || st.routes.isEmpty) return;

    EvacuationRoute? nearest;
    double bestDist = double.infinity;
    for (final EvacuationRoute rt in st.routes) {
      if (rt.pathCoords.isEmpty) continue;
      final GeoPoint3D start = rt.pathCoords.first;
      final double d = math.sqrt(
        math.pow(start.lat - lat, 2) + math.pow(start.lon - lon, 2),
      );
      if (d < bestDist) {
        bestDist = d;
        nearest = rt;
      }
    }
    if (nearest != null) {
      _selectedOriginId = nearest.originId;
      notifyListeners();
    }
  }

  List<MapEntry<String, String>> get availableOrigins {
    final LiveEvacuationState? st = _liveState;
    if (st == null) return const <MapEntry<String, String>>[];
    final Set<String> seen = <String>{};
    final List<MapEntry<String, String>> list = <MapEntry<String, String>>[];
    for (final EvacuationRoute rt in st.routes) {
      if (seen.add(rt.originId)) {
        list.add(MapEntry<String, String>(rt.originId, _shortOriginLabel(rt.originLabel)));
      }
    }
    return list;
  }

  String _shortOriginLabel(String raw) {
    if (raw.contains('2nd Floor')) return '2nd Floor';
    if (raw.contains('Ground Floor')) return 'Ground Lobby';
    if (raw.contains('Main Gate')) return 'Main Gate';
    if (raw.contains('North Emergency')) return 'North Gate';
    if (raw.contains('Main Academic')) return 'Main Block';
    return raw;
  }

  EvacuationRoute? get recommendedRoute {
    final LiveEvacuationState? st = _liveState;
    if (st == null || st.routes.isEmpty) return null;
    final String activeId = _selectedOriginId ?? st.routes.first.originId;
    final List<EvacuationRoute> matching =
        st.routes.where((EvacuationRoute r) => r.originId == activeId).toList();
    for (final EvacuationRoute r in matching) {
      if (r.isFloodPassable) return r;
    }
    return matching.isNotEmpty ? matching.first : st.routes.first;
  }

  @override
  void dispose() {
    _stateSub?.cancel();
    _statusSub?.cancel();
    _errSub?.cancel();
    _gnssSub?.cancel();
    super.dispose();
  }
}
