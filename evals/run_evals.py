"""Runner de evals: mede sucesso/tempo/passos contra a API local autenticada.
Uso: python evals/run_evals.py [--dry-run]
Sem --dry-run executa tarefas reais no planner local.
"""
import argparse,json,sys,time,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tasks.local_auth import auth_headers
def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--dry-run',action='store_true'); args=parser.parse_args()
    tasks=json.loads((Path(__file__).parent/'reference_tasks.json').read_text(encoding='utf-8'))
    results=[]
    for task in tasks:
        start=time.time(); ok=False; steps=0; detail='dry-run'
        if not args.dry_run:
            body=json.dumps({'objetivo':task['objetivo'],'max_passos':task['max_passos']}).encode()
            req=urllib.request.Request('http://127.0.0.1:8000/task_simple',data=body,method='POST',
                headers={'Content-Type':'application/json',**auth_headers()})
            with urllib.request.urlopen(req,timeout=600) as response:
                data=json.loads(response.read().decode())
            detail=str(data.get('resultado_final') or data.get('result') or '')
            steps=len(data.get('plano') or data.get('historico') or [])
            ok=task['esperado_contem'].lower() in detail.lower()
        results.append({'id':task['id'],'ok':None if args.dry_run else ok,'segundos':round(time.time()-start,3),'passos':steps,'detalhe':detail[:200]})
    print(json.dumps({'dry_run':args.dry_run,'total':len(results),'sucessos':sum(1 for r in results if r['ok']),'resultados':results},ensure_ascii=False,indent=2))
if __name__=='__main__': main()
    if not args.dry_run and any(not r['ok'] for r in results): sys.exit(1)
