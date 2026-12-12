"""Servidor MCP local (stdio, JSON-RPC) sobre a API autenticada da Myra.

Ferramentas de leitura são livres para o escopo configurado; execução/PC
exigem MYRA_MCP_ALLOW_EXECUTE=1 / MYRA_MCP_ALLOW_PC=1 e confirmação explícita
no argumento `confirm=true`. O token local nunca é exposto ao cliente MCP.
"""
from __future__ import annotations
import json,os,sys,urllib.request
from tasks.local_auth import auth_headers
BASE=os.environ.get('MYRA_AGENT_URL','http://127.0.0.1:8000').rstrip('/')
TOOLS=[
 {'name':'myra_task_status','description':'Estado atual da tarefa','scope':'read','method':'GET','path':'/task_status','inputSchema':{'type':'object','properties':{}}},
 {'name':'myra_task_pending','description':'Tarefas retomáveis','scope':'read','method':'GET','path':'/task_pendentes?limite=20','inputSchema':{'type':'object','properties':{}}},
 {'name':'myra_memory_search','description':'Busca memória estruturada','scope':'read','method':'POST','path':'/memory/search','inputSchema':{'type':'object','properties':{'query':{'type':'string'}},'required':['query']}},
 {'name':'myra_run_task','description':'Executa objetivo no planner (requer confirmação)','scope':'execute','method':'POST','path':'/task_simple','inputSchema':{'type':'object','properties':{'objetivo':{'type':'string'},'confirm':{'type':'boolean'}},'required':['objetivo','confirm']}},
]
def _allowed(tool,args):
    if tool['scope']=='read': return True
    if tool['scope']=='execute': return os.environ.get('MYRA_MCP_ALLOW_EXECUTE')=='1' and args.get('confirm') is True
    if tool['scope']=='pc': return os.environ.get('MYRA_MCP_ALLOW_PC')=='1' and args.get('confirm') is True
    return False
def call_tool(name,args=None):
    args=args or {}
    tool=next((t for t in TOOLS if t['name']==name),None)
    if not tool: raise ValueError(f'ferramenta desconhecida: {name}')
    if not _allowed(tool,args): raise PermissionError('escopo/confirmação insuficientes para esta ferramenta MCP')
    payload={k:v for k,v in args.items() if k!='confirm'}
    data=None if tool['method']=='GET' else json.dumps(payload).encode()
    req=urllib.request.Request(BASE+tool['path'],data=data,method=tool['method'],
        headers={'Content-Type':'application/json',**auth_headers()})
    with urllib.request.urlopen(req,timeout=120) as response:
        return json.loads(response.read().decode())
def handle(message):
    method=message.get('method'); mid=message.get('id')
    if mid is None:
        return None  # notificação JSON-RPC (ex.: notifications/initialized): sem resposta
    try:
        if method=='initialize':
            result={'protocolVersion':'2024-11-05','capabilities':{'tools':{}},'serverInfo':{'name':'myra-local','version':'1.0.0'}}
        elif method=='tools/list':
            result={'tools':[{k:v for k,v in t.items() if k not in {'method','path','scope'}} for t in TOOLS]}
        elif method=='tools/call':
            params=message.get('params') or {}
            output=call_tool(params.get('name'),params.get('arguments') or {})
            result={'content':[{'type':'text','text':json.dumps(output,ensure_ascii=False)}]}
        elif method=='ping': result={}
        else: raise ValueError(f'método não suportado: {method}')
        return {'jsonrpc':'2.0','id':mid,'result':result}
    except Exception as exc:
        return {'jsonrpc':'2.0','id':mid,'error':{'code':-32000,'message':str(exc)}}
def main():
    for line in sys.stdin:
        if line.strip():
            response=handle(json.loads(line))
            if response is not None: print(json.dumps(response,ensure_ascii=False),flush=True)
if __name__=='__main__': main()
