import unittest

from backend.app.config import GRAPH_PATH
from backend.app.graph_engine import GraphEngine


class GraphEngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = GraphEngine(GRAPH_PATH)

    def test_summary_uses_real_graph(self):
        summary = self.engine.summary()
        self.assertGreater(summary["nodes"], 100)
        self.assertGreater(summary["edges"], 100)
        self.assertGreater(summary["baselineEfficiency"], 0)

    def test_simulation_degrades_or_matches_efficiency(self):
        node = self.engine.top_bottlenecks(1)[0]["id"]
        result = self.engine.simulate(disabled_nodes=[node])
        self.assertLessEqual(result["resilienceIndex"], 1.0)
        self.assertIn(result["status"], {"stable", "strained", "critical"})

    def test_shortest_route_returns_polyline(self):
        nodes = self.engine.top_bottlenecks(8)
        result = self.engine.simulate(source=nodes[0]["id"], target=nodes[-1]["id"])
        self.assertTrue(result["baselineRoute"]["found"])
        self.assertGreater(len(result["baselineRoute"]["path"]), 1)


if __name__ == "__main__":
    unittest.main()

