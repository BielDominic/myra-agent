"""Runner de evals: mede sucesso/tempo/passos contra a API local autenticada.
Uso: python evals/run_evals.py [--dry-run]
Sem --dry-run executa tarefas reais no planner local.

Endurecido: o dataset é validado antes de qualquer execução (ids
únicos, campos obrigatórios, max_passos positivo) e uma tarefa que
falha (rede, timeout, resposta inválida) é registada como falha sem
derrubar as restantes — o relatório sai sempre completo.
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tasks.local_auth import auth_headers  # noqa: E402
from tasks.version import VERSION  # noqa: E402

TASKS_PATH = Path(__file__).parent / "reference_tasks.json"
API_URL = "http://127.0.0.1:8000/task_simple"


def validate_tasks(tasks):
    """Rejeita dataset malformado com erro claro (nada é executado)."""
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("reference_tasks.json deve ser uma lista não vazia")
    seen = set()
    for index, task in enumerate(tasks):
        if not isinstance(task, dict):
            raise ValueError(f"tarefa #{index} não é um objeto")
        for field in ("id", "objetivo", "esperado_contem"):
            if not str(task.get(field) or "").strip():
                raise ValueError(f"tarefa #{index} sem campo obrigatório: {field}")
        if task["id"] in seen:
            raise ValueError(f"id de tarefa duplicado: {task['id']}")
        seen.add(task["id"])
        max_passos = task.get("max_passos")
        if not isinstance(max_passos, int) or isinstance(max_passos, bool) \
                or max_passos <= 0:
            raise ValueError(
                f"tarefa {task['id']}: max_passos deve ser inteiro positivo")
        timeout = task.get("timeout_s", 600)
        if not isinstance(timeout, (int, float)) \
                or isinstance(timeout, bool) or timeout <= 0:
            raise ValueError(f"tarefa {task['id']}: timeout_s deve ser positivo")
        for opt in ("categoria", "nao_contem"):
            if opt in task and not str(task.get(opt) or "").strip():
                raise ValueError(f"tarefa {task['id']}: {opt} vazio")
    return tasks


def load_tasks(path=TASKS_PATH):
    return validate_tasks(json.loads(Path(path).read_text(encoding="utf-8")))


def _run_one(task, opener, headers):
    body = json.dumps({"objetivo": task["objetivo"],
                       "max_passos": task["max_passos"]}).encode()
    req = urllib.request.Request(
        API_URL, data=body, method="POST",
        headers={"Content-Type": "application/json", **headers})
    with opener(req, timeout=float(task.get("timeout_s", 600))) as response:
        data = json.loads(response.read().decode())
    if not isinstance(data, dict):
        raise ValueError(f"resposta inesperada da API: {type(data).__name__}")
    detail = str(data.get("resultado_final") or data.get("result") or "")
    steps = len(data.get("plano") or data.get("historico") or [])
    ok = task["esperado_contem"].lower() in detail.lower()
    proibido = str(task.get("nao_contem") or "").lower()
    if proibido and proibido in detail.lower():
        ok = False
        detail = f"contém texto proibido ({task['nao_contem']}): " + detail
    if steps > task["max_passos"]:
        ok = False
        detail = f"passos {steps} > max_passos {task['max_passos']}: " + detail
    return ok, steps, detail


def run_evals(tasks, dry_run=False, opener=None, headers_fn=None):
    opener = opener or urllib.request.urlopen
    headers = {} if dry_run else (headers_fn or auth_headers)()
    results = []
    for task in tasks:
        start = time.time()
        ok, steps, detail = None, 0, "dry-run"
        if not dry_run:
            try:
                ok, steps, detail = _run_one(task, opener, headers)
            except Exception as exc:  # uma falha não derruba a rodada
                ok, detail = False, f"{type(exc).__name__}: {exc}"
        results.append({"id": task["id"], "categoria": task.get("categoria", "geral"),
                        "ok": ok,
                        "segundos": round(time.time() - start, 3),
                        "passos": steps, "detalhe": detail[:200]})
    return {"dry_run": dry_run, "version": VERSION, "total": len(results),
            "sucessos": sum(1 for r in results if r["ok"]),
            "resultados": results}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--smoke", action="store_true",
                        help="só tarefas categoria=smoke (sem efeitos colaterais)")
    args = parser.parse_args(argv)
    try:
        tasks = load_tasks()
        if args.smoke:
            tasks = [t for t in tasks if t.get("categoria") == "smoke"]
            if not tasks:
                print(json.dumps({"erro": "nenhuma tarefa smoke"}, ensure_ascii=False))
                return 2
    except (OSError, ValueError) as exc:
        print(json.dumps({"erro": f"dataset de evals inválido: {exc}"},
                         ensure_ascii=False))
        return 2
    report = run_evals(tasks, dry_run=args.dry_run)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not args.dry_run and report["sucessos"] != report["total"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
