# -*- coding: utf-8 -*-
"""Mídias e Documentos: tudo o que a Myra gera fica acessível numa aba.

Fontes (confinadas ao workspace, sem symlink): ``documentos/`` (gerador
local, só itens marcados como da Myra), ``midias/``, ``imagens/``,
``audio/`` e ``video/``. Download e exclusão só dentro dessas pastas;
nome com caminho/traversal é recusado."""
from __future__ import annotations
import datetime, hashlib, mimetypes
from pathlib import Path

PASTAS = ("documentos", "midias", "imagens", "audio", "video",
          "uploads", "anexos", "youtube")
EXTS = {
    "documento": {".pdf", ".docx", ".md", ".txt", ".html", ".rtf", ".odt"},
    "planilha": {".xlsx", ".csv", ".ods"},
    "apresentacao": {".pptx", ".odp"},
    "imagem": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".bmp"},
    "audio": {".mp3", ".wav", ".ogg", ".m4a", ".flac"},
    "video": {".mp4", ".webm", ".mov", ".mkv"},
}
_TODAS = set().union(*EXTS.values())

def _tipo(sufixo):
    for tipo, exts in EXTS.items():
        if sufixo in exts:
            return tipo
    return "outro"

def _raiz(workspace) -> Path:
    raiz = Path(workspace).expanduser().resolve()
    raiz.mkdir(parents=True, exist_ok=True)
    return raiz

def pasta_midias(workspace) -> Path:
    """Pasta onde mídias geradas devem ser salvas (cria se faltar)."""
    p = _raiz(workspace) / "midias"
    p.mkdir(parents=True, exist_ok=True)
    return p

def _resolver(workspace, rel: str) -> Path:
    """Resolve 'pasta/arquivo' confinado; recusa traversal/symlink/fora."""
    rel = str(rel or "").replace("\\", "/").strip("/")
    partes = rel.split("/")
    if len(partes) != 2 or partes[0] not in PASTAS or not partes[1] \
            or partes[1] in (".", ".."):
        raise ValueError("arquivo inválido")
    raiz = _raiz(workspace)
    pasta = raiz / partes[0]
    if pasta.is_symlink():
        raise ValueError("pasta inválida")
    caminho = pasta / partes[1]
    if caminho.is_symlink() or caminho.resolve().parent != pasta.resolve():
        raise ValueError("arquivo inválido")
    if caminho.suffix.lower() not in _TODAS:
        raise ValueError("tipo de arquivo não suportado na biblioteca")
    return caminho

def listar(workspace) -> list[dict]:
    raiz = _raiz(workspace)
    itens = []
    for nome_pasta in PASTAS:
        pasta = raiz / nome_pasta
        if not pasta.is_dir() or pasta.is_symlink():
            continue
        for caminho in pasta.iterdir():
            if caminho.is_symlink() or not caminho.is_file():
                continue
            sufixo = caminho.suffix.lower()
            if sufixo not in _TODAS:
                continue
            if nome_pasta == "documentos":
                # só documentos gerados pela Myra (marcador), não alheios
                from tasks import local_documents as _docs
                if not _docs._eh_da_myra(caminho):
                    continue
            st = caminho.stat()
            itens.append({
                "nome": caminho.name, "pasta": nome_pasta,
                "caminho": f"{nome_pasta}/{caminho.name}",
                "tipo": _tipo(sufixo), "bytes": st.st_size,
                "mime": mimetypes.guess_type(caminho.name)[0] or "application/octet-stream",
                "modificado_em": datetime.datetime.fromtimestamp(
                    st.st_mtime, datetime.timezone.utc).isoformat(timespec="seconds"),
                "_mtime": st.st_mtime})
    itens.sort(key=lambda i: i["_mtime"], reverse=True)
    for i in itens:
        del i["_mtime"]
    return itens

def caminho_download(workspace, rel: str) -> Path:
    caminho = _resolver(workspace, rel)
    if not caminho.is_file():
        raise FileNotFoundError("arquivo não encontrado")
    return caminho

def excluir(workspace, rel: str) -> dict:
    caminho = _resolver(workspace, rel)
    if not caminho.is_file():
        raise FileNotFoundError("arquivo não encontrado")
    nome = caminho.name
    caminho.unlink()
    return {"excluido": f"{caminho.parent.name}/{nome}"}


def save_generated(data: bytes, filename: str, tipo: str = "imagem") -> dict:
    """Salva mídia gerada (ex.: ComfyUI) em workspace/midias."""
    from tasks import user_data
    pasta = pasta_midias(user_data.workspace_dir())
    nome = Path(str(filename or "myra.png")).name
    if Path(nome).suffix.lower() not in _TODAS:
        nome += ".png"
    destino = pasta / nome
    n = 1
    while destino.exists():
        destino = pasta / (Path(nome).stem + "-" + str(n) + Path(nome).suffix)
        n += 1
    destino.write_bytes(data)
    return {"nome": destino.name, "rel": "midias/" + destino.name,
            "tipo": tipo, "bytes": len(data)}
