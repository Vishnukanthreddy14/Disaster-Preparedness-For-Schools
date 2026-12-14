from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from shapely.geometry import Polygon, mapping

from app.models.schemas import (
    AssemblyPointMetrics,
    BuildingMetrics,
    EvacuationRouteResult,
    ExitMetrics,
    PointRole,
    SurveyWaypointInput,
    WaterSurfaceReference,
)
from app.services.geodesy import get_utm_transformers
from app.services.school_discovery import classify_flood_risk


@dataclass
class GraphNode:
    node_id: str
    label: str
    role: PointRole
    lon: float
    lat: float
    x_utm: float
    y_utm: float
    elev_msl_m: float
    height_above_water_m: float
    width_m: float = 2.5
    area_sqm: Optional[float] = None
    capacity: Optional[int] = None
    floor_number: int = 0
    is_blocked: bool = False


@dataclass
class GraphEdge:
    src: str
    dst: str
    distance_m: float
    horizontal_distance_m: float
    vertical_descent_m: float
    edge_width_m: float
    min_clearance_above_water_m: float
    is_flood_passable: bool


def _astar_shortest_path(
    adj: Dict[str, List[Tuple[str, float]]],
    nodes: Dict[str, GraphNode],
    start_id: str,
    target_id: str,
) -> Optional[Tuple[float, List[str]]]:
    """
    A* shortest-path search over the campus evacuation graph.
    Uses admissible 3D UTM Euclidean distance heuristic h(n) = ||p_n - p_target||_2
    while respecting flood-clearance / blocked-gate edge penalties.
    """
    target_node = nodes[target_id]

    def heuristic(nid: str) -> float:
        n = nodes[nid]
        return math.sqrt(
            (target_node.x_utm - n.x_utm) ** 2
            + (target_node.y_utm - n.y_utm) ** 2
            + (target_node.elev_msl_m - n.elev_msl_m) ** 2
        )

    g_score: Dict[str, float] = {start_id: 0.0}
    came_from: Dict[str, Optional[str]] = {start_id: None}
    open_heap: List[Tuple[float, float, str]] = [(heuristic(start_id), 0.0, start_id)]
    closed: set = set()

    while open_heap:
        _, g_cur, u = heapq.heappop(open_heap)
        if u == target_id:
            path: List[str] = []
            cur: Optional[str] = target_id
            while cur is not None:
                path.append(cur)
                cur = came_from.get(cur)
            path.reverse()
            return g_cur, path
        if u in closed:
            continue
        closed.add(u)

        for v, weight in adj.get(u, []):
            if v in closed:
                continue
            tentative_g = g_cur + weight
            if tentative_g < g_score.get(v, float("inf")):
                came_from[v] = u
                g_score[v] = tentative_g
                f_score = tentative_g + heuristic(v)
                heapq.heappush(open_heap, (f_score, tentative_g, v))

    return None


def _astar_to_targets(
    adj: Dict[str, List[Tuple[str, float]]],
    nodes: Dict[str, GraphNode],
    start_id: str,
    target_ids: set,
) -> Dict[str, Tuple[float, List[str]]]:
    results: Dict[str, Tuple[float, List[str]]] = {}
    for tid in target_ids:
        found = _astar_shortest_path(adj, nodes, start_id, tid)
        if found is not None:
            results[tid] = found
    return results


