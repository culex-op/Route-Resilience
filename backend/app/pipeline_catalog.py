from __future__ import annotations

from typing import Any


def pipeline_payload() -> dict[str, Any]:
    """Static project metadata used by the dashboard pipeline lab."""

    return {
        "assets": {
            "satellite": "/static/assets/satellite.png",
            "mask": "/static/assets/road_mask.png",
            "occluded": "/static/assets/occluded_mask.png",
            "skeleton": "/static/assets/skeleton.png",
            "healed": "/static/assets/healed_graph.png",
        },
        "phases": [
            {
                "id": "segmentation",
                "title": "Phase I",
                "name": "Occlusion-Robust Segmentation",
                "goal": "Recover road masks under trees, shadows, vehicles, clouds, and urban clutter.",
                "methods": [
                    "Satellite tiling and contrast normalization",
                    "Synthetic canopy and shadow occlusion augmentation",
                    "Attention U-Net / DeepLab style segmentation",
                    "Dice, IoU, boundary, and centerline-aware losses",
                ],
            },
            {
                "id": "healing",
                "title": "Phase II",
                "name": "Skeletonization and Topological Healing",
                "goal": "Convert road pixels into a connected, routable graph.",
                "methods": [
                    "Morphological thinning to one-pixel centerlines",
                    "Endpoint and intersection extraction with 3x3 neighborhoods",
                    "MST and disjoint-set healing for logical road gaps",
                    "Angular alignment scoring for natural bridge candidates",
                ],
            },
            {
                "id": "analysis",
                "title": "Phase III",
                "name": "Criticality and Stress Testing",
                "goal": "Identify bottlenecks and quantify network degradation under local failure.",
                "methods": [
                    "Weighted shortest-path graph construction",
                    "Betweenness centrality for gatekeeper nodes",
                    "Global network efficiency before and after ablation",
                    "Resilience Index as the perturbed-to-baseline efficiency ratio",
                ],
            },
            {
                "id": "dashboard",
                "title": "Phase IV",
                "name": "Interactive Planning Dashboard",
                "goal": "Make the generated graph actionable for planners and emergency response teams.",
                "methods": [
                    "Criticality heatmap overlay",
                    "Manual node disable simulation",
                    "Rerouted path and travel-time impact",
                    "Scenario-ready web deployment",
                ],
            },
        ],
        "metrics": [
            {
                "name": "IoU and Dice",
                "description": "Segmentation accuracy with focus on occluded-road recall.",
            },
            {
                "name": "Connectivity Ratio",
                "description": "Increase in the largest connected component after graph healing.",
            },
            {
                "name": "Topological Accuracy",
                "description": "Shortest-path agreement against OSM or other road-vector baselines.",
            },
            {
                "name": "Length-Complete IoU",
                "description": "Relaxed road-pixel overlap inside a 3-5 pixel tolerance buffer.",
            },
        ],
    }

