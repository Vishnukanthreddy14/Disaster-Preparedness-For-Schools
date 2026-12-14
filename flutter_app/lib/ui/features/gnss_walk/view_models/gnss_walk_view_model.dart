import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';

import 'package:school_evac_flutter/data/repositories/evacuation_repository.dart';
import 'package:school_evac_flutter/data/services/gnss_platform_service.dart';
import 'package:school_evac_flutter/domain/models/evacuation_models.dart';

class GnssWalkViewModel extends ChangeNotifier {
  GnssWalkViewModel({
    required GnssPlatformService gnssService,
    required EvacuationRepository repository,
  })  : _gnssService = gnssService,
        _repository = repository {
    _status = _gnssService.currentStatus;
    _gnssSub = _gnssService.statusStream.listen((GnssWalkStatus s) {
      _status = s;
      notifyListeners();
    });
    _stateSub = _repository.liveStateStream.listen((LiveEvacuationState? st) {
      _activeSchoolId = st?.schoolId;
    });
  }

  final GnssPlatformService _gnssService;
  final EvacuationRepository _repository;

  StreamSubscription<GnssWalkStatus>? _gnssSub;
  StreamSubscription<LiveEvacuationState?>? _stateSub;

  late GnssWalkStatus _status;
  GnssWalkStatus get status => _status;

  String? _activeSchoolId;
  String? _message;
  String? get message => _message;

  bool _isUploading = false;
  bool get isUploading => _isUploading;

  Future<void> startWalk() async {
    try {
      final String? path = await _gnssService.startLogging();
      _message = path != null ? 'Logging started: $path' : 'Logging started';
    } catch (e) {
      _message = 'Could not start logging: $e';
    }
    notifyListeners();
  }

  Future<void> tagWaypoint(String role, String label) async {
    try {
      await _gnssService.tagWaypoint(role: role, label: label);
      _message = 'Tagged $label';
    } catch (e) {
      _message = 'Tag failed: $e';
    }
    notifyListeners();
  }

  Future<void> stopWalk() async {
    try {
      final String? path = await _gnssService.stopLogging();
      _message = path != null ? 'Saved walk log: $path' : 'Logging stopped';
    } catch (e) {
      _message = 'Stop failed: $e';
    }
    notifyListeners();
  }

  Future<void> uploadWalkToHost() async {
    final String? path = _status.logFilePath;
    if (path == null || !File(path).existsSync()) {
      _message = 'Record and save a walk log first.';
      notifyListeners();
      return;
    }

    _isUploading = true;
    _message = 'Uploading to Host SoI CORS PPK backend...';
    notifyListeners();

    try {
      _message = await _repository.uploadWalkFile(File(path), schoolId: _activeSchoolId);
    } catch (e) {
      _message = 'Upload failed: $e';
    } finally {
      _isUploading = false;
      notifyListeners();
    }
  }

  @override
  void dispose() {
    _gnssSub?.cancel();
    _stateSub?.cancel();
    super.dispose();
  }
}
