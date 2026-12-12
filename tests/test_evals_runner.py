# -*- coding: utf-8 -*-
"""Evals endurecidos: dataset validado e falha por tarefa isolada."""
import importlib.util
import io
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "run_evals", ROOT / "evals" / "run_evals.py")
run_evals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run_evals)

TASK = {"id": "hora", "objetivo": "Que horas são?",
        "esperado_contem": "hora", "max_passos": 3}


class ValidateTasksTests(unittest.TestCase):
    def test_real_dataset_is_valid(self):
        tasks = run_evals.load_tasks()
        self.assertGreaterEqual(len(tasks), 10)

    def test_rejects_duplicate_ids(self):
        with self.assertRaisesRegex(ValueError, "duplicado"):
            run_evals.validate_tasks([TASK, dict(TASK)])

    def test_rejects_missing_fields_and_bad_max_passos(self):
        for bad in ({**TASK, "objetivo": " "},
                    {**TASK, "esperado_contem": ""},
                    {**TASK, "max_passos": 0},
                    {**TASK, "max_passos": "3"},
                    {**TASK, "max_passos": True}):
            with self.assertRaises(ValueError, msg=str(bad)):
                run_evals.validate_tasks([bad])
        with self.assertRaises(ValueError):
            run_evals.validate_tasks([])


class RunEvalsTests(unittest.TestCase):
    def test_dry_run_never_calls_api(self):
        def opener(*args, **kwargs):
            raise AssertionError("dry-run não pode chamar a API")
        report = run_evals.run_evals([TASK], dry_run=True, opener=opener)
        self.assertEqual(report["total"], 1)
        self.assertIsNone(report["resultados"][0]["ok"])

    def test_one_failure_does_not_kill_the_run(self):
        calls = []

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def opener(req, timeout=None):
            calls.append(req)
            if len(calls) == 1:
                raise OSError("backend desligado")
            return Response(json.dumps(
                {"resultado_final": "São 10 horas",
                 "plano": ["a", "b"]}).encode())

        tasks = [TASK, {**TASK, "id": "hora-2"}]
        report = run_evals.run_evals(tasks, opener=opener,
                                     headers_fn=lambda: {})
        self.assertEqual(report["total"], 2)
        self.assertEqual(report["sucessos"], 1)
        self.assertFalse(report["resultados"][0]["ok"])
        self.assertIn("OSError", report["resultados"][0]["detalhe"])
        self.assertTrue(report["resultados"][1]["ok"])
        self.assertEqual(report["resultados"][1]["passos"], 2)


if __name__ == "__main__":
    unittest.main()


class EvalsHardeningTests(unittest.TestCase):
    def _opener(self, payload):
        class Response(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *exc): return False
        return lambda req, timeout=None: Response(json.dumps(payload).encode())

    def test_steps_over_max_fails(self):
        task = {**TASK, "max_passos": 1}
        report = run_evals.run_evals([task], opener=self._opener(
            {"resultado_final": "hora", "plano": ["a", "b"]}),
            headers_fn=lambda: {})
        self.assertFalse(report["resultados"][0]["ok"])
        self.assertIn("max_passos", report["resultados"][0]["detalhe"])

    def test_nao_contem_fails_and_metadata_present(self):
        task = {**TASK, "nao_contem": "não tenho", "categoria": "smoke"}
        report = run_evals.run_evals([task], opener=self._opener(
            {"resultado_final": "hora, não tenho essa função", "plano": []}),
            headers_fn=lambda: {})
        self.assertFalse(report["resultados"][0]["ok"])
        self.assertEqual(report["resultados"][0]["categoria"], "smoke")
        self.assertTrue(report["version"])

    def test_rejects_bad_timeout(self):
        with self.assertRaises(ValueError):
            run_evals.validate_tasks([{**TASK, "timeout_s": 0}])

    def test_dataset_has_smoke_subset(self):
        tasks = run_evals.load_tasks()
        self.assertGreaterEqual(
            len([t for t in tasks if t.get("categoria") == "smoke"]), 3)