def build_evacuation_graph_and_geojson(
    school_name: str,
    campus_poly_wgs: Polygon,
    building_polys: Sequence[Tuple[str, Polygon, BuildingMetrics]],
    waypoints: Sequence[SurveyWaypointInput],
    water_surface: WaterSurfaceReference,
    mean_ground_msl_m: float,
    walking_speed_mps: float = 1.25,
    campus_dimensions: Optional[Dict[str, Any]] = None,
    exits_metrics: Sequence[ExitMetrics] = (),
    assembly_metrics: Sequence[AssemblyPointMetrics] = (),
    exclude_blocked_exits: bool = True,
) -> Tuple[List[EvacuationRouteResult], Dict[str, Any]]:
    ref_lat = campus_poly_wgs.centroid.y
    ref_lon = campus_poly_wgs.centroid.x
    _, to_utm, to_wgs = get_utm_transformers(ref_lat, ref_lon)
    water_elev = water_surface.water_surface_elevation_msl_m

    nodes: Dict[str, GraphNode] = {}

    def _add_node(
        node_id: str,
        label: str,
        role: PointRole,
        lon: float,
        lat: float,
        elev_msl: float,
        width_m: float = 2.5,
        area_sqm: Optional[float] = None,
        capacity: Optional[int] = None,
        floor_number: int = 0,
        is_blocked: bool = False,
    ) -> GraphNode:
        x_u, y_u = to_utm.transform(lon, lat)
        gn = GraphNode(
            node_id=node_id,
            label=label,
            role=role,
            lon=round(lon, 8),
            lat=round(lat, 8),
            x_utm=x_u,
            y_utm=y_u,
            elev_msl_m=round(elev_msl, 2),
            height_above_water_m=round(elev_msl - water_elev, 2),
            width_m=width_m,
            area_sqm=area_sqm,
            capacity=capacity,
            floor_number=floor_number,
            is_blocked=is_blocked,
        )
        nodes[node_id] = gn
        return gn

    for wp in waypoints:
        if wp.lon is None or wp.lat is None:
            continue
        if wp.role in (
            PointRole.ROOM_ORIGIN,
            PointRole.EXIT,
            PointRole.WALKWAY,
            PointRole.ASSEMBLY_POINT,
        ):
            elev = wp.orthometric_height_m if wp.orthometric_height_m is not None else mean_ground_msl_m
            _add_node(
                wp.point_id,
                wp.label,
                wp.role,
                wp.lon,
                wp.lat,
                elev,
                width_m=wp.width_m or (3.5 if wp.role == PointRole.EXIT else 2.2),
                area_sqm=wp.area_sqm,
                capacity=wp.capacity,
                floor_number=wp.floor_number or 0,
                is_blocked=wp.is_blocked,
            )

    for bid, b_poly, b_metrics in building_polys:
        origin_id = f"origin_{bid}"
        if origin_id not in nodes:
            _add_node(
                origin_id,
                f"{b_metrics.name} (Ground Exit Lobby)",
                PointRole.ROOM_ORIGIN,
                b_poly.centroid.x,
                b_poly.centroid.y,
                b_metrics.base_elevation_msl_m,
                width_m=2.4,
                capacity=b_metrics.estimated_occupancy,
                floor_number=0,
            )

    exits = [n for n in nodes.values() if n.role == PointRole.EXIT]
    if not exits:
        ext_coords = list(campus_poly_wgs.exterior.coords)
        lon_e, lat_e = ext_coords[0]
        exits.append(
            _add_node(
                "exit_main",
                "Main Campus Exit",
                PointRole.EXIT,
                lon_e,
                lat_e,
                mean_ground_msl_m + 0.1,
                width_m=4.0,
            )
        )

    assemblies = [n for n in nodes.values() if n.role == PointRole.ASSEMBLY_POINT]
    if not assemblies:
        cx, cy = to_utm.transform(ref_lon, ref_lat)
        ap_lon, ap_lat = to_wgs.transform(cx - 25.0, cy + 20.0)
        assemblies.append(
            _add_node(
                "ap_safe_ground",
                "Primary Safe Assembly Ground",
                PointRole.ASSEMBLY_POINT,
                ap_lon,
                ap_lat,
                mean_ground_msl_m + 0.6,
                area_sqm=500.0,
                capacity=900,
            )
        )

    walkways = [n for n in nodes.values() if n.role == PointRole.WALKWAY]
    origins = [n for n in nodes.values() if n.role == PointRole.ROOM_ORIGIN]

    edges: List[GraphEdge] = []
    edge_lookup: Dict[Tuple[str, str], GraphEdge] = {}
    adj: Dict[str, List[Tuple[str, float]]] = {nid: [] for nid in nodes}

    def _connect(a: GraphNode, b: GraphNode) -> None:
        if a.node_id == b.node_id:
            return
        if exclude_blocked_exits and (a.is_blocked or b.is_blocked):
            return
        dx = b.x_utm - a.x_utm
        dy = b.y_utm - a.y_utm
        horiz = math.hypot(dx, dy)
        dz = b.elev_msl_m - a.elev_msl_m
        # Account for stairwell descent factor if floor elevation differs noticeably
        stair_extra = abs(dz) * 1.414 if abs(dz) > 2.0 else abs(dz)
        dist_3d = round(math.hypot(horiz, stair_extra), 2)
        min_clr = round(min(a.height_above_water_m, b.height_above_water_m), 2)
        passable = min_clr >= 0.30
        if exclude_blocked_exits and not passable:
            # Penalize flooded edge heavily so Dijkstra prefers dry paths if any exist
            weight = dist_3d + 5000.0
        else:
            weight = dist_3d

        edge = GraphEdge(
            a.node_id,
            b.node_id,
            distance_m=dist_3d,
            horizontal_distance_m=round(horiz, 2),
            vertical_descent_m=round(max(0.0, a.elev_msl_m - b.elev_msl_m), 2),
            edge_width_m=round(min(a.width_m, b.width_m), 2),
            min_clearance_above_water_m=min_clr,
            is_flood_passable=passable,
        )
        edges.append(edge)
        edge_lookup[(a.node_id, b.node_id)] = edge
        edge_lookup[(b.node_id, a.node_id)] = edge
        adj[a.node_id].append((b.node_id, weight))
        adj[b.node_id].append((a.node_id, weight))

    for orig in origins:
        targets = sorted(
            exits + walkways,
            key=lambda t: math.hypot(t.x_utm - orig.x_utm, t.y_utm - orig.y_utm),
        )
        for tgt in targets[:2]:
            _connect(orig, tgt)

    if walkways:
        for i in range(len(walkways) - 1):
            _connect(walkways[i], walkways[i + 1])
        for wk in walkways:
            nearest_ex = min(exits, key=lambda e: math.hypot(e.x_utm - wk.x_utm, e.y_utm - wk.y_utm))
            _connect(wk, nearest_ex)
            nearest_ap = min(assemblies, key=lambda a: math.hypot(a.x_utm - wk.x_utm, a.y_utm - wk.y_utm))
            _connect(wk, nearest_ap)

    for ex in exits:
        for ap in assemblies:
            _connect(ex, ap)
    for i in range(len(exits) - 1):
        _connect(exits[i], exits[i + 1])

    assembly_ids = {a.node_id for a in assemblies}
    routes: List[EvacuationRouteResult] = []
    source_nodes = origins + exits

    for src in source_nodes:
        shortest_map = _astar_to_targets(adj, nodes, src.node_id, assembly_ids)
        for ap_id, (_, path_ids) in shortest_map.items():
            ap_node = nodes[ap_id]
            path_nodes = [nodes[nid] for nid in path_ids]
            true_dist = 0.0
            horiz_dist = 0.0
            vert_desc = 0.0
            bottleneck_w = 10.0
            all_passable = True

            for i in range(len(path_ids) - 1):
                e = edge_lookup[(path_ids[i], path_ids[i + 1])]
                true_dist += e.distance_m
                horiz_dist += e.horizontal_distance_m
                vert_desc += max(0.0, path_nodes[i].elev_msl_m - path_nodes[i + 1].elev_msl_m)
                bottleneck_w = min(bottleneck_w, e.edge_width_m)
                if not e.is_flood_passable:
                    all_passable = False

            euclid = round(
                math.hypot(ap_node.x_utm - src.x_utm, ap_node.y_utm - src.y_utm), 2
            )
            min_clr = min(n.height_above_water_m for n in path_nodes)
            exit_in_path = next((n for n in path_nodes if n.role == PointRole.EXIT), None)
            elev_gain = round(ap_node.elev_msl_m - src.elev_msl_m, 2)
            est_time = round(true_dist / max(0.3, walking_speed_mps), 1)
            routes.append(
                EvacuationRouteResult(
                    origin_id=src.node_id,
                    origin_label=src.label,
                    exit_id=exit_in_path.node_id if exit_in_path else None,
                    exit_label=exit_in_path.label if exit_in_path else None,
                    assembly_point_id=ap_node.node_id,
                    assembly_point_label=ap_node.label,
                    horizontal_distance_m=round(horiz_dist, 2),
                    vertical_descent_m=round(vert_desc, 2),
                    total_distance_m=round(true_dist, 2),
                    euclidean_distance_m=euclid,
                    estimated_time_sec=est_time,
                    elevation_gain_m=elev_gain,
                    bottleneck_width_m=round(bottleneck_w, 2),
                    min_clearance_above_water_m=round(min_clr, 2),
                    assembly_height_above_water_m=ap_node.height_above_water_m,
                    is_flood_passable=all_passable,
                    flood_risk=classify_flood_risk(ap_node.height_above_water_m),
                    routing_algorithm="A*",
                    path_node_ids=path_ids,
                    path_coords=[(n.lon, n.lat, n.elev_msl_m) for n in path_nodes],
                )
            )

    routes.sort(key=lambda r: (not r.is_flood_passable, r.total_distance_m))

    features: List[Dict[str, Any]] = []

    features.append(
        {
            "type": "Feature",
            "id": "campus_perimeter",
            "properties": {
                "feature_type": "campus_perimeter",
                "school_name": school_name,
                **(campus_dimensions or {}),
            },
            "geometry": mapping(campus_poly_wgs),
        }
    )

    for bid, b_poly, b_m in building_polys:
        features.append(
            {
                "type": "Feature",
                "id": bid,
                "properties": {"feature_type": "building", **b_m.model_dump()},
                "geometry": mapping(b_poly),
            }
        )

    for nid, n in nodes.items():
        props: Dict[str, Any] = {
            "feature_type": n.role.value,
            "node_id": nid,
            "label": n.label,
            "orthometric_height_m": n.elev_msl_m,
            "height_above_water_surface_m": n.height_above_water_m,
            "width_m": n.width_m,
            "floor_number": n.floor_number,
            "is_blocked": n.is_blocked,
            "flood_risk": classify_flood_risk(n.height_above_water_m).value,
        }
        if n.area_sqm is not None:
            props["area_sqm"] = n.area_sqm
        if n.capacity is not None:
            props["capacity_students"] = n.capacity
        features.append(
            {
                "type": "Feature",
                "id": nid,
                "properties": props,
                "geometry": {"type": "Point", "coordinates": [n.lon, n.lat, n.elev_msl_m]},
            }
        )

    features.append(
        {
            "type": "Feature",
            "id": "water_surface_ref",
            "properties": {"feature_type": "water_surface", **water_surface.model_dump()},
            "geometry": {
                "type": "Point",
                "coordinates": [
                    water_surface.nearest_lon,
                    water_surface.nearest_lat,
                    water_surface.water_surface_elevation_msl_m,
                ],
            },
        }
    )

    for idx, edge in enumerate(edges):
        na, nb = nodes[edge.src], nodes[edge.dst]
        features.append(
            {
                "type": "Feature",
                "id": f"edge_{idx+1:03d}",
                "properties": {
                    "feature_type": "walkway_edge",
                    "src": edge.src,
                    "dst": edge.dst,
                    "distance_m": edge.distance_m,
                    "horizontal_distance_m": edge.horizontal_distance_m,
                    "vertical_descent_m": edge.vertical_descent_m,
                    "edge_width_m": edge.edge_width_m,
                    "min_clearance_above_water_m": edge.min_clearance_above_water_m,
                    "is_flood_passable": edge.is_flood_passable,
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [na.lon, na.lat, na.elev_msl_m],
                        [nb.lon, nb.lat, nb.elev_msl_m],
                    ],
                },
            }
        )

    for idx, rt in enumerate(routes):
        features.append(
            {
                "type": "Feature",
                "id": f"evac_route_{idx+1:03d}",
                "properties": {
                    "feature_type": "evacuation_route",
                    "origin_id": rt.origin_id,
                    "origin_label": rt.origin_label,
                    "exit_id": rt.exit_id,
                    "assembly_point_id": rt.assembly_point_id,
                    "assembly_point_label": rt.assembly_point_label,
                    "horizontal_distance_m": rt.horizontal_distance_m,
                    "vertical_descent_m": rt.vertical_descent_m,
                    "total_distance_m": rt.total_distance_m,
                    "estimated_time_sec": rt.estimated_time_sec,
                    "elevation_gain_m": rt.elevation_gain_m,
                    "bottleneck_width_m": rt.bottleneck_width_m,
                    "min_clearance_above_water_m": rt.min_clearance_above_water_m,
                    "assembly_height_above_water_m": rt.assembly_height_above_water_m,
                    "is_flood_passable": rt.is_flood_passable,
                    "flood_risk": rt.flood_risk.value,
                    "routing_algorithm": rt.routing_algorithm,
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [list(c) for c in rt.path_coords],
                },
            }
        )

    geojson: Dict[str, Any] = {
        "type": "FeatureCollection",
        "name": "campus_graph",
        "metadata": {
            "school_name": school_name,
            "water_body": water_surface.water_body_name,
            "water_surface_elevation_msl_m": water_surface.water_surface_elevation_msl_m,
            "routing_algorithm": "A*",
            "total_routes": len(routes),
            "exits_count": len(exits_metrics) or len(exits),
            "assembly_points_count": len(assembly_metrics) or len(assemblies),
        },
        "features": features,
    }
    return routes, geojson


