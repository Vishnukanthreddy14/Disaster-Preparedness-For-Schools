import 'dart:convert';

enum ConnectionStatus { disconnected, connecting, live, error }

class GeoPoint3D {
  const GeoPoint3D({
    required this.lon,
    required this.lat,
    this.elevM = 0.0,
  });

  final double lon;
  final double lat;
  final double elevM;
}

class ExitInfo {
  const ExitInfo({
    required this.exitId,
    required this.label,
    required this.lat,
    required this.lon,
    required this.heightAboveWaterM,
    required this.gateWidthM,
    required this.isPassable,
    required this.floodRisk,
  });

  final String exitId;
  final String label;
  final double lat;
  final double lon;
  final double heightAboveWaterM;
  final double gateWidthM;
  final bool isPassable;
  final String floodRisk;
}

class AssemblyPointInfo {
  const AssemblyPointInfo({
    required this.assemblyPointId,
    required this.label,
    required this.lat,
    required this.lon,
    required this.heightAboveWaterM,
    required this.areaSqm,
    required this.capacityStudents,
    required this.isSafeAboveWater,
    required this.floodRisk,
  });

  final String assemblyPointId;
  final String label;
  final double lat;
  final double lon;
  final double heightAboveWaterM;
  final double areaSqm;
  final int capacityStudents;
  final bool isSafeAboveWater;
  final String floodRisk;
}

class EvacuationRoute {
  const EvacuationRoute({
    required this.originId,
    required this.originLabel,
    required this.exitId,
    required this.exitLabel,
    required this.assemblyPointId,
    required this.assemblyPointLabel,
    required this.totalDistanceM,
    required this.estimatedTimeSec,
    required this.bottleneckWidthM,
    required this.minClearanceAboveWaterM,
    required this.assemblyHeightAboveWaterM,
    required this.isFloodPassable,
    required this.floodRisk,
    this.routingAlgorithm = 'A*',
    required this.pathCoords,
  });

  final String originId;
  final String originLabel;
  final String? exitId;
  final String? exitLabel;
  final String assemblyPointId;
  final String assemblyPointLabel;
  final double totalDistanceM;
  final double estimatedTimeSec;
  final double bottleneckWidthM;
  final double minClearanceAboveWaterM;
  final double assemblyHeightAboveWaterM;
  final bool isFloodPassable;
  final String floodRisk;
  final String routingAlgorithm;
  final List<GeoPoint3D> pathCoords;
}

class CampusMapFeature {
  const CampusMapFeature({
    required this.id,
    required this.featureType,
    required this.label,
    required this.geometryType,
    this.ringCoords = const <GeoPoint3D>[],
    this.pointCoord,
    this.isBlocked = false,
    this.isFloodPassable = true,
    this.floodRisk = 'SAFE',
    this.heightAboveWaterM = 0.0,
  });

  final String id;
  final String featureType;
  final String label;
  final String geometryType;
  final List<GeoPoint3D> ringCoords;
  final GeoPoint3D? pointCoord;
  final bool isBlocked;
  final bool isFloodPassable;
  final String floodRisk;
  final double heightAboveWaterM;
}

class LiveEvacuationState {
  const LiveEvacuationState({
    required this.updatedAtUtc,
    required this.disasterType,
    required this.alertLevel,
    required this.alertMessage,
    required this.waterSurfaceElevationMslM,
    required this.schoolId,
    required this.schoolName,
    required this.corsStationId,
    required this.baselineDistanceKm,
    required this.campusWidthM,
    required this.campusLengthM,
    required this.minHeightAboveWaterM,
    required this.overallFloodRisk,
    required this.waterBodyName,
    required this.totalAssemblyCapacity,
    required this.totalEstimatedOccupancy,
    required this.precautions,
    required this.exits,
    required this.assemblyPoints,
    required this.routes,
    required this.mapFeatures,
  });

  final String updatedAtUtc;
  final String disasterType;
  final String alertLevel;
  final String alertMessage;
  final double waterSurfaceElevationMslM;
  final String schoolId;
  final String schoolName;
  final String corsStationId;
  final double baselineDistanceKm;
  final double campusWidthM;
  final double campusLengthM;
  final double minHeightAboveWaterM;
  final String overallFloodRisk;
  final String waterBodyName;
  final int totalAssemblyCapacity;
  final int totalEstimatedOccupancy;
  final List<String> precautions;
  final List<ExitInfo> exits;
  final List<AssemblyPointInfo> assemblyPoints;
  final List<EvacuationRoute> routes;
  final List<CampusMapFeature> mapFeatures;
}

class GnssWalkStatus {
  const GnssWalkStatus({
    this.isLogging = false,
    this.rawMeasurementsCount = 0,
    this.taggedWaypointsCount = 0,
    this.visibleSatellites = 0,
    this.dualFreqL5Count = 0,
    this.lastLat,
    this.lastLon,
    this.lastAltM,
    this.logFilePath,
    this.platformInfo = 'Ready',
  });

