"""Memória estruturada local e pesquisável (SQLite)."""
from __future__ import annotations
import os,sqlite3,time,unicodedata
from pathlib import Path
KINDS={'preferencia','projeto','decisao','tarefa','nota'}

def _norm(value):
    text=unicodedata.normalize('NFKD',str(value or '').lower())
    return ''.join(c for c in text if not unicodedata.combining(c))
def _path():
    configured=os.environ.get('MYRA_STRUCTURED_MEMORY_DB','').strip()
    if configured: return Path(configured).expanduser()
    base=os.environ.get('LOCALAPPDATA','').strip()
    return (Path(base)/'Myra' if base else Path.home()/'.local'/'share'/'myra')/'structured_memory.sqlite3'
def _connect():
    path=_path(); path.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(path); conn.row_factory=sqlite3.Row
    conn.execute('''CREATE TABLE IF NOT EXISTS memories(
      id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,title TEXT NOT NULL,
      content TEXT NOT NULL,source TEXT NOT NULL,created_at REAL NOT NULL,updated_at REAL NOT NULL)''')
    return conn
def remember(kind,title,content,source='manual'):
    kind=str(kind).strip().lower()
    if kind not in KINDS: raise ValueError(f'kind inválido: {kind}')
    if not str(title).strip() or not str(content).strip(): raise ValueError('title/content obrigatórios')
    now=time.time(); conn=_connect()
    try:
        cur=conn.execute('INSERT INTO memories(kind,title,content,source,created_at,updated_at) VALUES(?,?,?,?,?,?)',
                         (kind,str(title).strip(),str(content).strip(),str(source).strip() or 'manual',now,now))
        conn.commit(); return get(cur.lastrowid)
    finally: conn.close()
def get(memory_id):
    conn=_connect()
    try:
        row=conn.execute('SELECT * FROM memories WHERE id=?',(int(memory_id),)).fetchone()
        return dict(row) if row else None
    finally: conn.close()
def search(query='',kind=None,limit=20):
    limit=max(1,min(int(limit),100)); conn=_connect()
    try:
        sql='SELECT * FROM memories WHERE 1=1'; args=[]
        if kind: sql+=' AND kind=?'; args.append(str(kind).lower())
        sql+=' ORDER BY updated_at DESC'
        rows=[dict(row) for row in conn.execute(sql,args)]
        if query:
            # Busca sem acento e multi-palavra: "portugues brasil" acha
            # "Português do Brasil" (LIKE cru falhava e a memória parecia vazia).
            words=[_norm(w) for w in str(query).split() if w.strip()]
            rows=[r for r in rows if all(
                w in _norm(r['title']+' '+r['content']+' '+r['source']) for w in words)]
        return rows[:limit]
    finally: conn.close()
def context_for(objective,limit=5):
    # Uma só passagem pela tabela (antes: uma ligação+scan completo
    # por palavra do pedido, em cada turno de chat/planner).
    words=[_norm(w.strip('.,:;!?()[]{}"\'')) for w in str(objective).lower().split() if len(w)>3]
    if not words: return []
    conn=_connect()
    try:
        rows=[dict(row) for row in conn.execute('SELECT * FROM memories ORDER BY updated_at DESC')]
    finally: conn.close()
    scored=[]
    for row in rows:
        haystack=_norm(row['title']+' '+row['content']+' '+row['source'])
        hits=sum(1 for w in words if w in haystack)
        if hits: scored.append((-hits,row))
    scored.sort(key=lambda item:item[0])
    return [row for _hits,row in scored[:limit]]
