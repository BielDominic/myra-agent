import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def current_routes():
    routes = set()
    for relative in ("agent.py", "tasks/browser_bridge.py", "tasks/routes_phases.py", "tasks/routes_media.py"):
        tree = ast.parse((ROOT / relative).read_text(encoding="utf-8-sig", errors="replace"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in node.decorator_list:
                if (
                    isinstance(decorator, ast.Call)
                    and isinstance(decorator.func, ast.Attribute)
                    and decorator.func.attr in {"get", "post", "put", "patch", "delete"}
                    and decorator.args
                    and isinstance(decorator.args[0], ast.Constant)
                ):
                    routes.add(f"{decorator.func.attr.upper()} {decorator.args[0].value}")
    return routes

class RouteParitySnapshotTests(unittest.TestCase):
    def test_no_route_was_removed_or_renamed(self):
        expected = {
            line.strip()
            for line in (ROOT / "docs" / "parity-routes.txt").read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        # 108 rotas originais da linha de base + rotas novas da evolução.
        self.assertGreaterEqual(len(expected), 108)
        self.assertTrue(expected.issubset(current_routes()), sorted(expected - current_routes()))

if __name__ == "__main__":
    unittest.main()