def generate_qgis_qml_style() -> str:
    return """<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.34" styleCategories="Symbology|Labeling">
  <renderer-v2 attr="feature_type" type="categorizedSymbol" symbollevels="0">
    <categories>
      <category value="campus_perimeter" label="Campus Perimeter" symbol="0" render="true"/>
      <category value="building" label="School Building" symbol="1" render="true"/>
      <category value="room_origin" label="Classroom / Floor Origin" symbol="2" render="true"/>
      <category value="exit" label="Exit Gate" symbol="3" render="true"/>
      <category value="assembly_point" label="Assembly Point" symbol="4" render="true"/>
      <category value="evacuation_route" label="Shortest Evacuation Route" symbol="5" render="true"/>
      <category value="water_surface" label="Nearest Water Surface" symbol="6" render="true"/>
    </categories>
    <symbols>
      <symbol name="0" type="fill"><layer class="SimpleFill"><prop k="color" v="52,152,219,35"/><prop k="outline_color" v="41,128,185,255"/><prop k="outline_width" v="0.8"/></layer></symbol>
      <symbol name="1" type="fill"><layer class="SimpleFill"><prop k="color" v="230,126,34,140"/><prop k="outline_color" v="192,57,43,255"/><prop k="outline_width" v="0.6"/></layer></symbol>
      <symbol name="2" type="marker"><layer class="SimpleMarker"><prop k="color" v="155,89,182,255"/><prop k="size" v="3.5"/></layer></symbol>
      <symbol name="3" type="marker"><layer class="SimpleMarker"><prop k="color" v="241,196,15,255"/><prop k="size" v="4"/></layer></symbol>
      <symbol name="4" type="marker"><layer class="SimpleMarker"><prop k="color" v="39,174,96,255"/><prop k="size" v="5"/></layer></symbol>
      <symbol name="5" type="line"><layer class="SimpleLine"><prop k="line_color" v="46,204,113,255"/><prop k="line_width" v="1.2"/></layer></symbol>
      <symbol name="6" type="marker"><layer class="SimpleMarker"><prop k="color" v="0,119,190,255"/><prop k="size" v="5"/></layer></symbol>
    </symbols>
  </renderer-v2>
</qgis>
"""