  final bool isLogging;
  final int rawMeasurementsCount;
  final int taggedWaypointsCount;
  final int visibleSatellites;
  final int dualFreqL5Count;
  final double? lastLat;
  final double? lastLon;
  final double? lastAltM;
  final String? logFilePath;
  final String platformInfo;

  GnssWalkStatus copyWith({
    bool? isLogging,
    int? rawMeasurementsCount,
    int? taggedWaypointsCount,
    int? visibleSatellites,
    int? dualFreqL5Count,
    double? lastLat,
    double? lastLon,
    double? lastAltM,
    String? logFilePath,
    String? platformInfo,
  }) {
    return GnssWalkStatus(
      isLogging: isLogging ?? this.isLogging,
      rawMeasurementsCount: rawMeasurementsCount ?? this.rawMeasurementsCount,
      taggedWaypointsCount: taggedWaypointsCount ?? this.taggedWaypointsCount,
      visibleSatellites: visibleSatellites ?? this.visibleSatellites,
      dualFreqL5Count: dualFreqL5Count ?? this.dualFreqL5Count,
      lastLat: lastLat ?? this.lastLat,
      lastLon: lastLon ?? this.lastLon,
      lastAltM: lastAltM ?? this.lastAltM,
      logFilePath: logFilePath ?? this.logFilePath,
      platformInfo: platformInfo ?? this.platformInfo,
    );
  }
}

class EvacuationJsonParser {
  static double _num(dynamic value, [double fallback = 0.0]) {
    if (value is num) return value.toDouble();
    return fallback;
  }

