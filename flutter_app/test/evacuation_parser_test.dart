import 'package:flutter_test/flutter_test.dart';
import 'package:school_evac_flutter/domain/models/evacuation_models.dart';

void main() {
  test('EvacuationJsonParser parses live state payload cleanly', () {
    const String sampleJson = '''
    {
      "updated_at_utc": "2026-12-02T05:30:00Z",
      "disaster_type": "flood",
      "alert_level": "EVACUATE",
      "alert_message": "EVACUATE NOW (FLOOD): Proceed to Assembly Point B.",
      "water_surface_elevation_msl_m": 143.4,
      "precautions": ["Move to elevated assembly points."],
      "report": {
        "school_id": "lakh_lps_gola",
        "school_name": "Lucknow Public School (LPS), Lakhimpur Kheri",
        "baseline_distance_km": 2.019,
        "total_assembly_capacity": 2100,
        "total_estimated_occupancy": 950,
        "cors_station": {"station_id": "LAKH"},
        "water_surface": {"water_body_name": "Ul River (Lakhimpur Reach)"},
        "campus_dimensions": {
          "width_m": 85.02,
          "length_m": 119.97,
          "min_height_above_water_m": -0.21,
          "overall_flood_risk": "CRITICAL"
        },
        "exits": [
          {
            "exit_id": "exit_main",
            "label": "Main Gate (East)",
            "lat": 27.9604,
            "lon": 80.7917,
            "height_above_water_surface_m": 0.37,
            "gate_width_m": 4.5,
            "is_passable": true,
            "flood_risk": "CRITICAL"
          }
        ],
        "assembly_points": [
          {
            "assembly_point_id": "ap_high",
            "label": "Assembly Point B (Elevated Courtyard)",
            "lat": 27.9601,
            "lon": 80.7914,
            "height_above_water_surface_m": 1.04,
            "area_sqm": 1100.0,
            "capacity_students": 900,
            "is_safe_above_water": true,
            "flood_risk": "CAUTION"
          }
        ],
        "evacuation_routes": [
          {
            "origin_id": "exit_main",
            "origin_label": "Main Gate (East)",
            "exit_id": "exit_main",
            "exit_label": "Main Gate (East)",
            "assembly_point_id": "ap_high",
            "assembly_point_label": "Assembly Point B (Elevated Courtyard)",
            "total_distance_m": 41.15,
            "estimated_time_sec": 32.9,
            "bottleneck_width_m": 2.2,
            "min_clearance_above_water_m": 0.37,
            "assembly_height_above_water_m": 1.04,
            "is_flood_passable": true,
            "flood_risk": "CAUTION",
            "path_coords": [[80.7917, 27.9604, 143.77], [80.7914, 27.9601, 144.44]]
          }
        ],
        "geojson": {
          "type": "FeatureCollection",
          "features": []
        }
      }
    }
    ''';

    final LiveEvacuationState parsed = EvacuationJsonParser.parseLiveState(sampleJson);
    expect(parsed.alertLevel, 'EVACUATE');
    expect(parsed.corsStationId, 'LAKH');
    expect(parsed.waterSurfaceElevationMslM, 143.4);
    expect(parsed.routes.length, 1);
    expect(parsed.routes.first.isFloodPassable, isTrue);
  });
}
