from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any

import networkx as nx

from .config import DEFAULT_SPEED_KMPH, PIXEL_SIZE_METERS


@dataclass(frozen=True)
class RouteResult:
    found: bool
    nodes: list[str]
    path: list[list[float]]
    distance_pixels: float
    distance_meters: float
    travel_time_minutes: float
    message: str | None = None

    def to_payload(self) -> dict[str, Any]:
        return {
            "found": self.found,
            "nodes": self.nodes,
            "path": self.path,
            "distancePixels": self.distance_pixels,
            "distanceMeters": self.distance_meters,
            "travelTimeMinutes": self.travel_time_minutes,
            "message": self.message,
        }


class GraphEngine:
    """Loads the extracted road graph and performs resilience analytics."""

    def __init__(self, graph_path: Path):
        self.graph_path = Path(graph_path)
        self.raw_nodes: dict[str, dict[str, Any]] = {}
        self.raw_edges: list[dict[str, Any]] = []
        self._base_graph: nx.Graph | None = None
        self._centrality: dict[str, float] | None = None
        self._edge_lookup: dict[frozenset[str], dict[str, Any]] = {}
        self._baseline_efficiency: float | None = None
        self.load()

    def load(self) -> None:
        if not self.graph_path.exists():
            raise FileNotFoundError(f"Graph file not found: {self.graph_path}")

        data = json.loads(self.graph_path.read_text())
        self.raw_nodes = data.get("nodes", {})
        self.raw_edges = data.get("edges", [])
        self._base_graph = self._build_graph()
        self._centrality = None
        self._baseline_efficiency = None
        self._edge_lookup = {}

        for edge in self.raw_edges:
            source = edge["from"]
            target = edge["to"]
            length = self._path_length(edge.get("path", []))
            stored = {
                **edge,
                "lengthPixels": length,
                "lengthMeters": length * PIXEL_SIZE_METERS,
            }
            key = frozenset((source, target))
            if key not in self._edge_lookup or length < self._edge_lookup[key]["lengthPixels"]:
                self._edge_lookup[key] = stored

    @property
    def base_graph(self) -> nx.Graph:
        if self._base_graph is None:
            self._base_graph = self._build_graph()
        return self._base_graph

    @property
    def centrality(self) -> dict[str, float]:
        if self._centrality is None:
            self._centrality = nx.betweenness_centrality(
                self.base_graph,
                weight="weight",
                normalized=True,
            )
        return self._centrality

    @property
    def baseline_efficiency(self) -> float:
        if self._baseline_efficiency is None:
            self._baseline_efficiency = self.global_efficiency(self.base_graph)
        return self._baseline_efficiency

    def _build_graph(self, disabled_nodes: set[str] | None = None) -> nx.Graph:
        disabled_nodes = disabled_nodes or set()
        graph = nx.Graph()

        for node_id, attrs in self.raw_nodes.items():
            if node_id not in disabled_nodes:
                graph.add_node(node_id, **attrs)

        for index, edge in enumerate(self.raw_edges):
            source = edge["from"]
            target = edge["to"]
            if source in disabled_nodes or target in disabled_nodes:
                continue
            if source not in graph or target not in graph:
                continue

            length = self._path_length(edge.get("path", []))
            if length <= 0:
                length = self._node_distance(source, target)
            if length <= 0:
                length = 1.0

            attrs = {
                "id": index,
                "weight": length,
                "lengthPixels": length,
                "lengthMeters": length * PIXEL_SIZE_METERS,
                "path": edge.get("path", []),
            }

            if not graph.has_edge(source, target):
                graph.add_edge(source, target, **attrs)
            elif length < graph[source][target].get("weight", float("inf")):
                graph[source][target].update(attrs)

        return graph

    def _path_length(self, path: list[list[float]]) -> float:
        if len(path) < 2:
            return 0.0
        return sum(
            math.hypot(float(x2) - float(x1), float(y2) - float(y1))
            for (x1, y1), (x2, y2) in zip(path, path[1:])
        )

    def _node_distance(self, source: str, target: str) -> float:
        a = self.raw_nodes[source]
        b = self.raw_nodes[target]
        return math.hypot(float(b["x"]) - float(a["x"]), float(b["y"]) - float(a["y"]))

    def global_efficiency(self, graph: nx.Graph, normalizer_nodes: int | None = None) -> float:
        n = graph.number_of_nodes()
        if n < 2:
            return 0.0
        denominator_nodes = normalizer_nodes or n
        if denominator_nodes < 2:
            return 0.0

        total = 0.0
        for source, lengths in nx.all_pairs_dijkstra_path_length(graph, weight="weight"):
            for target, distance in lengths.items():
                if source != target and distance > 0:
                    total += 1.0 / distance
        return total / (denominator_nodes * (denominator_nodes - 1))

    def graph_payload(self) -> dict[str, Any]:
        centrality = self.centrality
        max_centrality = max(centrality.values()) if centrality else 1.0
        degrees = dict(self.base_graph.degree())
        components = self._component_index(self.base_graph)

        nodes = []
        for node_id, attrs in self.raw_nodes.items():
            score = float(centrality.get(node_id, 0.0))
            nodes.append(
                {
                    "id": node_id,
                    "x": float(attrs["x"]),
                    "y": float(attrs["y"]),
                    "active": bool(attrs.get("active", True)),
                    "centrality": score,
                    "criticality": score / max_centrality if max_centrality else 0,
                    "degree": int(degrees.get(node_id, 0)),
                    "component": components.get(node_id, -1),
                }
            )

        edges = []
        for index, edge in enumerate(self.raw_edges):
            source = edge["from"]
            target = edge["to"]
            path = edge.get("path", [])
            source_c = centrality.get(source, 0.0)
            target_c = centrality.get(target, 0.0)
            length = self._path_length(path)
            edges.append(
                {
                    "id": f"Edge_{index}",
                    "from": source,
                    "to": target,
                    "path": path,
                    "lengthPixels": length,
                    "lengthMeters": length * PIXEL_SIZE_METERS,
                    "criticality": ((source_c + target_c) / 2) / max_centrality
                    if max_centrality
                    else 0,
                }
            )

        return {
            "nodes": nodes,
            "edges": edges,
            "bounds": self.bounds(),
            "stats": self.summary(),
            "units": {
                "pixelSizeMeters": PIXEL_SIZE_METERS,
                "defaultSpeedKmph": DEFAULT_SPEED_KMPH,
            },
        }

    def summary(self) -> dict[str, Any]:
        graph = self.base_graph
        components = [len(c) for c in nx.connected_components(graph)]
        components.sort(reverse=True)
        total_length_m = sum(edge["lengthMeters"] for edge in self._edge_lookup.values())
        centrality = self.centrality
        max_centrality = max(centrality.values()) if centrality else 1.0
        high_risk = [
            node_id
            for node_id, score in centrality.items()
            if max_centrality and score / max_centrality >= 0.65
        ]

        return {
            "nodes": graph.number_of_nodes(),
            "edges": len(self.raw_edges),
            "simplifiedEdges": graph.number_of_edges(),
            "components": len(components),
            "largestComponentNodes": components[0] if components else 0,
            "largestComponentRatio": (components[0] / graph.number_of_nodes())
            if components and graph.number_of_nodes()
            else 0,
            "totalRoadLengthKm": total_length_m / 1000,
            "baselineEfficiency": self.baseline_efficiency,
            "highRiskNodes": len(high_risk),
            "topBottlenecks": self.top_bottlenecks(8),
        }

    def top_bottlenecks(self, limit: int = 10) -> list[dict[str, Any]]:
        max_centrality = max(self.centrality.values()) if self.centrality else 1.0
        ranked = sorted(self.centrality.items(), key=lambda item: item[1], reverse=True)
        result = []
        for node_id, score in ranked[:limit]:
            attrs = self.raw_nodes[node_id]
            result.append(
                {
                    "id": node_id,
                    "x": float(attrs["x"]),
                    "y": float(attrs["y"]),
                    "centrality": float(score),
                    "criticality": float(score / max_centrality if max_centrality else 0),
                    "degree": int(self.base_graph.degree(node_id)),
                }
            )
        return result

    def simulate(
        self,
        disabled_nodes: list[str] | set[str] | None = None,
        source: str | None = None,
        target: str | None = None,
        speed_kmph: float = DEFAULT_SPEED_KMPH,
    ) -> dict[str, Any]:
        disabled = {node for node in (disabled_nodes or []) if node in self.raw_nodes}
        graph = self._build_graph(disabled)
        current_efficiency = self.global_efficiency(
            graph,
            normalizer_nodes=self.base_graph.number_of_nodes(),
        )
        baseline_efficiency = self.baseline_efficiency
        resilience_index = (
            current_efficiency / baseline_efficiency if baseline_efficiency > 0 else 0.0
        )

        baseline_route = self.shortest_route(self.base_graph, source, target, speed_kmph)
        current_route = self.shortest_route(graph, source, target, speed_kmph)
        components = self._component_metrics(graph)

        travel_delta = None
        if baseline_route.found and current_route.found:
            travel_delta = (
                current_route.travel_time_minutes - baseline_route.travel_time_minutes
            )

        return {
            "disabledNodes": sorted(disabled),
            "baselineEfficiency": baseline_efficiency,
            "currentEfficiency": current_efficiency,
            "resilienceIndex": resilience_index,
            "components": components,
            "removedEdges": self._removed_edge_count(disabled),
            "baselineRoute": baseline_route.to_payload(),
            "currentRoute": current_route.to_payload(),
            "travelTimeDeltaMinutes": travel_delta,
            "status": self._scenario_status(resilience_index, components),
        }

    def shortest_route(
        self,
        graph: nx.Graph,
        source: str | None,
        target: str | None,
        speed_kmph: float = DEFAULT_SPEED_KMPH,
    ) -> RouteResult:
        if not source or not target:
            return RouteResult(False, [], [], 0.0, 0.0, 0.0, "Select source and target.")
        if source == target:
            attrs = self.raw_nodes.get(source, {"x": 0, "y": 0})
            return RouteResult(
                True,
                [source],
                [[float(attrs["x"]), float(attrs["y"])]],
                0.0,
                0.0,
                0.0,
                None,
            )
        if source not in graph or target not in graph:
            return RouteResult(False, [], [], 0.0, 0.0, 0.0, "A selected node is offline.")

        try:
            nodes = nx.shortest_path(graph, source, target, weight="weight")
        except nx.NetworkXNoPath:
            return RouteResult(False, [], [], 0.0, 0.0, 0.0, "No connected route remains.")

        distance_pixels = nx.shortest_path_length(graph, source, target, weight="weight")
        distance_meters = distance_pixels * PIXEL_SIZE_METERS
        speed_mpm = max(speed_kmph, 1.0) * 1000 / 60
        path = self._route_polyline(nodes)
        return RouteResult(
            True,
            nodes,
            path,
            distance_pixels,
            distance_meters,
            distance_meters / speed_mpm,
            None,
        )

    def stress_test(self, steps: int = 12) -> dict[str, Any]:
        steps = max(1, min(steps, 50))
        ranked_nodes = [item["id"] for item in self.top_bottlenecks(steps)]
        disabled: list[str] = []
        history = [
            {
                "step": 0,
                "disabledNode": None,
                "efficiency": self.baseline_efficiency,
                "resilienceIndex": 1.0,
                "largestComponentRatio": self.summary()["largestComponentRatio"],
                "components": self.summary()["components"],
            }
        ]

        for step, node_id in enumerate(ranked_nodes, 1):
            disabled.append(node_id)
            graph = self._build_graph(set(disabled))
            efficiency = self.global_efficiency(
                graph,
                normalizer_nodes=self.base_graph.number_of_nodes(),
            )
            components = self._component_metrics(graph)
            history.append(
                {
                    "step": step,
                    "disabledNode": node_id,
                    "efficiency": efficiency,
                    "resilienceIndex": efficiency / self.baseline_efficiency
                    if self.baseline_efficiency
                    else 0.0,
                    "largestComponentRatio": components["largestComponentRatio"],
                    "components": components["count"],
                }
            )

        return {"history": history, "disabledOrder": ranked_nodes}

    def bounds(self) -> dict[str, float]:
        xs = [float(attrs["x"]) for attrs in self.raw_nodes.values()]
        ys = [float(attrs["y"]) for attrs in self.raw_nodes.values()]
        return {
            "minX": min(xs) if xs else 0,
            "maxX": max(xs) if xs else 0,
            "minY": min(ys) if ys else 0,
            "maxY": max(ys) if ys else 0,
        }

    def _route_polyline(self, nodes: list[str]) -> list[list[float]]:
        route: list[list[float]] = []
        for source, target in zip(nodes, nodes[1:]):
            edge = self._edge_lookup.get(frozenset((source, target)))
            segment = edge.get("path", []) if edge else []
            if not segment:
                source_attrs = self.raw_nodes[source]
                target_attrs = self.raw_nodes[target]
                segment = [
                    [source_attrs["x"], source_attrs["y"]],
                    [target_attrs["x"], target_attrs["y"]],
                ]

            source_point = [self.raw_nodes[source]["x"], self.raw_nodes[source]["y"]]
            if segment and self._point_distance(segment[0], source_point) > self._point_distance(
                segment[-1], source_point
            ):
                segment = list(reversed(segment))

            if route and segment and route[-1] == segment[0]:
                route.extend(segment[1:])
            else:
                route.extend(segment)
        return [[float(x), float(y)] for x, y in route]

    def _point_distance(self, a: list[float], b: list[float]) -> float:
        return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))

    def _component_index(self, graph: nx.Graph) -> dict[str, int]:
        result = {}
        components = sorted(nx.connected_components(graph), key=len, reverse=True)
        for index, component in enumerate(components):
            for node in component:
                result[node] = index
        return result

    def _component_metrics(self, graph: nx.Graph) -> dict[str, Any]:
        sizes = sorted((len(component) for component in nx.connected_components(graph)), reverse=True)
        total = graph.number_of_nodes()
        return {
            "count": len(sizes),
            "largest": sizes[0] if sizes else 0,
            "largestComponentRatio": sizes[0] / total if sizes and total else 0.0,
            "isolatedNodes": sum(1 for _, degree in graph.degree() if degree == 0),
        }

    def _removed_edge_count(self, disabled_nodes: set[str]) -> int:
        return sum(
            1
            for edge in self.raw_edges
            if edge["from"] in disabled_nodes or edge["to"] in disabled_nodes
        )

    def _scenario_status(self, resilience_index: float, components: dict[str, Any]) -> str:
        if resilience_index < 0.55 or components["largestComponentRatio"] < 0.65:
            return "critical"
        if resilience_index < 0.78 or components["count"] > self.summary()["components"]:
            return "strained"
        return "stable"
