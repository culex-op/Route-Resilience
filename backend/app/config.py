from pathlib import Path
import os


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = PROJECT_ROOT / "frontend"
STATIC_DIR = Path(__file__).resolve().parent / "static"
ASSETS_DIR = STATIC_DIR / "assets"

GRAPH_PATH = Path(os.getenv("ROUTE_GRAPH_PATH", PROJECT_ROOT / "route_graph.json"))
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))

PIXEL_SIZE_METERS = float(os.getenv("PIXEL_SIZE_METERS", "10"))
DEFAULT_SPEED_KMPH = float(os.getenv("DEFAULT_SPEED_KMPH", "30"))

