"""Linha do tempo consultável a partir do task_store existente."""
from __future__ import annotations
from tasks import task_store
def timeline(task_id):
    task=task_store.carregar_task(task_id)
    if not task: return None
    events=task_store.listar_eventos(task_id) if hasattr(task_store,'listar_eventos') else []
    steps=[]
    for index,item in enumerate(task.get('historico') or [],1):
        if isinstance(item,dict):
            steps.append({'passo':item.get('passo',index),'ferramenta':item.get('ferramenta') or item.get('tool'),
                          'resultado':item.get('resultado') or item.get('result'),'erro':item.get('erro') or item.get('error'),
                          'tempo':item.get('tempo') or item.get('duracao') or item.get('ts') or item.get('timestamp'),'args':item.get('args'),'ok':item.get('ok'),'motivo':item.get('motivo')})
        else: steps.append({'passo':index,'ferramenta':None,'resultado':str(item),'erro':None,'tempo':None})
    return {'task_id':task['task_id'],'objetivo':task['objetivo'],'estado':task['estado'],
            'criado_em':task['criado_em'],'terminado_em':task.get('terminado_em'),
            'resultado_final':task.get('resultado_final'),'erro':task.get('erro'),'passos':steps,'eventos':events}
