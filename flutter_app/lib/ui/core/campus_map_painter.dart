import 'dart:math' as math;

import 'package:flutter/material.dart';

import 'package:school_evac_flutter/domain/models/evacuation_models.dart';

class CampusMapWidget extends StatefulWidget {
  const CampusMapWidget({
    super.key,
    required this.features,
    required this.activeRoute,
    this.userLat,
    this.userLon,
    this.waterSurfaceM = 138.4,
    this.minClearanceM = 2.0,
    this.alertLevel = 'NORMAL',
    this.schoolId = 'lakh_lps_gola',
  });

  final List<CampusMapFeature> features;
  final EvacuationRoute? activeRoute;
  final double? userLat;
  final double? userLon;
  final double waterSurfaceM;
  final double minClearanceM;
  final String alertLevel;
  final String schoolId;

  @override
  State<CampusMapWidget> createState() => _CampusMapWidgetState();
}

class _CampusMapWidgetState extends State<CampusMapWidget>
    with SingleTickerProviderStateMixin {
  late final AnimationController _animController;

  bool _is3D = true;
  double _yaw = -0.58;
  double _pitch = 0.92;
  double _zoom = 1.0;
  double _baseZoom = 1.0;

  @override
  void initState() {
    super.initState();
    _animController = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 4),
    )..repeat();
  }

  @override
  void dispose() {
    _animController.dispose();
    super.dispose();
  }

  void _resetView() {
    setState(() {
      _is3D = true;
      _yaw = -0.58;
      _pitch = 0.92;
      _zoom = 1.0;
    });
  }

  void _toggleMode() {
    setState(() {
      _is3D = !_is3D;
      if (_is3D) {
        _yaw = -0.58;
        _pitch = 0.92;
      } else {
        _yaw = 0.0;
        _pitch = 0.0;
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final Color waterBadgeColor = widget.minClearanceM < 0.5
        ? const Color(0xFFEF4444)
        : (widget.minClearanceM < 1.5
            ? const Color(0xFFF59E0B)
            : const Color(0xFF38BDF8));

    return Container(
      height: 365,
      width: double.infinity,
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: <Color>[Color(0xFF091324), Color(0xFF102234)],
        ),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(
          color: widget.alertLevel == 'EVACUATE'
              ? const Color(0xFFEF4444).withValues(alpha: 0.55)
              : const Color(0x2494A3B8),
          width: 1.2,
        ),
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(19),
        child: Stack(
          children: <Widget>[
            GestureDetector(
              onScaleStart: (_) {
                _baseZoom = _zoom;
              },
              onScaleUpdate: (ScaleUpdateDetails details) {
                setState(() {
                  if ((details.scale - 1.0).abs() > 0.02) {
                    _zoom = (_baseZoom * details.scale).clamp(0.65, 2.4);
                  }
                  if (details.pointerCount == 1 && _is3D) {
                    _yaw += details.focalPointDelta.dx * 0.01;
                    _pitch = (_pitch + details.focalPointDelta.dy * 0.008)
                        .clamp(0.15, 1.28);
                  }
                });
              },
              child: AnimatedBuilder(
                animation: _animController,
                builder: (BuildContext context, _) {
                  return CustomPaint(
                    size: Size.infinite,
                    painter: _CampusMap3DPainter(
                      features: widget.features,
                      activeRoute: widget.activeRoute,
                      userLat: widget.userLat,
                      userLon: widget.userLon,
                      waterSurfaceM: widget.waterSurfaceM,
                      minClearanceM: widget.minClearanceM,
                      alertLevel: widget.alertLevel,
                      schoolId: widget.schoolId,
                      yaw: _is3D ? _yaw : 0.0,
                      pitch: _is3D ? _pitch : 0.0,
                      zoom: _zoom,
                      phase: _animController.value,
                    ),
                  );
                },
              ),
            ),
            Positioned(
              top: 10,
              left: 10,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: const Color(0xCC0F172A),
                  borderRadius: BorderRadius.circular(999),
                  border: Border.all(color: waterBadgeColor.withValues(alpha: 0.45)),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: <Widget>[
                    Icon(Icons.water, size: 13, color: waterBadgeColor),
                    const SizedBox(width: 5),
                    Text(
                      '${widget.waterSurfaceM.toStringAsFixed(1)}m MSL · +${widget.minClearanceM.toStringAsFixed(1)}m',
                      style: TextStyle(
                        color: waterBadgeColor,
                        fontSize: 10,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ],
                ),
              ),
            ),
            Positioned(
              top: 10,
              right: 10,
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: <Widget>[
                  _MapHudButton(
                    label: _is3D ? '3D' : '2D',
                    icon: _is3D ? Icons.view_in_ar : Icons.map_outlined,
                    onTap: _toggleMode,
                  ),
                  const SizedBox(width: 6),
                  _MapHudButton(
                    icon: Icons.center_focus_strong,
                    onTap: _resetView,
                  ),
                ],
              ),
            ),
            Positioned(
              bottom: 8,
              left: 12,
              child: Text(
                _is3D ? 'Drag to orbit 3D · Pinch to zoom' : '2D Top-Down · Pinch to zoom',
                style: TextStyle(
                  color: const Color(0xFFCBD5E1).withValues(alpha: 0.8),
                  fontSize: 10,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _MapHudButton extends StatelessWidget {
  const _MapHudButton({
    this.label,
    required this.icon,
    required this.onTap,
  });

  final String? label;
  final IconData icon;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(999),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
        decoration: BoxDecoration(
          color: const Color(0xCC0F172A),
          borderRadius: BorderRadius.circular(999),
          border: Border.all(color: const Color(0xFF334155)),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: <Widget>[
            Icon(icon, size: 13, color: const Color(0xFF38BDF8)),
            if (label != null) ...<Widget>[
              const SizedBox(width: 4),
              Text(
                label!,
                style: const TextStyle(
                  color: Color(0xFFF8FAFC),
                  fontSize: 10,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _Vec3 {
  const _Vec3(this.x, this.y, this.z);
  final double x;
  final double y;
  final double z;
}

_Vec3 _lerp3(_Vec3 a, _Vec3 b, double t) => _Vec3(
      a.x + (b.x - a.x) * t,
      a.y + (b.y - a.y) * t,
      a.z + (b.z - a.z) * t,
    );

class _CampusMap3DPainter extends CustomPainter {
  const _CampusMap3DPainter({
    required this.features,
    required this.activeRoute,
    this.userLat,
    this.userLon,
    required this.waterSurfaceM,
    required this.minClearanceM,
    required this.alertLevel,
    required this.schoolId,
    required this.yaw,
    required this.pitch,
    required this.zoom,
    required this.phase,
  });

  final List<CampusMapFeature> features;
  final EvacuationRoute? activeRoute;
  final double? userLat;
  final double? userLon;
  final double waterSurfaceM;
  final double minClearanceM;
  final String alertLevel;
  final String schoolId;
  final double yaw;
  final double pitch;
  final double zoom;
  final double phase;

  void _drawTag(
    Canvas canvas,
    List<Rect> placedBoxes,
    Offset anchor,
    String text, {
    Color bgColor = const Color(0xE60F172A),
    Color textColor = const Color(0xFFF8FAFC),
    Color borderColor = const Color(0x5994A3B8),
    Offset offset = const Offset(0, -18),
  }) {
    final TextPainter tp = TextPainter(
      text: TextSpan(
        text: text,
        style: TextStyle(
          color: textColor,
          fontSize: 10,
          fontWeight: FontWeight.w700,
          letterSpacing: 0.3,
        ),
      ),
      textDirection: TextDirection.ltr,
    )..layout();

    final double pw = tp.width + 14;
    final double ph = tp.height + 8;
    double bx = anchor.dx + offset.dx - pw / 2;
    double by = anchor.dy + offset.dy - ph / 2;

    for (int attempt = 0; attempt < 5; attempt++) {
      final Rect candidate = Rect.fromLTWH(bx - 3, by - 3, pw + 6, ph + 6);
      final bool overlaps = placedBoxes.any((Rect r) => r.overlaps(candidate));
      if (!overlaps) break;
      by -= (ph + 5);
    }

    final Rect rect = Rect.fromLTWH(bx, by, pw, ph);
    placedBoxes.add(rect);
    final RRect pill = RRect.fromRectAndRadius(rect, const Radius.circular(7));
    canvas.drawRRect(pill, Paint()..color = bgColor);
    canvas.drawRRect(
      pill,
      Paint()
        ..color = borderColor
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.0,
    );
    tp.paint(canvas, Offset(bx + 7, by + 4));
  }

  void _drawArrowHead(Canvas canvas, Offset from, Offset to, Color color) {
    final double dx = to.dx - from.dx;
    final double dy = to.dy - from.dy;
    final double len = math.sqrt(dx * dx + dy * dy);
    if (len < 18) return;

    final Offset mid = Offset(from.dx + dx * 0.55, from.dy + dy * 0.55);
    final double angle = math.atan2(dy, dx);
    const double arrowLen = 9.0;
    const double spread = 0.5;

    final Path arrow = Path()
      ..moveTo(mid.dx, mid.dy)
      ..lineTo(
        mid.dx - arrowLen * math.cos(angle - spread),
        mid.dy - arrowLen * math.sin(angle - spread),
      )
      ..moveTo(mid.dx, mid.dy)
      ..lineTo(
        mid.dx - arrowLen * math.cos(angle + spread),
        mid.dy - arrowLen * math.sin(angle + spread),
      );

    canvas.drawPath(
      arrow,
      Paint()
        ..color = color
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.6
        ..strokeCap = StrokeCap.round,
    );
  }

  @override
  void paint(Canvas canvas, Size size) {
    final List<GeoPoint3D> allPoints = <GeoPoint3D>[];
    for (final CampusMapFeature f in features) {
      if (f.pointCoord != null) allPoints.add(f.pointCoord!);
      allPoints.addAll(f.ringCoords);
    }
    if (allPoints.isEmpty) return;

    double minLon = double.infinity;
    double maxLon = -double.infinity;
    double minLat = double.infinity;
    double maxLat = -double.infinity;
    double minElev = double.infinity;

    for (final GeoPoint3D p in allPoints) {
      minLon = math.min(minLon, p.lon);
      maxLon = math.max(maxLon, p.lon);
      minLat = math.min(minLat, p.lat);
      maxLat = math.max(maxLat, p.lat);
      if (p.elevM > 10) {
        minElev = math.min(minElev, p.elevM);
      }
    }
    if (!minElev.isFinite) minElev = waterSurfaceM;

    final double centerLon = (minLon + maxLon) * 0.5;
    final double centerLat = (minLat + maxLat) * 0.5;
    final double cosLat = math.cos(centerLat * math.pi / 180.0);

    final double spanLon = math.max(1e-6, (maxLon - minLon) * cosLat);
    final double spanLat = math.max(1e-6, maxLat - minLat);
    final double maxSpan = math.max(spanLon, spanLat);

    final List<Rect> placedBoxes = <Rect>[];
    final double baseScale = math.min(size.width, size.height) * 0.33 * zoom;
    final Offset center = Offset(size.width * 0.5, size.height * 0.56);

    final double cosY = math.cos(yaw);
    final double sinY = math.sin(yaw);
    final double cosP = math.cos(pitch);
    final double sinP = math.sin(pitch);
    final bool is3D = pitch > 0.05;

    _Vec3 toNorm(double lon, double lat, double elevM) {
      final double nx = ((lon - centerLon) * cosLat) / maxSpan * 2.0;
      final double ny = (lat - centerLat) / maxSpan * 2.0;
      final double nz = ((elevM - minElev) / 13.0).clamp(-0.18, 0.8);
      return _Vec3(nx, ny, nz);
    }

    Offset project(_Vec3 v) {
      final double rx = v.x * cosY - v.y * sinY;
      final double ry = v.x * sinY + v.y * cosY;
      return Offset(
        center.dx + rx * baseScale,
        center.dy - (ry * cosP + v.z * sinP) * baseScale,
      );
    }

    double depthOf(_Vec3 v) {
      final double ry = v.x * sinY + v.y * cosY;
      return ry * sinP - v.z * cosP;
    }

    void drawPoly(List<_Vec3> verts, Color? fill, Color? stroke, {double lw = 1.2}) {
      final Path p = Path();
      for (int i = 0; i < verts.length; i++) {
        final Offset o = project(verts[i]);
        if (i == 0) {
          p.moveTo(o.dx, o.dy);
        } else {
          p.lineTo(o.dx, o.dy);
        }
      }
      p.close();
      if (fill != null) canvas.drawPath(p, Paint()..color = fill);
      if (stroke != null) {
        canvas.drawPath(
          p,
          Paint()
            ..color = stroke
            ..style = PaintingStyle.stroke
            ..strokeWidth = lw,
        );
      }
    }

    // 1. Natural Terrain Base, River Channel & Approach Road
    drawPoly(
      const <_Vec3>[
        _Vec3(-1.55, -1.55, -0.06),
        _Vec3(1.55, -1.55, -0.06),
        _Vec3(1.55, 1.55, -0.06),
        _Vec3(-1.55, 1.55, -0.06),
      ],
      const Color(0xFF1E352F),
      const Color(0xFF28473F),
      lw: 1.4,
    );
    // Low-lying river/canal channel
    drawPoly(
      const <_Vec3>[
        _Vec3(-1.55, -1.55, -0.12),
        _Vec3(1.55, -1.55, -0.12),
        _Vec3(1.55, -1.02, -0.06),
        _Vec3(-1.55, -1.02, -0.06),
      ],
      const Color(0xFF162C3A),
      null,
    );
    // Approach road
    drawPoly(
      const <_Vec3>[
        _Vec3(-1.55, -0.98, -0.03),
        _Vec3(1.55, -0.98, -0.03),
        _Vec3(1.55, -0.78, -0.03),
        _Vec3(-1.55, -0.78, -0.03),
      ],
      const Color(0xFF334155),
      const Color(0xFF475569),
      lw: 1.0,
    );

    // 2. Campus Courtyard Lawn & Boundary Wall
    final List<CampusMapFeature> buildings = <CampusMapFeature>[];
    for (final CampusMapFeature f in features) {
      if (f.geometryType != 'Polygon' || f.ringCoords.length < 3) continue;
      if (f.featureType == 'campus_perimeter') {
        final List<_Vec3> lawn = f.ringCoords
            .map((GeoPoint3D p) => toNorm(p.lon, p.lat, p.elevM))
            .map((_Vec3 v) => _Vec3(v.x, v.y, math.max(0.0, v.z)))
            .toList();
        drawPoly(lawn, const Color(0xFF2B5839), const Color(0xFF4A7C59), lw: 2.0);
        if (is3D) {
          for (int i = 0; i < lawn.length - 1; i++) {
            final _Vec3 a = lawn[i];
            final _Vec3 b = lawn[i + 1];
            drawPoly(
              <_Vec3>[
                _Vec3(a.x, a.y, a.z - 0.04),
                _Vec3(b.x, b.y, b.z - 0.04),
                _Vec3(b.x, b.y, b.z + 0.03),
                _Vec3(a.x, a.y, a.z + 0.03),
              ],
              const Color(0x7394A3B8),
              const Color(0x66CBD5E1),
              lw: 0.9,
            );
          }
        }
      } else if (f.featureType == 'building') {
        buildings.add(f);
      }
    }

    // 3. Bounded Flood Water Slab (river channel normally, expands when rising)
    final double waterZ = ((waterSurfaceM - minElev) / 13.0).clamp(-0.11, 0.55);
    final bool isFlooding = minClearanceM < 1.5 || alertLevel == 'EVACUATE';
    final double waterNorth = isFlooding ? 1.45 : -0.98;
    final Color waterFill = alertLevel == 'EVACUATE'
        ? const Color(0xFF0EA5E9).withValues(alpha: 0.34)
        : (isFlooding
            ? const Color(0xFF0284C7).withValues(alpha: 0.24)
            : const Color(0xFF0EA5E9).withValues(alpha: 0.26));

    drawPoly(
      <_Vec3>[
        _Vec3(-1.45, -1.45, waterZ),
        _Vec3(1.45, -1.45, waterZ),
        _Vec3(1.45, waterNorth, waterZ),
        _Vec3(-1.45, waterNorth, waterZ),
      ],
      waterFill,
      const Color(0xFF7DD3FC).withValues(alpha: 0.55),
      lw: 1.4,
    );

    final int waveMax = isFlooding ? 3 : -2;
    for (int r = -3; r <= waveMax; r++) {
      final double waveOffset = math.sin(phase * 2 * math.pi + r * 1.3) * 0.05;
      final double yPos = r * 0.36 + waveOffset;
      if (yPos > waterNorth - 0.05) continue;
      canvas.drawLine(
        project(_Vec3(-1.32, yPos, waterZ + 0.005)),
        project(_Vec3(1.32, yPos, waterZ + 0.005)),
        Paint()
          ..color = const Color(0xFFBAE6FD).withValues(alpha: 0.26)
          ..strokeWidth = 1.2,
      );
    }

    // 4. Active A* Safe Route (drawn BEFORE 3D buildings so ground lines never cross roofs)
    final EvacuationRoute? route = activeRoute;
    if (route != null && route.pathCoords.length >= 2) {
      final Color routeColor =
          route.isFloodPassable ? const Color(0xFF22C55E) : const Color(0xFFEF4444);
      final List<Offset> pts = <Offset>[];
      final Path routePath = Path();

      for (int i = 0; i < route.pathCoords.length; i++) {
        final GeoPoint3D c = route.pathCoords[i];
        final _Vec3 v = toNorm(c.lon, c.lat, c.elevM);
        final Offset o = project(_Vec3(v.x, v.y, v.z + 0.03));
        pts.add(o);
        if (i == 0) {
          routePath.moveTo(o.dx, o.dy);
        } else {
          routePath.lineTo(o.dx, o.dy);
        }
      }

      canvas.drawPath(
        routePath,
        Paint()
          ..color = routeColor.withValues(alpha: 0.28)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 12.0
          ..strokeCap = StrokeCap.round
          ..strokeJoin = StrokeJoin.round,
      );
      canvas.drawPath(
        routePath,
        Paint()
          ..color = routeColor
          ..style = PaintingStyle.stroke
          ..strokeWidth = 4.0
          ..strokeCap = StrokeCap.round
          ..strokeJoin = StrokeJoin.round,
      );

      for (int i = 0; i < pts.length - 1; i++) {
        _drawArrowHead(canvas, pts[i], pts[i + 1], Colors.white);
      }

      double totalLen = 0;
      final List<double> segLens = <double>[];
      for (int i = 0; i < pts.length - 1; i++) {
        final double l = (pts[i + 1] - pts[i]).distance;
        segLens.add(l);
        totalLen += l;
      }
      if (totalLen > 10) {
        for (int b = 0; b < 3; b++) {
          final double targetDist = ((phase + b / 3.0) % 1.0) * totalLen;
          double acc = 0;
          for (int i = 0; i < segLens.length; i++) {
            if (acc + segLens[i] >= targetDist) {
              final double t = (targetDist - acc) / math.max(1e-3, segLens[i]);
              final Offset pulsePos = Offset.lerp(pts[i], pts[i + 1], t)!;
              canvas.drawCircle(
                pulsePos,
                6.0,
                Paint()..color = Colors.white.withValues(alpha: 0.35),
              );
              canvas.drawCircle(
                pulsePos,
                3.2,
                Paint()..color = Colors.white,
              );
              break;
            }
            acc += segLens[i];
          }
        }
      }
    }

    // 5. Per-School Unique 3D Architecture
    final (int floors, double roofHeight, Color roofColor, Color wallLight, Color wallDark, String bldgLabel) =
        switch (schoolId) {
      'lakh_greenfield' => (2, 0.28, const Color(0xFF2B4C7E), const Color(0xFFE2E8F0), const Color(0xFFCBD5E1), 'GREEN FIELD WING'),
      'lakh_kv_ssb' => (3, 0.36, const Color(0xFF1F6F5B), const Color(0xFFE7DFD3), const Color(0xFFC7BDB0), 'KV SSB CAMPUS'),
      'lakh_childrens_academy' => (2, 0.28, const Color(0xFFB45309), const Color(0xFFFEF3C7), const Color(0xFFE5D4A8), "CHILDREN'S ACAD"),
      'lakh_ajmani_intl' => (3, 0.40, const Color(0xFF334155), const Color(0xFFCBD5E1), const Color(0xFF94A3B8), 'AJMANI INTL BLOCK'),
      _ => (3, 0.38, const Color(0xFF9A4635), const Color(0xFFD6CFC2), const Color(0xFFAFA79A), 'LPS MAIN BLOCK'),
    };

    buildings.sort((CampusMapFeature a, CampusMapFeature b) {
      double depthMean(CampusMapFeature f) {
        double sum = 0;
        for (final GeoPoint3D p in f.ringCoords) {
          sum += depthOf(toNorm(p.lon, p.lat, p.elevM));
        }
        return sum / math.max(1, f.ringCoords.length);
      }
      return depthMean(b).compareTo(depthMean(a));
    });

    for (final CampusMapFeature f in buildings) {
      final double roofExtra = is3D ? roofHeight : 0.0;
      final List<_Vec3> baseRing = f.ringCoords
          .map((GeoPoint3D p) => toNorm(p.lon, p.lat, p.elevM))
          .toList();
      final List<_Vec3> roofRing = baseRing
          .map((_Vec3 v) => _Vec3(v.x, v.y, v.z + roofExtra))
          .toList();

      if (is3D) {
        final List<_Vec3> shadowRing = baseRing
            .map((_Vec3 v) => _Vec3(v.x + 0.09, v.y - 0.07, v.z + 0.005))
            .toList();
        drawPoly(shadowRing, const Color(0x61050A14), null);

        final List<_WallFace> walls = <_WallFace>[];
        for (int i = 0; i < baseRing.length - 1; i++) {
          final _Vec3 b0 = baseRing[i];
          final _Vec3 b1 = baseRing[i + 1];
          final _Vec3 r1 = roofRing[i + 1];
          final _Vec3 r0 = roofRing[i];
          final double d = (depthOf(b0) + depthOf(b1)) * 0.5;
          final double dx = b1.x - b0.x;
          final double dy = b1.y - b0.y;
          final double shade = (dx * cosY + dy * sinY) >= 0 ? 1.0 : 0.72;
          walls.add(_WallFace(b0, b1, r1, r0, d, shade));
        }
        walls.sort((a, b) => b.depth.compareTo(a.depth));

        for (final _WallFace w in walls) {
          final Color wallColor = w.shade > 0.85 ? wallLight : wallDark;
          drawPoly(
            <_Vec3>[w.b0, w.b1, w.r1, w.r0],
            wallColor,
            const Color(0xFF64748B),
            lw: 1.0,
          );

          for (int fIdx = 1; fIdx < floors; fIdx++) {
            final double frac = fIdx / floors;
            canvas.drawLine(
              project(_lerp3(w.b0, w.r0, frac)),
              project(_lerp3(w.b1, w.r1, frac)),
              Paint()
                ..color = const Color(0xFF64748B)
                ..strokeWidth = 1.4,
            );
          }

          const int numWins = 4;
          for (int floor = 0; floor < floors; floor++) {
            final double zLow = (floor + 0.22) / floors;
            final double zHigh = (floor + 0.72) / floors;
            for (int wi = 0; wi < numWins; wi++) {
              final double t0 = (wi + 0.22) / numWins;
              final double t1 = (wi + 0.78) / numWins;
              final _Vec3 wb0 = _lerp3(w.b0, w.b1, t0);
              final _Vec3 wb1 = _lerp3(w.b0, w.b1, t1);
              final _Vec3 wt0 = _lerp3(w.r0, w.r1, t0);
              final _Vec3 wt1 = _lerp3(w.r0, w.r1, t1);
              drawPoly(
                <_Vec3>[
                  _lerp3(wb0, wt0, zLow),
                  _lerp3(wb1, wt1, zLow),
                  _lerp3(wb1, wt1, zHigh),
                  _lerp3(wb0, wt0, zHigh),
                ],
                floor.isOdd ? const Color(0xFF7DD3FC) : const Color(0xFFBAE6FD),
                const Color(0xFF334155),
                lw: 0.8,
              );
            }
          }
        }
      }

      drawPoly(roofRing, roofColor, const Color(0xFFE2E8F0), lw: 1.6);

      double sumX = 0;
      double sumY = 0;
      double sumZ = 0;
      final int count = math.max(1, roofRing.length - 1);
      for (int i = 0; i < count; i++) {
        sumX += roofRing[i].x;
        sumY += roofRing[i].y;
        sumZ += roofRing[i].z;
      }
      final double rCx = sumX / count;
      final double rCy = sumY / count;
      final double rCz = sumZ / count;

      if (is3D) {
        final List<_Vec3> phBase = <_Vec3>[
          _Vec3(rCx - 0.08, rCy - 0.05, rCz),
          _Vec3(rCx + 0.08, rCy - 0.05, rCz),
          _Vec3(rCx + 0.08, rCy + 0.05, rCz),
          _Vec3(rCx - 0.08, rCy + 0.05, rCz),
        ];
        final List<_Vec3> phTop = phBase.map((_Vec3 v) => _Vec3(v.x, v.y, v.z + 0.07)).toList();
        drawPoly(<_Vec3>[phBase[0], phBase[1], phTop[1], phTop[0]], const Color(0xFFCBD5E1), const Color(0xFF64748B), lw: 0.8);
        drawPoly(<_Vec3>[phBase[1], phBase[2], phTop[2], phTop[1]], const Color(0xFF94A3B8), const Color(0xFF64748B), lw: 0.8);
        drawPoly(phTop, const Color(0xFFE2E8F0), const Color(0xFF64748B), lw: 0.9);
      }

      _drawTag(
        canvas,
        placedBoxes,
        project(_Vec3(rCx, rCy, rCz + (is3D ? 0.14 : 0.0))),
        bldgLabel,
        bgColor: const Color(0xE60F172A),
        textColor: const Color(0xFFF8FAFC),
        offset: Offset.zero,
      );
    }

    // 6. Natural 3D Swaying Trees around Campus Perimeter
    const List<List<double>> treeSpots = <List<double>>[
      <double>[-0.85, 0.65],
      <double>[-0.82, -0.52],
      <double>[0.85, 0.62],
      <double>[0.88, -0.45],
      <double>[-0.35, 0.78],
      <double>[0.45, 0.75],
    ];
    for (final List<double> t in treeSpots) {
      final double tx = t[0];
      final double ty = t[1];
      final double sway = math.sin(phase * 2 * math.pi + tx * 3) * 0.012;
      final Offset gPos = project(_Vec3(tx, ty, 0.01));
      final Offset topPos = project(_Vec3(tx + sway, ty, is3D ? 0.14 : 0.01));
      canvas.drawOval(
        Rect.fromCenter(center: gPos + const Offset(4, 2), width: 16 * zoom, height: 8 * zoom),
        Paint()..color = const Color(0x59050C14),
      );
      if (is3D) {
        canvas.drawLine(
          gPos,
          topPos,
          Paint()
            ..color = const Color(0xFF6B4423)
            ..strokeWidth = 2.6 * zoom,
        );
      }
      final double r = 8.5 * zoom;
      canvas.drawCircle(topPos, r, Paint()..color = const Color(0xFF1F6F43));
      canvas.drawCircle(
        topPos + Offset(-r * 0.2, -r * 0.25),
        r * 0.7,
        Paint()..color = const Color(0xFF2E935C),
      );
    }

    void drawRedFlagPin(Offset baseO, Offset topO) {
      canvas.drawLine(
        baseO,
        topO + const Offset(0, -14),
        Paint()
          ..color = const Color(0xFFF8FAFC)
          ..strokeWidth = 2.4,
      );
      final double wave = math.sin(phase * 2 * math.pi) * 2.5;
      final Path flag = Path()
        ..moveTo(topO.dx, topO.dy - 14)
        ..lineTo(topO.dx + 18, topO.dy - 9 + wave)
        ..lineTo(topO.dx, topO.dy - 3)
        ..close();
      canvas.drawPath(flag, Paint()..color = const Color(0xFFEF4444));
      canvas.drawPath(
        flag,
        Paint()
          ..color = const Color(0xFFFECACA)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.0,
      );
      canvas.drawCircle(
        baseO,
        6.0 + 10.0 * phase,
        Paint()
          ..color = const Color(0xFFEF4444).withValues(alpha: (1.0 - phase) * 0.7)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.0,
      );
    }

    // 7. Bright Green Safe Assembly Plazas & Red Flag Risk / Blocked Gates
    for (final CampusMapFeature f in features) {
      final GeoPoint3D? pt = f.pointCoord;
      if (pt == null) continue;
      final _Vec3 baseV = toNorm(pt.lon, pt.lat, pt.elevM);
      final Offset baseO = project(baseV);

      if (f.featureType == 'assembly_point') {
        final bool isTarget = route?.assemblyPointId == f.id;
        final bool isCrit = f.floodRisk == 'CRITICAL';
        final Color fill = isCrit ? const Color(0xFFEF4444) : const Color(0xFF22C55E);

        // Raised concrete safe plaza pad
        drawPoly(
          <_Vec3>[
            _Vec3(baseV.x - 0.11, baseV.y - 0.08, baseV.z),
            _Vec3(baseV.x + 0.11, baseV.y - 0.08, baseV.z),
            _Vec3(baseV.x + 0.11, baseV.y + 0.08, baseV.z),
            _Vec3(baseV.x - 0.11, baseV.y + 0.08, baseV.z),
          ],
          isCrit ? const Color(0xCC7F1D1D) : const Color(0xCC14532D),
          fill,
          lw: 2.0,
        );

        final Offset topO = project(_Vec3(baseV.x, baseV.y, baseV.z + (is3D ? 0.16 : 0.0)));
        final String shortAp = f.label
            .replaceAll('Assembly Point ', '')
            .replaceAll('(', '')
            .replaceAll(')', '')
            .toUpperCase();

        if (isCrit) {
          drawRedFlagPin(baseO, topO);
          _drawTag(
            canvas,
            placedBoxes,
            topO,
            '⚑ $shortAp · RISK',
            bgColor: const Color(0xEE991B1B),
            borderColor: const Color(0xFFEF4444),
            offset: const Offset(0, 22),
          );
        } else {
          if (isTarget) {
            final double ringRadius = 11.0 + 13.0 * phase;
            canvas.drawCircle(
              topO,
              ringRadius,
              Paint()
                ..color = fill.withValues(alpha: (1.0 - phase) * 0.65)
                ..style = PaintingStyle.stroke
                ..strokeWidth = 2.2,
            );
          }
          if (is3D) {
            canvas.drawLine(
              baseO,
              topO,
              Paint()
                ..color = const Color(0xFF86EFAC)
                ..strokeWidth = 2.4,
            );
          }
          canvas.drawCircle(topO, 9.5, Paint()..color = const Color(0xFF16A34A));
          canvas.drawCircle(
            topO,
            9.5,
            Paint()
              ..color = Colors.white
              ..style = PaintingStyle.stroke
              ..strokeWidth = 2.0,
          );
          final Paint crossPaint = Paint()
            ..color = Colors.white
            ..strokeWidth = 2.2
            ..strokeCap = StrokeCap.round;
          canvas.drawLine(topO + const Offset(-4, 0), topO + const Offset(4, 0), crossPaint);
          canvas.drawLine(topO + const Offset(0, -4), topO + const Offset(0, 4), crossPaint);
          final String clrTxt = '+${f.heightAboveWaterM.toStringAsFixed(1)}m DRY';
          _drawTag(
            canvas,
            placedBoxes,
            topO,
            isTarget ? '✚ $shortAp · $clrTxt' : '$shortAp · $clrTxt',
            bgColor: isTarget ? const Color(0xEE14532D) : const Color(0xE60F172A),
            borderColor: fill,
            offset: const Offset(0, 24),
          );
        }
      } else if (f.featureType == 'exit') {
        final bool blocked = f.isBlocked || f.heightAboveWaterM < 0.3;
        final Color c = blocked ? const Color(0xFFEF4444) : const Color(0xFFF59E0B);
        final Offset lBase = project(_Vec3(baseV.x - 0.04, baseV.y, baseV.z));
        final Offset rBase = project(_Vec3(baseV.x + 0.04, baseV.y, baseV.z));
        final Offset lTop = project(_Vec3(baseV.x - 0.04, baseV.y, baseV.z + (is3D ? 0.10 : 0.0)));
        final Offset rTop = project(_Vec3(baseV.x + 0.04, baseV.y, baseV.z + (is3D ? 0.10 : 0.0)));
        if (is3D) {
          final Paint pillarPaint = Paint()
            ..color = const Color(0xFFCBD5E1)
            ..strokeWidth = 3.5;
          canvas.drawLine(lBase, lTop, pillarPaint);
          canvas.drawLine(rBase, rTop, pillarPaint);
        }
        final Offset topO = project(_Vec3(baseV.x, baseV.y, baseV.z + (is3D ? 0.11 : 0.0)));
        if (blocked) {
          canvas.drawLine(
            lTop,
            rTop,
            Paint()
              ..color = const Color(0xFFEF4444)
              ..strokeWidth = 3.5,
          );
          drawRedFlagPin(baseO, topO);
          _drawTag(
            canvas,
            placedBoxes,
            topO,
            '⚑ ${f.label.toUpperCase()} · CLOSED',
            bgColor: const Color(0xEE991B1B),
            textColor: const Color(0xFFFECACA),
            borderColor: const Color(0xFFEF4444),
            offset: const Offset(0, -24),
          );
        } else {
          canvas.drawCircle(topO, 5.5, Paint()..color = c);
          _drawTag(
            canvas,
            placedBoxes,
            topO,
            f.label.toUpperCase(),
            bgColor: const Color(0xE60F172A),
            textColor: const Color(0xFFFEF08A),
            borderColor: c,
            offset: const Offset(0, -20),
          );
        }
      }
    }

    // 8. Start / User Marker ("YOU") with animated 3D radar pulse
    Offset? youPos;
    if (userLat != null && userLon != null) {
      youPos = project(toNorm(userLon!, userLat!, minElev + 1.5));
    } else if (route != null && route.pathCoords.isNotEmpty) {
      final GeoPoint3D start = route.pathCoords.first;
      youPos = project(toNorm(start.lon, start.lat, start.elevM + 1.5));
    }

    if (youPos != null) {
      final double radarR = 8.0 + 11.0 * phase;
      canvas.drawCircle(
        youPos,
        radarR,
        Paint()
          ..color = const Color(0xFF38BDF8).withValues(alpha: (1.0 - phase) * 0.55)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.0,
      );
      canvas.drawCircle(youPos, 12, Paint()..color = const Color(0x4438BDF8));
      canvas.drawCircle(youPos, 6.5, Paint()..color = const Color(0xFF38BDF8));
      canvas.drawCircle(
        youPos,
        6.5,
        Paint()
          ..color = Colors.white
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.0,
      );
      _drawTag(
        canvas,
        placedBoxes,
        youPos,
        'YOU',
        bgColor: const Color(0xEE0284C7),
        borderColor: const Color(0xFF7DD3FC),
        offset: const Offset(0, -20),
      );
    }
  }

  @override
  bool shouldRepaint(covariant _CampusMap3DPainter oldDelegate) => true;
}

class _WallFace {
  const _WallFace(this.b0, this.b1, this.r1, this.r0, this.depth, this.shade);
  final _Vec3 b0;
  final _Vec3 b1;
  final _Vec3 r1;
  final _Vec3 r0;
  final double depth;
  final double shade;
}
