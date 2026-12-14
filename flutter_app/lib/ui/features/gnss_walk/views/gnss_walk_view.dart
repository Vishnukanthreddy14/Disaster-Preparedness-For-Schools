import 'package:flutter/material.dart';

import 'package:school_evac_flutter/domain/models/evacuation_models.dart';
import 'package:school_evac_flutter/ui/features/gnss_walk/view_models/gnss_walk_view_model.dart';

class GnssWalkView extends StatelessWidget {
  const GnssWalkView({super.key, required this.viewModel});

  final GnssWalkViewModel viewModel;

  static const List<MapEntry<String, String>> _waypointRoles = <MapEntry<String, String>>[
    MapEntry<String, String>('perimeter', 'Campus Perimeter Corner'),
    MapEntry<String, String>('building_corner', 'Building Corner'),
    MapEntry<String, String>('building_roof', 'Building Roof / Top Floor'),
    MapEntry<String, String>('exit', 'Exit Gate'),
    MapEntry<String, String>('assembly_point', 'Safe Assembly Point'),
    MapEntry<String, String>('water_surface', 'Nearest Water Surface Edge'),
  ];

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: viewModel,
      builder: (BuildContext context, _) {
        final GnssWalkStatus st = viewModel.status;
        return ListView(
          padding: const EdgeInsets.all(14),
          children: <Widget>[
            Card(
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    const Text(
                      'FIELD GNSS SURVEY WALK (iOS & ANDROID)',
                      style: TextStyle(
                        color: Color(0xFF38BDF8),
                        fontWeight: FontWeight.bold,
                        fontSize: 12,
                      ),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      st.platformInfo,
                      style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'Status: ${st.isLogging ? 'LOGGING' : 'IDLE'} · '
                      'Sats: ${st.visibleSatellites} (L5: ${st.dualFreqL5Count}) · '
                      'Raw Rows: ${st.rawMeasurementsCount} · Tagged: ${st.taggedWaypointsCount}',
                      style: const TextStyle(fontSize: 13),
                    ),
                    if (st.lastLat != null && st.lastLon != null) ...<Widget>[
                      const SizedBox(height: 4),
                      Text(
                        'GPS Fix: ${st.lastLat!.toStringAsFixed(6)}, ${st.lastLon!.toStringAsFixed(6)} '
                        '| Alt: ${(st.lastAltM ?? 0).toStringAsFixed(2)} m',
                        style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
                      ),
                    ],
                    const SizedBox(height: 12),
                    Row(
                      children: <Widget>[
                        Expanded(
                          child: FilledButton(
                            onPressed: st.isLogging ? null : viewModel.startWalk,
                            style: FilledButton.styleFrom(backgroundColor: const Color(0xFF16A34A)),
                            child: const Text('Start Walk Log'),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: FilledButton(
                            onPressed: st.isLogging ? viewModel.stopWalk : null,
                            style: FilledButton.styleFrom(backgroundColor: const Color(0xFFDC2626)),
                            child: const Text('Stop & Save'),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 10),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: <Widget>[
                    const Text(
                      'TAG CURRENT EVACUATION WAYPOINT',
                      style: TextStyle(
                        color: Color(0xFF38BDF8),
                        fontWeight: FontWeight.bold,
                        fontSize: 12,
                      ),
                    ),
                    const SizedBox(height: 8),
                    ..._waypointRoles.map(
                      (MapEntry<String, String> entry) => Padding(
                        padding: const EdgeInsets.only(bottom: 6),
                        child: OutlinedButton(
                          onPressed: (st.isLogging && st.lastLat != null)
                              ? () => viewModel.tagWaypoint(entry.key, entry.value)
                              : null,
                          child: Text('Tag: ${entry.value}'),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 10),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: <Widget>[
                    const Text(
                      'SYNC WALK TO HOST CORS BACKEND',
                      style: TextStyle(
                        color: Color(0xFF38BDF8),
                        fontWeight: FontWeight.bold,
                        fontSize: 12,
                      ),
                    ),
                    const SizedBox(height: 8),
                    FilledButton(
                      onPressed: (!st.isLogging && !viewModel.isUploading && st.logFilePath != null)
                          ? viewModel.uploadWalkToHost
                          : null,
                      child: const Text('Upload to Host & Recompute Safe Routes'),
                    ),
                    if (viewModel.message != null) ...<Widget>[
                      const SizedBox(height: 8),
                      Text(
                        viewModel.message!,
                        style: const TextStyle(color: Color(0xFFCBD5E1), fontSize: 12),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ],
        );
      },
    );
  }
}
