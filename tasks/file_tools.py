# -*- coding: utf-8 -*-
"""Ferramentas de ficheiro para tarefas de código (conceitos do harness).

Inspirado nas capacidades ``tool-fs`` (``edit``/``apply_patch``),
``tool-fs-search`` (``glob``/``grep``) e ``fs-observation-policy``
(read-before-edit + guarda de versão) do DeepSeek Harness
(https://github.com/deepseek-ai/deepseek-harness, MIT) — reimplementado
no estilo da Myra, sem código copiado. Ver
docs/DEEPSEEK-HARNESS-INTEGRATION.md.

Porquê: a Myra só tinha ``write_file`` (reescrever o ficheiro inteiro).
Corrigir uma landing page obrigava o modelo local a regenerar o HTML
todo em cada passo — lento e propenso a timeout. ``edit_file`` troca um
trecho único e ``glob_files`` localiza ficheiros por padrão sem varrer
conteúdo. Tudo confinado ao workspace (symlinks que escapam são
recusados) e a escrita é atómica.
"""
from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

__all__ = ["edit_file", "glob_files", "hash_conteudo"]

MAX_TRECHO = 200_000
MAX_RESULTADOS_GLOB = 500


def hash_conteudo(texto: str) -> str:
    return hashlib.sha256(str(texto).encode("utf-8")).hexdigest()[:16]


def _confinado(workspace, caminho: str) -> Path:
    raiz = Path(workspace).expanduser().resolve(strict=False)
    destino = (raiz / str(caminho or "")).resolve(strict=False)
    try:
        destino.relative_to(raiz)
    except ValueError:
        raise ValueError(f"caminho fora do workspace: {caminho!r}") from None
    return destino


def edit_file(workspace, caminho: str, trecho_antigo: str,
              trecho_novo: str, hash_esperado: str = "") -> dict:
    """Substitui um trecho ÚNICO de um ficheiro do workspace.

    Erros honestos (sem escrever nada): ficheiro inexistente, trecho
    vazio, trecho não encontrado, trecho ambíguo (>1 ocorrência — pede
    mais contexto) ou ``hash_esperado`` diferente do conteúdo atual
    (o ficheiro mudou desde a leitura: reler antes de editar).
    """
    antigo = str(trecho_antigo or "")
    novo = str(trecho_novo if trecho_novo is not None else "")
    if not antigo:
        return {"status": "erro",
                "result": "trecho_antigo vazio: indique o texto exato a substituir."}
    if len(antigo) > MAX_TRECHO or len(novo) > MAX_TRECHO:
        return {"status": "erro",
                "result": f"trecho demasiado grande (máx. {MAX_TRECHO} caracteres); "
                          "divida a edição em trechos menores."}
    try:
        destino = _confinado(workspace, caminho)
    except ValueError as e:
        return {"status": "erro", "result": f"Acesso negado: {e}"}
    if not destino.is_file():
        return {"status": "erro",
                "result": f"Arquivo nao encontrado: {caminho} "
                          "(use write_file para criar, glob_files para localizar)."}
    bruto = destino.read_bytes()
    tinha_bom = bruto.startswith(b"\xef\xbb\xbf")
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {"status": "erro",
                "result": f"{caminho} não é texto UTF-8; edit_file não o edita."}
    hash_atual = hash_conteudo(texto)
    if hash_esperado and str(hash_esperado).strip() != hash_atual:
        return {"status": "erro",
                "result": (f"{caminho} mudou desde a leitura "
                           f"(hash atual {hash_atual}); leia de novo com "
                           "read_file antes de editar.")}
    ocorrencias = texto.count(antigo)
    if ocorrencias == 0:
        return {"status": "erro",
                "result": (f"trecho não encontrado em {caminho}; leia o ficheiro "
                           "com read_file e copie o trecho exato.")}
    if ocorrencias > 1:
        return {"status": "erro",
                "result": (f"trecho ambíguo em {caminho}: {ocorrencias} ocorrências; "
                           "inclua mais linhas de contexto para o tornar único.")}
    atualizado = texto.replace(antigo, novo, 1)
    dados = atualizado.encode("utf-8-sig" if tinha_bom else "utf-8")
    fd, tmp = tempfile.mkstemp(dir=str(destino.parent), prefix=".myra-edit-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(dados)
        os.replace(tmp, destino)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return {"status": "ok",
            "result": (f"Editado: {caminho} "
                       f"({len(antigo)} -> {len(novo)} caracteres no trecho; "
                       f"ficheiro com {len(atualizado)} caracteres)"),
            "hash": hash_conteudo(atualizado)}


def glob_files(workspace, padrao: str, limite: int = 100) -> dict:
    """Lista ficheiros do workspace que casam com um padrão glob.

    Ex.: ``**/*.html``, ``site/*.css``, ``*.py``. Padrões absolutos ou
    com ``..`` são recusados; resultados ordenados e limitados.
    """
    padrao = str(padrao or "").strip().replace("\\", "/")
    if not padrao:
        return {"status": "erro", "result": "padrao vazio (ex.: '**/*.html')."}
    if padrao.startswith("/") or ":" in padrao.split("/")[0] \
            or ".." in padrao.split("/"):
        return {"status": "erro",
                "result": f"padrao fora do workspace: {padrao!r}"}
    try:
        limite = max(1, min(int(limite or 100), MAX_RESULTADOS_GLOB))
    except (TypeError, ValueError):
        limite = 100
    raiz = Path(workspace).expanduser().resolve(strict=False)
    if not raiz.is_dir():
        return {"status": "ok", "result": "(workspace vazio)", "arquivos": []}
    encontrados = []
    for candidato in sorted(raiz.glob(padrao)):
        if len(encontrados) >= limite:
            break
        try:
            resolvido = candidato.resolve(strict=False)
            resolvido.relative_to(raiz)
        except (ValueError, OSError):
            continue  # symlink a escapar do workspace: nunca listar
        if resolvido.is_file():
            encontrados.append(resolvido.relative_to(raiz).as_posix())
    if not encontrados:
        return {"status": "ok",
                "result": f"Nenhum ficheiro casa com {padrao!r}.",
                "arquivos": []}
    return {"status": "ok",
            "result": f"{len(encontrados)} ficheiro(s):\n" + "\n".join(encontrados),
            "arquivos": encontrados}
