import ast
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def route_files():
    """agent.py + bridge + todos os routers extraídos tasks/routes_*.py.

    Varredura por glob (não lista fixa): extrair um novo bloco para
    tasks/routes_*.py não pode fazer rotas sumirem deste snapshot.
    """
    files = [ROOT / "agent.py", ROOT / "tasks" / "browser_bridge.py"]
    files += sorted((ROOT / "tasks").glob("routes_*.py"))
    return files


def current_routes():
    routes = []
    for path in route_files():
        tree = ast.parse(path.read_text(encoding="utf-8-sig", errors="replace"))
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
                    routes.append(
                        f"{decorator.func.attr.upper()} {decorator.args[0].value}")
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
        self.assertTrue(expected.issubset(set(current_routes())),
                        sorted(expected - set(current_routes())))

    def test_no_duplicate_route_registration(self):
        # Duplicar método+caminho sombreia a rota anterior no FastAPI
        # (a primeira vence) sem erro: paridade exige unicidade.
        duplicates = sorted(
            route for route, count in Counter(current_routes()).items()
            if count > 1)
        self.assertEqual(duplicates, [])

    def test_every_extracted_router_is_mounted_in_agent(self):
        # Um tasks/routes_*.py esquecido sem include_router em agent.py
        # passaria no snapshot de texto mas não existiria em runtime.
        agent = (ROOT / "agent.py").read_text(encoding="utf-8")
        for path in sorted((ROOT / "tasks").glob("routes_*.py")):
            self.assertIn(path.stem, agent,
                          f"{path.name} não é importado/incluído em agent.py")
            self.assertIn("include_router", agent)


if __name__ == "__main__":
    unittest.main()
