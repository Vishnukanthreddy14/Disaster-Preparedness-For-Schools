import 'dart:io';

import '../../domain/models/evacuation_models.dart';
import '../services/host_api_service.dart';

class EvacuationRepository {
  EvacuationRepository({required HostApiService apiService})
      : _apiService = apiService;

  final HostApiService _apiService;

  Stream<LiveEvacuationState?> get liveStateStream => _apiService.stateStream;
  Stream<ConnectionStatus> get connectionStatusStream => _apiService.statusStream;
  Stream<String?> get errorStream => _apiService.errorStream;

  Future<void> connectToHost(String hostUrl) => _apiService.connect(hostUrl);

  Future<void> disconnect() => _apiService.disconnect();

  Future<String> uploadWalkFile(File file, {String? schoolId}) =>
      _apiService.uploadGnssWalkFile(file, schoolId: schoolId);

  void dispose() => _apiService.dispose();
}
