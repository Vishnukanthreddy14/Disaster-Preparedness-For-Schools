import 'package:flutter/material.dart';

import 'data/repositories/evacuation_repository.dart';
import 'data/services/gnss_platform_service.dart';
import 'data/services/host_api_service.dart';
import 'ui/features/evacuation/view_models/evacuation_view_model.dart';
import 'ui/features/evacuation/views/evacuation_view.dart';
import 'ui/features/gnss_walk/view_models/gnss_walk_view_model.dart';
import 'ui/features/gnss_walk/views/gnss_walk_view.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const SchoolEvacApp());
}

class SchoolEvacApp extends StatefulWidget {
  const SchoolEvacApp({
    super.key,
    this.autoConnect = true,
  });

  final bool autoConnect;

  @override
  State<SchoolEvacApp> createState() => _SchoolEvacAppState();
}

class _SchoolEvacAppState extends State<SchoolEvacApp> {
  late final HostApiService _apiService;
  late final EvacuationRepository _repository;
  late final GnssPlatformService _gnssService;
  late final EvacuationViewModel _evacuationVm;
  late final GnssWalkViewModel _gnssWalkVm;
  bool _showFieldSurvey = false;

  @override
  void initState() {
    super.initState();
    _apiService = HostApiService();
    _repository = EvacuationRepository(apiService: _apiService);
    _gnssService = GnssPlatformService();
    _evacuationVm = EvacuationViewModel(
      repository: _repository,
      gnssService: _gnssService,
    );
    _gnssWalkVm = GnssWalkViewModel(
      gnssService: _gnssService,
      repository: _repository,
    );
    if (widget.autoConnect) {
      _evacuationVm.connect();
    }
  }

  @override
  void dispose() {
    _evacuationVm.dispose();
    _gnssWalkVm.dispose();
    _gnssService.dispose();
    _repository.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'SchoolEvac (CORS GNSS)',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        brightness: Brightness.dark,
        colorSchemeSeed: const Color(0xFF0284C7),
        scaffoldBackgroundColor: const Color(0xFF0B1120),
        cardTheme: const CardThemeData(
          color: Color(0xFF131C2E),
          elevation: 0,
        ),
      ),
      home: Scaffold(
        appBar: _showFieldSurvey
            ? AppBar(
                backgroundColor: const Color(0xFF0B1120),
                title: const Text('GNSS Field Survey', style: TextStyle(fontSize: 16)),
                leading: IconButton(
                  icon: const Icon(Icons.arrow_back),
                  onPressed: () => setState(() => _showFieldSurvey = false),
                ),
              )
            : null,
        body: SafeArea(
          child: _showFieldSurvey
              ? GnssWalkView(viewModel: _gnssWalkVm)
              : EvacuationView(
                  viewModel: _evacuationVm,
                  onOpenFieldSurvey: () => setState(() => _showFieldSurvey = true),
                ),
        ),
      ),
    );
  }
}
