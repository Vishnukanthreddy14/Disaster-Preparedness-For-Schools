import 'package:flutter/material.dart';

import 'package:school_evac_flutter/domain/models/evacuation_models.dart';
import 'package:school_evac_flutter/ui/core/campus_map_painter.dart';
import 'package:school_evac_flutter/ui/features/evacuation/view_models/evacuation_view_model.dart';

class EvacuationView extends StatelessWidget {
  const EvacuationView({
    super.key,
    required this.viewModel,
    required this.onOpenFieldSurvey,
  });

  final EvacuationViewModel viewModel;
  final VoidCallback onOpenFieldSurvey;

  void _showConnectionSheet(BuildContext context) {
    final TextEditingController ctrl = TextEditingController(text: viewModel.hostUrl);
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: const Color(0xFF131C2E),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (BuildContext ctx) {
        return Padding(
          padding: EdgeInsets.only(
            left: 20,
            right: 20,
            top: 20,
            bottom: MediaQuery.of(ctx).viewInsets.bottom + 24,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: <Widget>[
              const Text(
                'Mac Host Connection',
                style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 6),
              const Text(
                'Receive live disaster alerts, A* safe routes & assembly updates from the host.',
                style: TextStyle(color: Color(0xFF94A3B8), fontSize: 13),
              ),
              const SizedBox(height: 14),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: <Widget>[
                  ActionChip(
                    label: const Text('Wi-Fi LAN (Mac)'),
                    onPressed: () => ctrl.text = 'http://172.22.181.248:8001',
                  ),
                  ActionChip(
                    label: const Text('USB (adb reverse)'),
                    onPressed: () => ctrl.text = 'http://127.0.0.1:8001',
                  ),
                  ActionChip(
                    label: const Text('Emulator Host'),
                    onPressed: () => ctrl.text = 'http://10.0.2.2:8001',
                  ),
                ],
              ),
              const SizedBox(height: 12),
              TextField(
                controller: ctrl,
                decoration: const InputDecoration(
                  labelText: 'Host URL',
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
              ),
              const SizedBox(height: 14),
              FilledButton(
                onPressed: () {
                  viewModel.connect(ctrl.text);
                  Navigator.pop(ctx);
                },
                child: const Text('Connect & Sync Alerts'),
              ),
            ],
          ),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: viewModel,
      builder: (BuildContext context, _) {
        final LiveEvacuationState? state = viewModel.liveState;
        final ConnectionStatus conn = viewModel.connectionStatus;
        final EvacuationRoute? route = viewModel.recommendedRoute;
        final List<MapEntry<String, String>> origins = viewModel.availableOrigins;

        final Color accentColor = switch (state?.alertLevel) {
          'EVACUATE' => const Color(0xFFEF4444),
          'WATCH' => const Color(0xFFF59E0B),
          _ => const Color(0xFF22C55E),
        };

        final String statusTitle = switch (state?.alertLevel) {
          'EVACUATE' => 'EVACUATE NOW',
          'WATCH' => 'ALERT WATCH',
          _ => 'CAMPUS SAFE',
        };

        return ListView(
          padding: const EdgeInsets.fromLTRB(20, 16, 20, 36),
          children: <Widget>[
            // 1. Minimal Top Bar
            Row(
              children: <Widget>[
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Text(
                        state?.schoolName ?? 'SchoolEvac',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        state != null
                            ? '${state.waterBodyName} · +${state.minHeightAboveWaterM} m clearance'
                            : 'Tap status pill to connect to Mac host',
                        style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
                      ),
                    ],
                  ),
                ),
                InkWell(
                  onTap: () => _showConnectionSheet(context),
                  borderRadius: BorderRadius.circular(999),
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                    decoration: BoxDecoration(
                      color: const Color(0xFF131C2E),
                      borderRadius: BorderRadius.circular(999),
                      border: Border.all(
                        color: conn == ConnectionStatus.live
                            ? const Color(0xFF22C55E)
                            : const Color(0xFF475569),
                      ),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: <Widget>[
                        Container(
                          width: 7,
                          height: 7,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: conn == ConnectionStatus.live
                                ? const Color(0xFF22C55E)
                                : (conn == ConnectionStatus.connecting
                                    ? const Color(0xFFF59E0B)
                                    : const Color(0xFFEF4444)),
                          ),
                        ),
                        const SizedBox(width: 6),
                        Text(
                          conn == ConnectionStatus.live ? 'LIVE' : 'HOST',
                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 6),
                IconButton(
                  onPressed: onOpenFieldSurvey,
                  tooltip: 'GNSS Field Survey',
                  icon: const Icon(Icons.explore_outlined, size: 21, color: Color(0xFF94A3B8)),
                ),
              ],
            ),

            if (viewModel.errorMessage != null && state == null) ...<Widget>[
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: const Color(0xFF131C2E),
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: const Color(0xFFEF4444).withValues(alpha: 0.5)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    const Text(
                      'Waiting for Mac Host Connection',
                      style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      viewModel.errorMessage!,
                      style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: <Widget>[
                        FilledButton(
                          onPressed: () => viewModel.connect(),
                          child: const Text('Retry'),
                        ),
                        const SizedBox(width: 8),
                        OutlinedButton(
                          onPressed: () => _showConnectionSheet(context),
                          child: const Text('Change Host'),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ],

            if (state != null) ...<Widget>[
              const SizedBox(height: 18),

              // 2. Clean Alert Status Hero Card
              Container(
                padding: const EdgeInsets.all(18),
                decoration: BoxDecoration(
                  color: accentColor.withValues(alpha: 0.11),
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(color: accentColor.withValues(alpha: 0.45), width: 1.2),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: <Widget>[
                        Row(
                          children: <Widget>[
                            Icon(
                              state.alertLevel == 'EVACUATE'
                                  ? Icons.warning_rounded
                                  : Icons.verified_user_rounded,
                              color: accentColor,
                              size: 20,
                            ),
                            const SizedBox(width: 8),
                            Text(
                              statusTitle,
                              style: TextStyle(
                                color: accentColor,
                                fontWeight: FontWeight.w800,
                                fontSize: 15,
                                letterSpacing: 0.4,
                              ),
                            ),
                          ],
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(
                            color: const Color(0xFF0B1120),
                            borderRadius: BorderRadius.circular(6),
                          ),
                          child: Text(
                            state.disasterType.toUpperCase(),
                            style: const TextStyle(
                              fontSize: 10,
                              fontWeight: FontWeight.w700,
                              color: Color(0xFFCBD5E1),
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Text(
                      state.alertMessage,
                      style: const TextStyle(fontSize: 14, height: 1.35, color: Colors.white),
                    ),
                  ],
                ),
              ),

              const SizedBox(height: 18),

              // 3. Recommended Safe Assembly Point & A* Metrics
              Container(
                padding: const EdgeInsets.all(18),
                decoration: BoxDecoration(
                  color: const Color(0xFF0F172A),
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(color: const Color(0x2494A3B8)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: <Widget>[
                        const Text(
                          'PROCEED TO SAFE ASSEMBLY',
                          style: TextStyle(
                            color: Color(0xFF94A3B8),
                            fontSize: 11,
                            fontWeight: FontWeight.w700,
                            letterSpacing: 0.6,
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                          decoration: BoxDecoration(
                            color: const Color(0xFF22C55E).withValues(alpha: 0.15),
                            borderRadius: BorderRadius.circular(6),
                          ),
                          child: Text(
                            '${route?.routingAlgorithm ?? "A*"} Route',
                            style: const TextStyle(
                              color: Color(0xFF4ADE80),
                              fontSize: 11,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Text(
                      route?.assemblyPointLabel ?? 'Move to Upper Floor Refuge',
                      style: const TextStyle(
                        fontSize: 20,
                        fontWeight: FontWeight.w800,
                        color: Color(0xFF4ADE80),
                      ),
                    ),
                    if (route != null) ...<Widget>[
                      const SizedBox(height: 4),
                      Text(
                        'Via ${route.exitLabel ?? "Direct Path"}',
                        style: const TextStyle(color: Color(0xFFCBD5E1), fontSize: 13),
                      ),
                      const SizedBox(height: 12),
                      Row(
                        children: <Widget>[
                          _MetricChip(label: 'Distance', value: '${route.totalDistanceM.round()} m'),
                          const SizedBox(width: 8),
                          _MetricChip(label: 'Walk Time', value: '${route.estimatedTimeSec.round()} s'),
                          const SizedBox(width: 8),
                          _MetricChip(
                            label: 'Clearance',
                            value: '+${route.assemblyHeightAboveWaterM.toStringAsFixed(1)} m',
                          ),
                        ],
                      ),
                    ],
                  ],
                ),
              ),

              const SizedBox(height: 18),

              // 4. 3D Animated Isometric Campus Map + Legend
              CampusMapWidget(
                features: state.mapFeatures,
                activeRoute: route,
                userLat: viewModel.userLat,
                userLon: viewModel.userLon,
                waterSurfaceM: state.waterSurfaceElevationMslM,
                minClearanceM: state.minHeightAboveWaterM,
                alertLevel: state.alertLevel,
                schoolId: state.schoolId,
              ),
              const SizedBox(height: 8),
              const Row(
                mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                children: <Widget>[
                  _LegendItem(color: Color(0xFF38BDF8), label: 'You'),
                  _LegendItem(color: Color(0xFF22C55E), label: 'A* Route / Safe'),
                  _LegendItem(color: Color(0xFFF59E0B), label: 'Exit'),
                  _LegendItem(color: Color(0xFFEF4444), label: 'Blocked'),
                ],
              ),

              // 5. 1-Tap Origin Selector Pills
              if (origins.isNotEmpty) ...<Widget>[
                const SizedBox(height: 16),
                const Text(
                  'YOUR LOCATION',
                  style: TextStyle(
                    color: Color(0xFF94A3B8),
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    letterSpacing: 0.6,
                  ),
                ),
                const SizedBox(height: 8),
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(
                    children: <Widget>[
                      ...origins.map((MapEntry<String, String> item) {
                        final bool selected =
                            (viewModel.selectedOriginId ?? origins.first.key) == item.key;
                        return Padding(
                          padding: const EdgeInsets.only(right: 8),
                          child: ChoiceChip(
                            label: Text(item.value),
                            selected: selected,
                            onSelected: (_) => viewModel.selectOrigin(item.key),
                            selectedColor: const Color(0xFF0284C7),
                            backgroundColor: const Color(0xFF131C2E),
                            side: const BorderSide(color: Color(0xFF1E293B)),
                          ),
                        );
                      }),
                      if (viewModel.userLat != null)
                        ActionChip(
                          avatar: const Icon(Icons.my_location, size: 16),
                          label: const Text('GPS Auto'),
                          onPressed: viewModel.autoSelectNearestOriginFromGps,
                        ),
                    ],
                  ),
                ),
              ],

              const SizedBox(height: 20),

              // 6. Exits & Assembly Points Summary
              Container(
                padding: const EdgeInsets.all(18),
                decoration: BoxDecoration(
                  color: const Color(0xFF0F172A),
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(color: const Color(0x2494A3B8)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    const Text(
                      'EXITS & ASSEMBLY POINTS',
                      style: TextStyle(
                        color: Color(0xFF94A3B8),
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                        letterSpacing: 0.6,
                      ),
                    ),
                    const SizedBox(height: 10),
                    ...state.assemblyPoints.map(
                      (AssemblyPointInfo ap) => Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: <Widget>[
                            Icon(
                              ap.floodRisk == 'CRITICAL' ? Icons.flag_rounded : Icons.verified_user_rounded,
                              size: 18,
                              color: ap.floodRisk == 'CRITICAL'
                                  ? const Color(0xFFEF4444)
                                  : const Color(0xFF22C55E),
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: <Widget>[
                                  Text(
                                    ap.label,
                                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                                  ),
                                  Text(
                                    '+${ap.heightAboveWaterM.toStringAsFixed(2)} m above water · ${ap.capacityStudents} cap',
                                    style: const TextStyle(fontSize: 11, color: Color(0xFF94A3B8)),
                                  ),
                                ],
                              ),
                            ),
                            _StatusPill(
                              text: ap.floodRisk == 'SAFE' ? 'VERIFIED SAFE' : ap.floodRisk,
                              color: ap.floodRisk == 'SAFE'
                                  ? const Color(0xFF22C55E)
                                  : (ap.floodRisk == 'CAUTION'
                                      ? const Color(0xFFF59E0B)
                                      : const Color(0xFFEF4444)),
                            ),
                          ],
                        ),
                      ),
                    ),
                    const Divider(color: Color(0xFF1E293B)),
                    ...state.exits.map(
                      (ExitInfo ex) => Padding(
                        padding: const EdgeInsets.only(top: 6),
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: <Widget>[
                            Text(ex.label, style: const TextStyle(fontSize: 13, color: Color(0xFFCBD5E1))),
                            _StatusPill(
                              text: ex.isPassable ? 'OPEN' : 'BLOCKED',
                              color: ex.isPassable ? const Color(0xFF22C55E) : const Color(0xFFEF4444),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ),

              const SizedBox(height: 18),

              // 7. Key Precautions
              Container(
                padding: const EdgeInsets.all(18),
                decoration: BoxDecoration(
                  color: const Color(0xFF0F172A),
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(color: const Color(0x2494A3B8)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    const Text(
                      'SAFETY PRECAUTIONS',
                      style: TextStyle(
                        color: Color(0xFF94A3B8),
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                        letterSpacing: 0.6,
                      ),
                    ),
                    const SizedBox(height: 8),
                    ...state.precautions.map(
                      (String p) => Padding(
                        padding: const EdgeInsets.only(bottom: 6),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            const Text('• ', style: TextStyle(color: Color(0xFF22C55E), fontWeight: FontWeight.bold)),
                            Expanded(
                              child: Text(p, style: const TextStyle(fontSize: 13, color: Color(0xFFE2E8F0))),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ],
        );
      },
    );
  }
}

class _MetricChip extends StatelessWidget {
  const _MetricChip({required this.label, required this.value});
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 10),
        decoration: BoxDecoration(
          color: const Color(0xFF0B1120),
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: const Color(0xFF1E293B)),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            Text(label, style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 10)),
            const SizedBox(height: 2),
            Text(value, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
          ],
        ),
      ),
    );
  }
}

class _LegendItem extends StatelessWidget {
  const _LegendItem({required this.color, required this.label});
  final Color color;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: <Widget>[
        Container(
          width: 8,
          height: 8,
          decoration: BoxDecoration(color: color, shape: BoxShape.circle),
        ),
        const SizedBox(width: 5),
        Text(label, style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 11)),
      ],
    );
  }
}

class _StatusPill extends StatelessWidget {
  const _StatusPill({required this.text, required this.color});
  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.15),
        borderRadius: BorderRadius.circular(6),
      ),
      child: Text(
        text,
        style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w700),
      ),
    );
  }
}
