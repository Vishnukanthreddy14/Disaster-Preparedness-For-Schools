import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data' show BytesBuilder;

import '../../domain/models/evacuation_models.dart';

class HostApiService {
  final HttpClient _httpClient = HttpClient()
    ..connectionTimeout = const Duration(seconds: 8);

  File get _cacheFile =>
      File('${Directory.systemTemp.path}${Platform.pathSeparator}schoolevac_last_state.json');

  void _saveCache(String rawJson) {
    try {
      _cacheFile.writeAsStringSync(rawJson);
    } catch (_) {}
  }

  void _loadCacheIfAvailable() {
    try {
      if (_cacheFile.existsSync()) {
        final String cached = _cacheFile.readAsStringSync();
        if (cached.isNotEmpty) {
          _stateController.add(EvacuationJsonParser.parseLiveState(cached));
        }
      }
    } catch (_) {}
  }

  WebSocket? _socket;
  StreamSubscription<dynamic>? _wsSub;
  bool _stayConnected = false;
  String _baseUrl = 'http://10.0.2.2:8001';

  final StreamController<LiveEvacuationState?> _stateController =
      StreamController<LiveEvacuationState?>.broadcast();
  final StreamController<ConnectionStatus> _statusController =
      StreamController<ConnectionStatus>.broadcast();
  final StreamController<String?> _errorController =
      StreamController<String?>.broadcast();

  Stream<LiveEvacuationState?> get stateStream => _stateController.stream;
  Stream<ConnectionStatus> get statusStream => _statusController.stream;
  Stream<String?> get errorStream => _errorController.stream;

  String normalizeBaseUrl(String raw) {
    final trimmed = raw.trim().replaceAll(RegExp(r'/+$'), '');
    if (trimmed.startsWith('http://') || trimmed.startsWith('https://')) {
      return trimmed;
    }
    return 'http://$trimmed';
  }

  Future<void> connect(String hostAddress) async {
    _baseUrl = normalizeBaseUrl(hostAddress);
    _stayConnected = true;
    _errorController.add(null);
    await fetchLiveState();
    await _openWebSocket();
  }

  Future<void> disconnect() async {
    _stayConnected = false;
    await _wsSub?.cancel();
    _wsSub = null;
    await _socket?.close();
    _socket = null;
    _statusController.add(ConnectionStatus.disconnected);
  }

  Future<void> fetchLiveState() async {
    _statusController.add(ConnectionStatus.connecting);
    try {
      final Uri uri = Uri.parse('$_baseUrl/api/v1/live/state');
      final HttpClientRequest req = await _httpClient.getUrl(uri);
      final HttpClientResponse resp = await req.close();
      final String body = await resp.transform(utf8.decoder).join();
      if (resp.statusCode != 200) {
        _errorController.add('HTTP ${resp.statusCode} from $_baseUrl');
        _statusController.add(ConnectionStatus.error);
        return;
      }
      _stateController.add(EvacuationJsonParser.parseLiveState(body));
      _saveCache(body);
      _errorController.add(null);
    } catch (e) {
      _loadCacheIfAvailable();
      _errorController.add('Cannot reach $_baseUrl ($e)');
      _statusController.add(ConnectionStatus.error);
    }
  }

  Future<void> _openWebSocket() async {
    await _wsSub?.cancel();
    await _socket?.close();

    final String wsUrl = _baseUrl
        .replaceFirst('https://', 'wss://')
        .replaceFirst('http://', 'ws://');

    try {
      final WebSocket ws = await WebSocket.connect('$wsUrl/ws/alerts');
      ws.pingInterval = const Duration(seconds: 20);
      _socket = ws;
      _statusController.add(ConnectionStatus.live);
      _errorController.add(null);

      _wsSub = ws.listen(
        (dynamic data) {
          if (data is String) {
            try {
              _stateController.add(EvacuationJsonParser.parseLiveState(data));
              _saveCache(data);
              _statusController.add(ConnectionStatus.live);
            } catch (e) {
              _errorController.add('Parse error: $e');
            }
          }
        },
        onError: (Object err) {
          _statusController.add(ConnectionStatus.error);
          _errorController.add('WebSocket error: $err');
          _scheduleReconnect();
        },
        onDone: () {
          if (_stayConnected) {
            _statusController.add(ConnectionStatus.connecting);
            _scheduleReconnect();
          }
        },
        cancelOnError: true,
      );
    } catch (e) {
      _statusController.add(ConnectionStatus.error);
      _errorController.add('WebSocket failed: $e');
      _scheduleReconnect();
    }
  }

  void _scheduleReconnect() {
    if (!_stayConnected) return;
    Future<void>.delayed(const Duration(seconds: 3), () async {
      if (_stayConnected) {
        await fetchLiveState();
        await _openWebSocket();
      }
    });
  }

  Future<String> uploadGnssWalkFile(File file, {String? schoolId}) async {
    final String boundary = '----SchoolEvacBoundary${DateTime.now().millisecondsSinceEpoch}';
    final Uri uri = Uri.parse('$_baseUrl/api/v1/campus/process-upload');
    final HttpClientRequest req = await _httpClient.postUrl(uri);
    req.headers.set(HttpHeaders.contentTypeHeader, 'multipart/form-data; boundary=$boundary');

    final BytesBuilder builder = BytesBuilder();
    if (schoolId != null && schoolId.isNotEmpty) {
      builder.add(utf8.encode(
        '--$boundary\r\n'
        'Content-Disposition: form-data; name="school_id"\r\n\r\n'
        '$schoolId\r\n',
      ));
    }

    final String filename = file.path.split(Platform.pathSeparator).last;
    final List<int> fileBytes = await file.readAsBytes();
    builder.add(utf8.encode(
      '--$boundary\r\n'
      'Content-Disposition: form-data; name="rover_file"; filename="$filename"\r\n'
      'Content-Type: text/plain\r\n\r\n',
    ));
    builder.add(fileBytes);
    builder.add(utf8.encode('\r\n--$boundary--\r\n'));

    req.add(builder.takeBytes());
    final HttpClientResponse resp = await req.close();
    final String body = await resp.transform(utf8.decoder).join();
    if (resp.statusCode >= 200 && resp.statusCode < 300) {
      await fetchLiveState();
      return 'Uploaded & post-processed via Host SoI CORS!';
    }
    throw HttpException('Upload failed (${resp.statusCode}): $body');
  }

  void dispose() {
    _stayConnected = false;
    _wsSub?.cancel();
    _socket?.close();
    _stateController.close();
    _statusController.close();
    _errorController.close();
    _httpClient.close();
  }
}