  static LiveEvacuationState parseLiveState(String rawJson) {
    final Map<String, dynamic> root = jsonDecode(rawJson) as Map<String, dynamic>;
    final Map<String, dynamic> report = root['report'] as Map<String, dynamic>;
    final Map<String, dynamic> cors = report['cors_station'] as Map<String, dynamic>;
    final Map<String, dynamic> dims = report['campus_dimensions'] as Map<String, dynamic>;
    final Map<String, dynamic> water = report['water_surface'] as Map<String, dynamic>;

    final List<String> precautions = ((root['precautions'] as List<dynamic>?) ?? const <dynamic>[])
        .map((dynamic e) => e.toString())
        .toList();

    final List<ExitInfo> exits = ((report['exits'] as List<dynamic>?) ?? const <dynamic>[]).map((dynamic item) {
      final Map<String, dynamic> e = item as Map<String, dynamic>;
      return ExitInfo(
        exitId: e['exit_id'] as String,
        label: e['label'] as String,
        lat: _num(e['lat']),
        lon: _num(e['lon']),
        heightAboveWaterM: _num(e['height_above_water_surface_m']),
        gateWidthM: _num(e['gate_width_m'], 3.5),
        isPassable: (e['is_passable'] as bool?) ?? true,
        floodRisk: (e['flood_risk'] as String?) ?? 'SAFE',
      );
    }).toList();

    final List<AssemblyPointInfo> assemblyPoints =
        ((report['assembly_points'] as List<dynamic>?) ?? const <dynamic>[]).map((dynamic item) {
      final Map<String, dynamic> a = item as Map<String, dynamic>;
      return AssemblyPointInfo(
        assemblyPointId: a['assembly_point_id'] as String,
        label: a['label'] as String,
        lat: _num(a['lat']),
        lon: _num(a['lon']),
        heightAboveWaterM: _num(a['height_above_water_surface_m']),
        areaSqm: _num(a['area_sqm'], 450.0),
        capacityStudents: (a['capacity_students'] as num?)?.toInt() ?? 600,
        isSafeAboveWater: (a['is_safe_above_water'] as bool?) ?? true,
        floodRisk: (a['flood_risk'] as String?) ?? 'SAFE',
      );
    }).toList();

    final List<EvacuationRoute> routes =
        ((report['evacuation_routes'] as List<dynamic>?) ?? const <dynamic>[]).map((dynamic item) {
      final Map<String, dynamic> r = item as Map<String, dynamic>;
      final List<GeoPoint3D> coords = ((r['path_coords'] as List<dynamic>?) ?? const <dynamic>[]).map((dynamic c) {
        final List<dynamic> pt = c as List<dynamic>;
        return GeoPoint3D(
          lon: _num(pt[0]),
          lat: _num(pt[1]),
          elevM: pt.length > 2 ? _num(pt[2]) : 0.0,
        );
      }).toList();

      return EvacuationRoute(
        originId: r['origin_id'] as String,
        originLabel: r['origin_label'] as String,
        exitId: r['exit_id'] as String?,
        exitLabel: r['exit_label'] as String?,
        assemblyPointId: r['assembly_point_id'] as String,
        assemblyPointLabel: r['assembly_point_label'] as String,
        totalDistanceM: _num(r['total_distance_m']),
        estimatedTimeSec: _num(r['estimated_time_sec']),
        bottleneckWidthM: _num(r['bottleneck_width_m'], 2.0),
        minClearanceAboveWaterM: _num(r['min_clearance_above_water_m']),
        assemblyHeightAboveWaterM: _num(r['assembly_height_above_water_m']),
        isFloodPassable: (r['is_flood_passable'] as bool?) ?? true,
        floodRisk: (r['flood_risk'] as String?) ?? 'SAFE',
        routingAlgorithm: (r['routing_algorithm'] as String?) ?? 'A*',
        pathCoords: coords,
      );
    }).toList();

    final Map<String, dynamic> geo = report['geojson'] as Map<String, dynamic>;
    final List<dynamic> featsRaw = (geo['features'] as List<dynamic>?) ?? const <dynamic>[];
    final List<CampusMapFeature> mapFeatures = <CampusMapFeature>[];

    for (final dynamic item in featsRaw) {
      final Map<String, dynamic> f = item as Map<String, dynamic>;
      final Map<String, dynamic> props = (f['properties'] as Map<String, dynamic>?) ?? <String, dynamic>{};
      final Map<String, dynamic>? geom = f['geometry'] as Map<String, dynamic>?;
      if (geom == null) continue;
      final String gType = (geom['type'] as String?) ?? '';
      final String fType = (props['feature_type'] as String?) ?? '';
      if (fType == 'water_surface') continue;

      if (gType == 'Point') {
        final List<dynamic> c = geom['coordinates'] as List<dynamic>;
        mapFeatures.add(
          CampusMapFeature(
            id: (f['id'] as String?) ?? '',
            featureType: fType,
            label: (props['label'] as String?) ?? fType,
            geometryType: gType,
            pointCoord: GeoPoint3D(
              lon: _num(c[0]),
              lat: _num(c[1]),
              elevM: c.length > 2 ? _num(c[2]) : 0.0,
            ),
            isBlocked: (props['is_blocked'] as bool?) ?? false,
            floodRisk: (props['flood_risk'] as String?) ?? 'SAFE',
            heightAboveWaterM: _num(props['height_above_water_surface_m']),
          ),
        );
      } else if (gType == 'Polygon') {
        final List<dynamic> rings = geom['coordinates'] as List<dynamic>;
        final List<dynamic> outer = rings.first as List<dynamic>;
        final List<GeoPoint3D> ring = outer.map((dynamic c) {
          final List<dynamic> pt = c as List<dynamic>;
          return GeoPoint3D(lon: _num(pt[0]), lat: _num(pt[1]));
        }).toList();
        mapFeatures.add(
          CampusMapFeature(
            id: (f['id'] as String?) ?? '',
            featureType: fType,
            label: (props['name'] as String?) ?? fType,
            geometryType: gType,
            ringCoords: ring,
            floodRisk: (props['flood_risk'] as String?) ?? 'SAFE',
          ),
        );
      } else if (gType == 'LineString') {
        final List<dynamic> line = geom['coordinates'] as List<dynamic>;
        final List<GeoPoint3D> ring = line.map((dynamic c) {
          final List<dynamic> pt = c as List<dynamic>;
          return GeoPoint3D(
            lon: _num(pt[0]),
            lat: _num(pt[1]),
            elevM: pt.length > 2 ? _num(pt[2]) : 0.0,
          );
        }).toList();
        mapFeatures.add(
          CampusMapFeature(
            id: (f['id'] as String?) ?? '',
            featureType: fType,
            label: (props['assembly_point_label'] as String?) ?? fType,
            geometryType: gType,
            ringCoords: ring,
            isFloodPassable: (props['is_flood_passable'] as bool?) ?? true,
            floodRisk: (props['flood_risk'] as String?) ?? 'SAFE',
          ),
        );
      }
    }

    return LiveEvacuationState(
      updatedAtUtc: (root['updated_at_utc'] as String?) ?? '',
      disasterType: (root['disaster_type'] as String?) ?? 'flood',
      alertLevel: (root['alert_level'] as String?) ?? 'NORMAL',
      alertMessage: (root['alert_message'] as String?) ?? '',
      waterSurfaceElevationMslM: _num(root['water_surface_elevation_msl_m'], 138.4),
      schoolId: (report['school_id'] as String?) ?? '',
      schoolName: (report['school_name'] as String?) ?? 'School Campus',
      corsStationId: (cors['station_id'] as String?) ?? 'LAKH',
      baselineDistanceKm: _num(report['baseline_distance_km']),
      campusWidthM: _num(dims['width_m']),
      campusLengthM: _num(dims['length_m']),
      minHeightAboveWaterM: _num(dims['min_height_above_water_m']),
      overallFloodRisk: (dims['overall_flood_risk'] as String?) ?? 'SAFE',
      waterBodyName: (water['water_body_name'] as String?) ?? 'Nearest River',
      totalAssemblyCapacity: (report['total_assembly_capacity'] as num?)?.toInt() ?? 0,
      totalEstimatedOccupancy: (report['total_estimated_occupancy'] as num?)?.toInt() ?? 0,
      precautions: precautions,
      exits: exits,
      assemblyPoints: assemblyPoints,
      routes: routes,
      mapFeatures: mapFeatures,
    );
  }
}
