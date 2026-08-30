# Route Resilience

Production-ready dashboard for occlusion-robust road extraction, topological graph healing, criticality analysis, and network stress testing.

The project now turns the notebook work into a deployable frontend + backend application:

- Interactive criticality heatmap over the extracted road graph.
- Manual node disable simulation for floods, accidents, or construction closures.
- Weighted shortest-path rerouting with travel-time impact.
- Resilience Index based on global network efficiency after node ablation.
- Pipeline lab showing satellite imagery, road masks, occlusions, skeletons, and healed graph overlays.
- Optional Attention + ASPP U-Net module for training/inference integration.

## Project Structure

```text
backend/
  app/
    server.py              # Python API + static frontend server
    graph_engine.py        # NetworkX graph, centrality, routing, stress tests
    pipeline_catalog.py    # Dashboard metadata for the project phases
    ml/attention_unet.py   # Optional TensorFlow model and centerline loss
    static/assets/         # Generated demo imagery used by the frontend
frontend/
  index.html
  styles.css
  app.js                  # Vanilla SPA, no external CDN required
scripts/
  prepare_demo_assets.py  # Regenerates PNG previews from TIFF data
tests/
  test_graph_engine.py
route_graph.json          # Extracted routable graph
UNET.ipynb                # Original research notebook
```

## Run Locally

Use the existing virtual environment:

```bash
.venv/bin/python -m backend.app.server
```

Open:

```text
http://127.0.0.1:8000
```

Run tests:

```bash
.venv/bin/python -m unittest discover -s tests
```

Regenerate demo image assets from the TIFF patch:

```bash
MPLCONFIGDIR=/private/tmp .venv/bin/python scripts/prepare_demo_assets.py
```

## API

```text
GET  /api/health
GET  /api/graph
GET  /api/summary
GET  /api/pipeline
GET  /api/stress-test?steps=12
POST /api/simulate
```

Example simulation body:

```json
{
  "disabledNodes": ["Node_132", "Node_487"],
  "source": "Node_132",
  "target": "Node_40",
  "speedKmph": 30
}
```

## Deploy

Build and run with Docker:

```bash
docker build -t route-resilience .
docker run -p 8000:8000 route-resilience
```

The Docker image intentionally excludes the large raw `data/`, `dataset/`, and `UNET.ipynb` files. Runtime only needs `route_graph.json`, the backend, frontend, and generated assets.

For platforms such as Render, Railway, Fly.io, or a VM, use:

```bash
python -m backend.app.server
```

Set `PORT` if the platform injects a port:

```bash
PORT=10000 HOST=0.0.0.0 python -m backend.app.server
```

## ML Integration

The deployable dashboard does not require TensorFlow at runtime. The optional model is isolated in `backend/app/ml/attention_unet.py`:

- `build_attention_unet()` builds the Attention + ASPP U-Net.
- `centerline_dice_loss()` keeps the topology-aware loss from the notebook.

When trained weights are available, add an inference service that loads the model, writes a predicted mask, runs skeletonization/healing, and exports a fresh `route_graph.json`.

## Evaluation Targets

- IoU and Dice for segmentation quality.
- Occlusion recall for roads under shadows, trees, vehicles, and cloud cover.
- Connectivity ratio after topological healing.
- Topological accuracy against OSM/vector baselines.
- Resilience Index after critical node ablation.
