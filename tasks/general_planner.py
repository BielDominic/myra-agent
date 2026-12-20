# -*- coding: utf-8 -*-
"""Planejador geral de tarefa complexa sobre o executor determinístico.

Decompõe um objetivo livre em passos verificáveis e executa-os um a um
sobre o executor por papel já existente (``tasks.multiagent_executor``),
sem inventar ferramentas nem fingir sucesso:

- **Decomposição** por heurística determinística pt-BR/en (cláusulas com
  verbos conhecidos: ler/escrever/listar/procurar/criar pasta/mover/
  apagar/notas/memória/hora/revisar) ou por ``decider`` injetável de
  modelo — callable ``(objetivo, contexto) -> [passos]`` ou
  ``{"passos": [...]}``. Cláusula não reconhecida ou passo inválido
  levanta ``PlanoInvalido`` com os motivos; nada é persistido nem
  substituído por um passo fictício.
- **Cada passo** tem papel, ferramenta real (tem de estar no escopo do
  papel em ``ROLE_SCOPES``; a presença no registo é confirmada na
  execução), ``args`` JSON, critério(s) de verificação estruturados e
  ``depende_de`` (por omissão, cadeia sequencial). Args podem referir o
  resultado de um passo anterior com ``{"$resultado_de": "passo-1"}``.
- **Sem rede por padrão** (ferramentas web/browser/youtube/email/
  telegram/clima são recusadas no plano salvo ``allow_network=True``) e
  **sem código arbitrário** (``code_run``/``run_python``/
  ``code_run_file``/``code_test``/``code_benchmark``/
  ``rea_analyze_javascript`` são sempre recusados aqui).
- **Execução com checkpoints** persistidos atomicamente em
  ``<workspace>/.myra-general-planner/<plan_id>/checkpoint.json``
  (workspace confinado: sem raiz/home, caminhos de arquivo relativos
  sem ``..``/absolutos, links simbólicos recusados na verificação).
- **Steering em ponto seguro**: ``steer`` persiste a orientação numa
  fila; ela só é aplicada entre passos. Formas executáveis:
  ``{"adicionar_passo": {...}}``, ``{"substituir_args": {"passo": id,
  "args": {...}}}``, ``{"substituir_verificacao": {...}}``,
  ``{"remover_passo": id}`` e texto ``"adicionar passo: ler o arquivo
  x.txt"``. Alterar um passo já verificado invalida esse passo e os
  dependentes (a evidência antiga deixa de valer). Texto sem padrão
  reconhecido fica registado como nota NÃO aplicada — nunca fingido.
- **Interrupção reconhecida e retomada**: ``interrupt`` (ou Ctrl-C)
  para no próximo ponto seguro com o checkpoint salvo; a retomada avisa
  explicitamente, confirma a evidência/fingerprint dos passos
  verificados e continua sem repetir nenhum passo verificado.
- **Pausar/cancelar reais**: ``pause``/``cancel`` (aliases
  ``pausar``/``cancelar``) persistem o pedido em ficheiro próprio
  (``pausa.json``/``cancelamento.json``, com ``origem`` em
  chat/voz/widget/telegram), por isso funcionam de outro
  processo/instância durante o ``execute``: o executor para no
  próximo ponto seguro entre passos, sem o pedido ser sobrescrito
  pelos checkpoints dele. Pausar plano que não está a executar marca
  logo ``pausada``; a retomada continua sem repetir passo verificado.
  Cancelar é terminal: status ``cancelada``, passos não verificados
  ficam ``cancelado``, ``execute`` posterior devolve o resumo
  ``cancelada`` sem executar nada e só um ``plan`` novo substitui.
  Cancelar (ou pausar) plano ``concluida`` levanta ``ErroPlanejador``.
- **Aprovações**: ferramenta sensível/destrutiva segue exatamente a
  semântica de ``multiagent_executor`` (caixa de aprovações, vínculo
  ferramenta+args por hash, retoma só a ação aprovada; rejeitada não
  executa). Estado ``aguardando_aprovacao`` enquanto pendente.
- **Conclusão só com evidência**: um passo só fica ``verificado`` se
  todos os seus critérios passarem após a execução; o plano só fica
  ``concluida`` com todos os passos verificados e a evidência de cada
  um registada. Falha de verificação => ``verificacao_falhou``.

API para rotas futuras (aliases pt-BR entre parênteses)::

    planner = GeneralPlanner(workspace, registry=None, decider=None)
    estado = planner.plan("ler o arquivo a.txt; depois escrever b.txt")
    estado = planner.execute()          # ou execute(limite_passos=1)
    estado = planner.state()
    planner.steer({"adicionar_passo": {...}})   # (orientar)
    planner.interrupt("interrupção pedida")     # (interromper)
    planner.pause(origem="widget")              # (pausar) -> resumo
    planner.cancel(origem="chat")               # (cancelar) -> resumo
    # pause/cancel aceitam (motivo="...", origem="chat|voz|widget|"
    # "telegram") e devolvem o resumo do plano; durante execute de
    # outra instância o resumo traz pausa_solicitada/
    # cancelamento_solicitado e o status só muda no ponto seguro.
    # retomar noutro processo/instância:
    GeneralPlanner(workspace, plan_id=estado["plan_id"]).execute()

``registry=None`` usa o registo real do planner e a caixa de
aprovações real (via ``RoleExecutor``); injetar ``registry``/
``approval_request``/``approval_status`` é para testes e integração.

Limites honestos: a heurística cobre apenas os padrões acima (objetivo
livre fora deles precisa do ``decider``); o resultado guardado por
passo é truncado a 2000 caracteres pelo executor (a verificação de
arquivo relê o disco inteiro, a de resultado vê esse excerto); as
ferramentas reais de arquivo confinam-se ao workspace global da Myra,
por isso quem integra deve passar aqui esse mesmo workspace para a
verificação de arquivo reler onde a ferramenta escreveu; não há lock
entre processos — um executor de cada vez por plano.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import unicodedata
import uuid
from pathlib import Path

from tasks.multiagent import PermissionDenied, WaitingApproval, WaitingExecutor
from tasks.multiagent_executor import (
    ROLE_SCOPES, SENSITIVE_TOOLS, RoleExecutor, needs_approval, tool_allowed)

__all__ = [
    "GeneralPlanner", "PlanoInvalido", "ErroPlanejador",
    "CheckpointCorrompido", "decompor_objetivo", "validar_passos",
    "FERRAMENTAS_REDE", "FERRAMENTAS_CODIGO_ARBITRARIO",
    "TIPOS_VERIFICACAO", "ORIGENS_CONTROLE",
]

ESTADO_DIR = ".myra-general-planner"
CHECKPOINT = "checkpoint.json"
ORIENTACOES_DIR = "orientacoes"
INTERRUPCAO = "interrupcao.json"
PAUSA = "pausa.json"
CANCELAMENTO = "cancelamento.json"
PONTEIRO = "ultimo.json"

# Origem registada nos pedidos de pausar/cancelar (quem pediu).
ORIGENS_CONTROLE = frozenset({"chat", "voz", "widget", "telegram"})
_ALIASES_ORIGEM = {
    "painel": "widget", "plataforma": "widget", "ui": "widget",
    "utilizador": "chat", "usuario": "chat", "user": "chat",
    "voice": "voz", "audio": "voz", "áudio": "voz",
}

# Execução de código arbitrário nunca entra num plano geral.
FERRAMENTAS_CODIGO_ARBITRARIO = frozenset({
    "code_run", "run_python", "code_run_file", "code_test",
    "code_benchmark", "rea_analyze_javascript",
})
_PREFIXOS_REDE = ("web_", "browser_", "youtube_", "email_", "telegram_")
FERRAMENTAS_REDE_EXTRA = frozenset({
    "search_google", "search_google_structured", "get_weather",
    "get_current_url", "read_page_structured",
})
# Chaves de args que são caminhos: têm de ficar confinados ao workspace.
_CHAVES_CAMINHO = {"caminho", "origem", "destino", "path", "arquivo",
                   "file", "filepath"}

TIPOS_VERIFICACAO = (
    "resultado_nao_vazio", "resultado_contem", "resultado_nao_contem",
    "resultado_minimo_caracteres", "caminho_existe", "arquivo_ausente",
    "arquivo_contem", "arquivo_nao_vazio", "arquivo_json_valido",
)


def _eh_rede(ferramenta: str) -> bool:
    return ferramenta.startswith(_PREFIXOS_REDE) \
        or ferramenta in FERRAMENTAS_REDE_EXTRA


# Só para documentação/introspeção: nomes conhecidos tratados como rede.
FERRAMENTAS_REDE = frozenset(
    t for escopo in ROLE_SCOPES.values() for t in escopo if _eh_rede(t))


class ErroPlanejador(Exception):
    """Erro base do planejador geral."""


class PlanoInvalido(ErroPlanejador):
    """Objetivo/passos inválidos; ``motivos`` lista cada problema."""

    def __init__(self, motivos):
        self.motivos = [str(m) for m in motivos]
        super().__init__("; ".join(self.motivos))


class CheckpointCorrompido(ErroPlanejador):
    """Checkpoint existente mas ilegível; nunca sobrescrito em silêncio."""


def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto)
                   if not unicodedata.combining(c))


def _sha(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _json_ok(valor) -> bool:
    try:
        json.dumps(valor, ensure_ascii=False)
        return True
    except (TypeError, ValueError):
        return False


def _caminho_relativo_ok(valor) -> bool:
    if not isinstance(valor, str) or not valor.strip():
        return False
    caminho = Path(valor)
    return not caminho.is_absolute() and ".." not in caminho.parts \
        and not re.match(r"^[A-Za-z]:[\\/]", valor)


# ------------------------------------------------------------ validação
def _normalizar_verificacao(bruta, rotulo, motivos) -> list[dict]:
    if bruta is None:
        motivos.append(f"{rotulo}: falta critério de verificação")
        return []
    itens = bruta if isinstance(bruta, list) else [bruta]
    if not itens:
        motivos.append(f"{rotulo}: verificação vazia")
        return []
    saida = []
    for item in itens:
        if isinstance(item, str):
            item = {"tipo": item}
        if not isinstance(item, dict) or item.get("tipo") not in TIPOS_VERIFICACAO:
            motivos.append(
                f"{rotulo}: tipo de verificação desconhecido "
                f"{(item or {}).get('tipo')!r} (válidos: "
                f"{', '.join(TIPOS_VERIFICACAO)})")
            continue
        tipo = item["tipo"]
        limpo = {"tipo": tipo}
        if tipo in ("resultado_contem", "resultado_nao_contem",
                    "arquivo_contem"):
            texto = str(item.get("texto") or "")
            if not texto:
                motivos.append(f"{rotulo}: verificação {tipo} exige 'texto'")
                continue
            limpo["texto"] = texto[:2000]
        if tipo == "resultado_minimo_caracteres":
            try:
                minimo = int(item.get("minimo"))
            except (TypeError, ValueError):
                motivos.append(f"{rotulo}: verificação {tipo} exige 'minimo'")
                continue
            if minimo < 1:
                motivos.append(f"{rotulo}: 'minimo' deve ser >= 1")
                continue
            limpo["minimo"] = minimo
        if tipo in ("caminho_existe", "arquivo_ausente", "arquivo_contem",
                    "arquivo_nao_vazio", "arquivo_json_valido"):
            caminho = item.get("caminho") or item.get("path")
            if not _caminho_relativo_ok(caminho):
                motivos.append(
                    f"{rotulo}: verificação {tipo} exige 'caminho' "
                    "relativo confinado ao workspace")
                continue
            limpo["caminho"] = caminho
        saida.append(limpo)
    return saida


def _refs_resultado(valor, refs):
    if isinstance(valor, dict):
        if set(valor) == {"$resultado_de"}:
            refs.append(str(valor["$resultado_de"]))
        else:
            for v in valor.values():
                _refs_resultado(v, refs)
    elif isinstance(valor, list):
        for v in valor:
            _refs_resultado(v, refs)


def validar_passos(passos_brutos, *, scopes=None, allow_network=False,
                   max_passos=20, ids_existentes=()) -> list[dict]:
    """Valida/normaliza passos (heurística ou decider). Levanta
    ``PlanoInvalido`` com todos os motivos; nunca corrige em silêncio
    ferramenta/papel inventados."""
    scopes = ROLE_SCOPES if scopes is None else scopes
    motivos: list[str] = []
    if not isinstance(passos_brutos, list) or not passos_brutos:
        raise PlanoInvalido(["plano sem passos"])
    if len(passos_brutos) > max_passos:
        motivos.append(f"plano com {len(passos_brutos)} passos excede o "
                       f"limite de {max_passos}")
    passos, ids = [], set(ids_existentes)
    for i, bruto in enumerate(passos_brutos):
        rotulo = f"passo {i + 1}"
        if not isinstance(bruto, dict):
            motivos.append(f"{rotulo}: não é um objeto")
            continue
        if bruto.get("id"):
            pid = str(bruto["id"]).strip()
        else:
            n = 1
            while f"passo-{n}" in ids:
                n += 1
            pid = f"passo-{n}"
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", pid):
            motivos.append(f"{rotulo}: id inválido {pid!r}")
            continue
        if pid in ids:
            motivos.append(f"{rotulo}: id duplicado {pid!r}")
            continue
        papel = str(bruto.get("papel") or bruto.get("role") or "").strip()
        ferramenta = str(bruto.get("ferramenta") or bruto.get("tool")
                         or "").strip()
        args = bruto.get("args", bruto.get("argumentos", {}))
        titulo = str(bruto.get("titulo") or bruto.get("title")
                     or f"{ferramenta} ({papel})").strip()[:200]
        if papel not in scopes:
            motivos.append(f"{rotulo} ({pid}): papel desconhecido {papel!r} "
                           f"(válidos: {', '.join(sorted(scopes))})")
        if not ferramenta:
            motivos.append(f"{rotulo} ({pid}): falta ferramenta")
        elif ferramenta in FERRAMENTAS_CODIGO_ARBITRARIO:
            motivos.append(f"{rotulo} ({pid}): '{ferramenta}' executa "
                           "código arbitrário e não entra no planejador geral")
        elif _eh_rede(ferramenta) and not allow_network:
            motivos.append(f"{rotulo} ({pid}): '{ferramenta}' usa rede e "
                           "a rede está desativada (allow_network=False)")
        elif papel in scopes and not tool_allowed(papel, ferramenta, scopes):
            motivos.append(f"{rotulo} ({pid}): ferramenta '{ferramenta}' "
                           f"fora do escopo do papel '{papel}'")
        if not isinstance(args, dict) or not _json_ok(args):
            motivos.append(f"{rotulo} ({pid}): args devem ser objeto JSON")
            args = {}
        for chave, valor in args.items():
            if chave in _CHAVES_CAMINHO and isinstance(valor, str) \
                    and valor != "." and not _caminho_relativo_ok(valor):
                motivos.append(f"{rotulo} ({pid}): caminho fora do "
                               f"workspace em args.{chave}: {valor!r}")
        verificacao = _normalizar_verificacao(
            bruto.get("verificacao", bruto.get("verify",
                                               bruto.get("criterio"))),
            f"{rotulo} ({pid})", motivos)
        depende = bruto.get("depende_de", bruto.get("depends_on"))
        if depende is None:  # omissão = cadeia sequencial
            depende = [passos[-1]["id"]] if passos else []
        elif isinstance(depende, str):
            depende = [depende]
        elif not isinstance(depende, list):
            motivos.append(f"{rotulo} ({pid}): depende_de deve ser lista")
            depende = []
        depende = [str(d) for d in depende]
        refs: list[str] = []
        _refs_resultado(args, refs)
        for ref in refs:
            if ref not in depende:
                depende.append(ref)
        ids.add(pid)
        passos.append({
            "id": pid, "titulo": titulo, "papel": papel,
            "ferramenta": ferramenta, "args": args,
            "verificacao": verificacao, "depende_de": depende,
            "estado": "pendente", "tentativas": 0, "execucoes": 0,
            "resultado": None, "erro": None, "evidencia": None,
            "pending_action": None, "approval_id": None,
        })
    conhecidos = ids
    for passo in passos:
        for dep in passo["depende_de"]:
            if dep == passo["id"]:
                motivos.append(f"passo {passo['id']}: depende de si próprio")
            elif dep not in conhecidos:
                motivos.append(f"passo {passo['id']}: dependência "
                               f"desconhecida {dep!r}")
    # Ciclos (Kahn sobre os passos novos; ids existentes são folhas).
    restantes = {p["id"]: {d for d in p["depende_de"]
                           if d in {q["id"] for q in passos}}
                 for p in passos}
    while restantes:
        livres = [pid for pid, deps in restantes.items() if not deps]
        if not livres:
            motivos.append("dependências em ciclo: "
                           + ", ".join(sorted(restantes)))
            break
        for pid in livres:
            del restantes[pid]
            for deps in restantes.values():
                deps.discard(pid)
    if motivos:
        raise PlanoInvalido(motivos)
    for passo in passos:
        passo["fingerprint"] = _fingerprint(passo)
    return passos


def _fingerprint(passo: dict) -> str:
    base = {k: passo.get(k) for k in
            ("papel", "ferramenta", "args", "verificacao", "depende_de")}
    return _sha(json.dumps(base, sort_keys=True, ensure_ascii=False,
                           default=str))


# ------------------------------------------------------- decomposição
_QUOTED = re.compile(r'"([^"]+)"|\'([^\']+)\'|`([^`]+)`')
_ARQUIVO = re.compile(r"(?<![\w./-])([\w./-]+\.[A-Za-z0-9]{1,8})(?![\w-])")
_PASTA = re.compile(r"(?:pasta|diretorio|diretório|folder|directory)\s+"
                    r"([\w./-]+)", re.IGNORECASE)


def _citado(texto: str):
    m = _QUOTED.search(texto)
    if not m:
        return None
    return next(g for g in m.groups() if g is not None)


def _nome_arquivo(texto: str, excluir=()):
    citado = _citado(texto)
    if citado and ("/" in citado or "." in citado) \
            and citado not in excluir:
        return citado.strip()
    for m in _ARQUIVO.finditer(texto):
        if m.group(1) not in excluir:
            return m.group(1)
    return None


def _clausulas(objetivo: str) -> list[str]:
    texto = str(objetivo or "").strip()
    partes = []
    for linha in re.split(r"[\n;]+", texto):
        linha = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", linha).strip()
        if not linha:
            continue
        pedacos = re.split(
            r"\s+(?:e\s+depois|depois|em\s+seguida|a\s+seguir|and\s+then|"
            r"then|after\s+that)\s+", linha, flags=re.IGNORECASE)
        for pedaco in pedacos:
            pedaco = re.sub(
                r"^(?:e\s+depois|depois|em\s+seguida|a\s+seguir|"
                r"and\s+then|then|after\s+that)\s+", "",
                pedaco.strip(" ."), flags=re.IGNORECASE)
            if pedaco:
                partes.append(pedaco)
    return partes


def _passo_heuristico(clausula: str, anterior_id, motivos):
    """Um passo (ou dois, p/ revisar arquivo) ou None + motivo."""
    t = clausula.strip()
    baixo = _sem_acentos(t.casefold())

    def tem(*verbos):
        return any(re.search(rf"\b{v}\b", baixo) for v in verbos)

    def falta(o_que):
        motivos.append(f"cláusula {t!r}: {o_que}")
        return None

    # Rede explícita: passo de rede (a validação recusa sem allow_network).
    if tem("web", "internet", "google") and tem(
            "pesquisar", "pesquisa", "buscar", "busca", "search", "procurar"):
        termo = _citado(t) or re.sub(
            r"^.*?\b(?:por|for|sobre|about)\b\s*", "", t,
            flags=re.IGNORECASE).strip(" .")
        return [{"titulo": t, "papel": "pesquisa",
                 "ferramenta": "web_search_structured",
                 "args": {"query": termo or t},
                 "verificacao": {"tipo": "resultado_nao_vazio"}}]
    if tem("apagar", "deletar", "remover", "excluir", "delete", "remove"):
        nome = _nome_arquivo(t)
        if not nome:
            return falta("apagar exige nome de arquivo")
        return [{"titulo": t, "papel": "codigo", "ferramenta": "delete_file",
                 "args": {"caminho": nome},
                 "verificacao": {"tipo": "arquivo_ausente",
                                 "caminho": nome}}]
    if tem("mover", "renomear", "move", "rename"):
        nomes = [m.group(1) for m in _ARQUIVO.finditer(t)]
        citado = _citado(t)
        if citado and citado not in nomes:
            nomes.insert(0, citado)
        if len(nomes) < 2:
            return falta("mover exige origem e destino")
        return [{"titulo": t, "papel": "codigo", "ferramenta": "move_file",
                 "args": {"origem": nomes[0], "destino": nomes[1]},
                 "verificacao": {"tipo": "caminho_existe",
                                 "caminho": nomes[1]}}]
    if (tem("criar", "create", "nova", "new")
            and tem("pasta", "diretorio", "folder", "directory")):
        m = _PASTA.search(t)
        nome = _citado(t) or (m.group(1).strip(" .") if m else None)
        if not nome:
            return falta("criar pasta exige nome da pasta")
        return [{"titulo": t, "papel": "codigo", "ferramenta": "create_dir",
                 "args": {"caminho": nome},
                 "verificacao": {"tipo": "caminho_existe",
                                 "caminho": nome}}]
    if tem("escrever", "criar", "salvar", "gravar", "write", "create",
           "save") and (tem("arquivo", "ficheiro", "file")
                        or _nome_arquivo(t)):
        conteudo = None
        m = re.search(r"(?:conteudo|content|contendo|containing)\s*[:=]?\s*"
                      r"(?:\"([^\"]+)\"|'([^']+)'|`([^`]+)`)",
                      _sem_acentos(t), re.IGNORECASE)
        if m:
            conteudo = next(g for g in m.groups() if g is not None)
        nome = _nome_arquivo(t, excluir=(conteudo,) if conteudo else ())
        if not nome:
            return falta("escrever exige nome de arquivo")
        if conteudo is not None:
            args = {"caminho": nome, "conteudo": conteudo}
            verificacao = [{"tipo": "caminho_existe", "caminho": nome},
                           {"tipo": "arquivo_contem", "caminho": nome,
                            "texto": conteudo[:200]}]
        elif anterior_id:
            # Conteúdo = resultado verificado do passo anterior.
            args = {"caminho": nome,
                    "conteudo": {"$resultado_de": anterior_id}}
            verificacao = [{"tipo": "caminho_existe", "caminho": nome},
                           {"tipo": "arquivo_nao_vazio", "caminho": nome}]
        else:
            return falta("escrever sem conteúdo citado e sem passo "
                         "anterior de onde tirar o conteúdo")
        return [{"titulo": t, "papel": "codigo", "ferramenta": "write_file",
                 "args": args, "verificacao": verificacao}]
    if tem("revisar", "review", "analisar", "analyze", "analyse") \
            and _nome_arquivo(t):
        nome = _nome_arquivo(t)
        leitura = {"titulo": f"Ler {nome} para revisão", "papel": "revisao",
                   "ferramenta": "read_file", "args": {"caminho": nome},
                   "verificacao": {"tipo": "resultado_nao_vazio"}}
        revisao = {"titulo": t, "papel": "revisao",
                   "ferramenta": "code_review",
                   "args": {"codigo": {"$resultado_de": "__anterior__"}},
                   "verificacao": {"tipo": "resultado_nao_vazio"}}
        return [leitura, revisao]
    if tem("ler", "abrir", "read", "open") and _nome_arquivo(t):
        nome = _nome_arquivo(t)
        return [{"titulo": t, "papel": "pesquisa",
                 "ferramenta": "read_file", "args": {"caminho": nome},
                 "verificacao": {"tipo": "resultado_nao_vazio"}}]
    if tem("listar", "list", "mostrar", "show") and tem(
            "arquivo", "arquivos", "pasta", "files", "folder", "directory",
            "conteudo"):
        m = _PASTA.search(t)
        nome = _citado(t) or (m.group(1).strip(" .") if m else ".")
        return [{"titulo": t, "papel": "pesquisa", "ferramenta": "list_dir",
                 "args": {"caminho": nome},
                 "verificacao": {"tipo": "resultado_nao_vazio"}}]
    if tem("procurar", "buscar", "search", "find") and tem(
            "arquivo", "arquivos", "files", "texto", "text"):
        termo = _citado(t) or re.sub(
            r"^.*?\b(?:por|for|termo)\b\s*", "", t,
            flags=re.IGNORECASE).strip(" .")
        if not termo:
            return falta("procurar nos arquivos exige termo")
        return [{"titulo": t, "papel": "pesquisa",
                 "ferramenta": "search_in_files", "args": {"termo": termo},
                 "verificacao": [
                     {"tipo": "resultado_nao_vazio"},
                     {"tipo": "resultado_nao_contem",
                      "texto": "Nenhuma ocorrencia"}]}]
    if tem("memoria", "memory", "conhecimento", "knowledge", "documentos",
           "documents") and tem("procurar", "buscar", "pesquisar",
                                "search", "find", "consultar"):
        ferramenta = "knowledge_search" if tem(
            "conhecimento", "knowledge", "documentos", "documents") \
            else "memory_search"
        termo = _citado(t) or re.sub(
            r"^.*?\b(?:por|for|sobre|about)\b\s*", "", t,
            flags=re.IGNORECASE).strip(" .")
        return [{"titulo": t, "papel": "pesquisa", "ferramenta": ferramenta,
                 "args": {"query": termo or t},
                 "verificacao": {"tipo": "resultado_nao_vazio"}}]
    if tem("notas", "notes") and tem("ler", "read", "mostrar", "show",
                                     "listar", "list"):
        return [{"titulo": t, "papel": "pesquisa",
                 "ferramenta": "read_notes", "args": {},
                 "verificacao": {"tipo": "resultado_nao_vazio"}}]
    if tem("horas", "hora", "time", "data", "date") and tem(
            "que", "qual", "what", "current", "atual", "agora", "now",
            "mostrar", "show", "dizer", "tell"):
        return [{"titulo": t, "papel": "pesquisa",
                 "ferramenta": "get_current_time", "args": {},
                 "verificacao": {"tipo": "resultado_nao_vazio"}}]
    motivos.append(
        f"cláusula não reconhecida pela heurística: {t!r} (use um "
        "decider de modelo ou reformule com ler/escrever/listar/"
        "procurar/criar pasta/mover/apagar/notas/memória/hora)")
    return None


def _detectar_idioma(objetivo: str) -> str:
    baixo = _sem_acentos(str(objetivo).casefold())
    en = len(re.findall(r"\b(read|write|create|delete|list|search|file|"
                        r"folder|then|and|the)\b", baixo))
    pt = len(re.findall(r"\b(ler|escrever|criar|apagar|listar|procurar|"
                        r"arquivo|pasta|depois|memoria)\b", baixo))
    return "en" if en > pt else "pt-BR"


def decompor_objetivo(objetivo, *, decider=None, scopes=None,
                      allow_network=False, max_passos=20) -> dict:
    """Objetivo livre -> {"passos": validados, "fonte", "idioma"}.

    Com ``decider``, ele decide (contexto traz ferramentas permitidas
    por papel já filtradas de rede/código arbitrário); saída inválida
    levanta ``PlanoInvalido`` — sem fallback silencioso. Sem decider,
    heurística determinística pt-BR/en."""
    texto = str(objetivo or "").strip()
    if not texto:
        raise PlanoInvalido(["objetivo vazio"])
    if len(texto) > 4000:
        raise PlanoInvalido(["objetivo excede 4000 caracteres"])
    scopes = ROLE_SCOPES if scopes is None else scopes
    idioma = _detectar_idioma(texto)
    if decider is not None:
        contexto = {
            "idioma": idioma, "allow_network": allow_network,
            "max_passos": max_passos,
            "ferramentas_por_papel": {
                papel: sorted(t for t in ferramentas
                              if t not in FERRAMENTAS_CODIGO_ARBITRARIO
                              and (allow_network or not _eh_rede(t)))
                for papel, ferramentas in scopes.items()},
            "tipos_verificacao": list(TIPOS_VERIFICACAO),
            "instrucoes": (
                "Devolva lista de passos {titulo, papel, ferramenta, "
                "args, verificacao, depende_de}. Só ferramentas do "
                "escopo do papel; cada passo com critério de "
                "verificação; sem rede salvo allow_network; sem "
                "execução de código arbitrário."),
        }
        try:
            bruto = decider(texto, contexto)
        except Exception as exc:
            raise PlanoInvalido(
                [f"decider falhou ({type(exc).__name__}: {exc}); "
                 "nenhum plano foi inventado"]) from exc
        if isinstance(bruto, dict):
            bruto = bruto.get("passos") or bruto.get("steps")
        passos = validar_passos(bruto, scopes=scopes,
                                allow_network=allow_network,
                                max_passos=max_passos)
        return {"passos": passos, "fonte": "decider", "idioma": idioma}
    clausulas = _clausulas(texto)
    if not clausulas:
        raise PlanoInvalido(["objetivo sem cláusulas executáveis"])
    brutos, motivos = [], []
    for clausula in clausulas:
        anterior = f"passo-{len(brutos)}" if brutos else None
        novos = _passo_heuristico(clausula, anterior, motivos)
        if not novos:
            continue
        for novo in novos:
            # "__anterior__" = passo imediatamente antes deste (revisão).
            refs: list[str] = []
            _refs_resultado(novo["args"], refs)
            if "__anterior__" in refs:
                novo["args"]["codigo"] = {
                    "$resultado_de": f"passo-{len(brutos)}"}
            brutos.append(novo)
    if motivos:
        raise PlanoInvalido(motivos)
    passos = validar_passos(brutos, scopes=scopes,
                            allow_network=allow_network,
                            max_passos=max_passos)
    return {"passos": passos, "fonte": "heuristica", "idioma": idioma}


# ------------------------------------------------------------ planejador
class GeneralPlanner:
    """Plano geral persistido num workspace confinado. Ver docstring."""

    def __init__(self, workspace, plan_id=None, registry=None,
                 decider=None, approval_request=None, approval_status=None,
                 scopes=None, sensitive=None, allow_network=False,
                 max_passos=20, max_tentativas=2, hooks=None):
        raiz = Path(workspace).expanduser()
        if raiz.exists() and not raiz.is_dir():
            raise ErroPlanejador(f"workspace não é uma pasta: {raiz}")
        raiz.mkdir(parents=True, exist_ok=True)
        self.raiz = raiz.resolve()
        if self.raiz.parent == self.raiz \
                or self.raiz == Path.home().resolve():
            raise ErroPlanejador(
                "workspace demasiado amplo: escolha uma pasta própria "
                "da tarefa")
        if plan_id is not None and not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", str(plan_id)):
            raise ErroPlanejador(f"plan_id inválido: {plan_id!r}")
        self.plan_id = str(plan_id) if plan_id else None
        self._registry = registry
        self._decider = decider
        self.scopes = scopes if scopes is not None else ROLE_SCOPES
        self.sensitive = sensitive if sensitive is not None \
            else SENSITIVE_TOOLS
        self.allow_network = bool(allow_network)
        self.max_passos = max(1, int(max_passos))
        self.max_tentativas = max(1, int(max_tentativas))
        self.hooks = dict(hooks or {})
        self._executor = RoleExecutor(
            registry=registry, approval_request=approval_request,
            approval_status=approval_status, scopes=self.scopes,
            sensitive=self.sensitive)
        self._estado = None

    # ---------------------------------------------------------- caminhos
    @property
    def _dir_base(self) -> Path:
        return self.raiz / ESTADO_DIR

    def _dir_plano(self, plan_id=None) -> Path:
        return self._dir_base / (plan_id or self.plan_id)

    def _escrever_atomico(self, destino: Path, texto: str) -> None:
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(f".{destino.name}.tmp-{uuid.uuid4().hex[:8]}")
        tmp.write_text(texto, encoding="utf-8")
        os.replace(tmp, destino)

    def _caminho_confinado(self, relativo: str) -> Path | None:
        if not _caminho_relativo_ok(relativo) and relativo != ".":
            return None
        atual = self.raiz
        for parte in Path(relativo).parts:
            if parte == ".":
                continue
            atual = atual / parte
            if atual.is_symlink():
                return None
        destino = (self.raiz / relativo).resolve()
        if destino != self.raiz and self.raiz not in destino.parents:
            return None
        return destino

    # ------------------------------------------------------------ estado
    def _carregar(self, plan_id=None) -> dict | None:
        pid = plan_id or self.plan_id
        if pid is None:
            ponteiro = self._dir_base / PONTEIRO
            if ponteiro.is_file():
                try:
                    pid = json.loads(ponteiro.read_text(
                        encoding="utf-8")).get("plan_id")
                except (OSError, ValueError):
                    pid = None
            if not pid:
                return None
        caminho = self._dir_plano(pid) / CHECKPOINT
        if not caminho.is_file():
            if plan_id or self.plan_id:
                raise ErroPlanejador(f"plano não encontrado: {pid}")
            return None
        try:
            dados = json.loads(caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise CheckpointCorrompido(
                f"checkpoint ilegível em {caminho}: {exc}") from exc
        if not isinstance(dados, dict) or dados.get("versao") != 1 \
                or not isinstance(dados.get("passos"), list):
            raise CheckpointCorrompido(
                f"checkpoint com formato desconhecido em {caminho}")
        self.plan_id = pid
        self._estado = dados
        return dados

    def _salvar(self) -> None:
        self._estado["atualizado_em"] = time.time()
        texto = json.dumps(self._estado, ensure_ascii=False, indent=2,
                           sort_keys=True)
        self._escrever_atomico(self._dir_plano() / CHECKPOINT, texto)

    def _registar(self, evento: str, detalhe: str = "") -> None:
        self._estado["historico"].append(
            {"ts": time.time(), "evento": evento,
             "detalhe": str(detalhe)[:500]})
        self._estado["historico"] = self._estado["historico"][-200:]

    def _resumo(self, aviso=None) -> dict:
        estado = self._estado
        passos = estado["passos"]
        verificados = [p for p in passos if p["estado"] == "verificado"]
        return {
            "plan_id": estado["plan_id"], "objetivo": estado["objetivo"],
            "idioma": estado["idioma"], "fonte": estado["fonte"],
            "status": estado["status"],
            "concluida": estado["status"] == "concluida",
            "cancelada": estado["status"] == "cancelada",
            "workspace": str(self.raiz),
            "checkpoint": str(self._dir_plano() / CHECKPOINT),
            "progresso": {
                "verificados": len(verificados), "total": len(passos),
                "percentual": round(100 * len(verificados)
                                    / max(1, len(passos)), 1)},
            "passos": json.loads(json.dumps(passos, ensure_ascii=False)),
            "orientacoes_aplicadas": list(
                estado["orientacoes_aplicadas"]),
            "interrupcao": estado.get("interrupcao"),
            "pausa": estado.get("pausa"),
            "cancelamento": estado.get("cancelamento"),
            "aviso": aviso if aviso is not None else estado.get("aviso"),
            "evidencia": [
                {"passo": p["id"], "ferramenta": p["ferramenta"],
                 "evidencia": p.get("evidencia")}
                for p in verificados],
            "criado_em": estado["criado_em"],
            "atualizado_em": estado["atualizado_em"],
        }

    def state(self) -> dict:
        """Estado persistido do plano atual (ou ``sem_plano``)."""
        if self._carregar() is None:
            return {"plan_id": None, "status": "sem_plano",
                    "concluida": False, "cancelada": False,
                    "workspace": str(self.raiz),
                    "passos": [], "progresso": {"verificados": 0,
                                                "total": 0,
                                                "percentual": 0},
                    "orientacoes_aplicadas": [], "interrupcao": None,
                    "pausa": None, "cancelamento": None,
                    "aviso": None, "evidencia": []}
        return self._resumo()

    estado = state

    # -------------------------------------------------------------- plano
    def plan(self, objetivo) -> dict:
        """Decompõe e persiste um plano novo (não executa nada)."""
        decomposicao = decompor_objetivo(
            objetivo, decider=self._decider, scopes=self.scopes,
            allow_network=self.allow_network, max_passos=self.max_passos)
        avisos = []
        if self._registry is not None:
            for passo in decomposicao["passos"]:
                if passo["ferramenta"] not in self._registry:
                    avisos.append(
                        f"ferramenta '{passo['ferramenta']}' ainda não "
                        "registada; a execução aguardará o registo")
        agora = time.time()
        self.plan_id = uuid.uuid4().hex[:16]
        self._estado = {
            "versao": 1, "plan_id": self.plan_id,
            "objetivo": str(objetivo).strip(),
            "idioma": decomposicao["idioma"],
            "fonte": decomposicao["fonte"], "status": "pendente",
            "passos": decomposicao["passos"],
            "orientacoes_consumidas": [], "orientacoes_aplicadas": [],
            "interrupcao": None, "pausa": None, "cancelamento": None,
            "historico": [], "aviso": None,
            "avisos": avisos, "criado_em": agora, "atualizado_em": agora,
        }
        self._registar("plano_criado",
                       f"{len(self._estado['passos'])} passo(s) via "
                       f"{decomposicao['fonte']}")
        self._salvar()
        self._escrever_atomico(
            self._dir_base / PONTEIRO,
            json.dumps({"plan_id": self.plan_id}, sort_keys=True))
        resumo = self._resumo()
        resumo["avisos"] = avisos
        return resumo

    planejar = plan

    # ----------------------------------------------------------- steering
    def steer(self, orientacao, origem="chat") -> dict:
        """Persiste orientação p/ aplicar no próximo ponto seguro."""
        if self._carregar() is None:
            raise ErroPlanejador("sem plano: chame plan() antes de steer()")
        if self._estado["status"] == "cancelada":
            raise ErroPlanejador(
                "plano cancelado é terminal: orientação não o revive; "
                "crie um plano novo com plan()")
        item = {"id": uuid.uuid4().hex, "ts": time.time(),
                "origem": str(origem or "chat"),
                "orientacao": orientacao if isinstance(orientacao, dict)
                else str(orientacao or "")[:2000]}
        if not _json_ok(item):
            raise ErroPlanejador("orientação deve ser texto ou objeto JSON")
        pasta = self._dir_plano() / ORIENTACOES_DIR
        self._escrever_atomico(
            pasta / f"{item['ts']:.6f}-{item['id']}.json",
            json.dumps(item, ensure_ascii=False, sort_keys=True))
        return {**item, "aplicada": False,
                "nota": "será aplicada no próximo ponto seguro "
                        "(entre passos, na próxima execução)"}

    orientar = steer

    def _orientacoes_pendentes(self) -> list[dict]:
        pasta = self._dir_plano() / ORIENTACOES_DIR
        if not pasta.is_dir():
            return []
        consumidas = set(self._estado["orientacoes_consumidas"])
        pendentes = []
        for ficheiro in sorted(pasta.glob("*.json")):
            try:
                item = json.loads(ficheiro.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if item.get("id") and item["id"] not in consumidas:
                pendentes.append(item)
        return pendentes

    def _dependentes_transitivos(self, pid: str) -> set[str]:
        afetados, fila = set(), [pid]
        while fila:
            atual = fila.pop()
            for passo in self._estado["passos"]:
                if atual in passo["depende_de"] \
                        and passo["id"] not in afetados:
                    afetados.add(passo["id"])
                    fila.append(passo["id"])
        return afetados

    def _invalidar(self, pid: str, motivo: str) -> list[str]:
        """Invalida passo + dependentes: evidência antiga deixa de valer."""
        alvos = {pid} | self._dependentes_transitivos(pid)
        invalidados = []
        for passo in self._estado["passos"]:
            if passo["id"] in alvos and passo["estado"] != "pendente":
                passo["estado"] = "pendente"
                passo["evidencia"] = None
                passo["resultado"] = None
                passo["erro"] = None
                passo["pending_action"] = None
                passo["approval_id"] = None
                passo["tentativas"] = 0
                invalidados.append(passo["id"])
            elif passo["id"] in alvos:
                passo["pending_action"] = None
                passo["approval_id"] = None
        if invalidados:
            self._registar("passos_invalidados",
                           f"{', '.join(invalidados)}: {motivo}")
        if self._estado["status"] == "concluida" and invalidados:
            self._estado["status"] = "em_execucao"
        return invalidados

    def _aplicar_uma_orientacao(self, orientacao) -> dict:
        """Devolve registo {aplicada, detalhe, erros} — sem fingir."""
        passos = {p["id"]: p for p in self._estado["passos"]}
        if isinstance(orientacao, str):
            texto = orientacao.strip()
            m = re.match(r"(?:adicionar|add)\s+(?:passo|step)\s*[:\-]\s*(.+)",
                         texto, re.IGNORECASE | re.DOTALL)
            if m:
                anterior = self._estado["passos"][-1]["id"] \
                    if self._estado["passos"] else None
                motivos: list[str] = []
                novos = _passo_heuristico(m.group(1).strip(), anterior,
                                          motivos)
                if not novos:
                    return {"aplicada": False, "erros": motivos}
                orientacao = {"adicionar_passo": novos[0]}
            else:
                return {"aplicada": False,
                        "erros": ["texto sem padrão executável "
                                  "reconhecido; registado como nota, "
                                  "sem efeito no plano"]}
        if not isinstance(orientacao, dict) or len(orientacao) != 1:
            return {"aplicada": False,
                    "erros": ["orientação deve ter exatamente uma ação: "
                              "adicionar_passo, substituir_args, "
                              "substituir_verificacao ou remover_passo"]}
        (acao, dados), = orientacao.items()
        try:
            if acao == "adicionar_passo":
                if len(self._estado["passos"]) >= self.max_passos:
                    return {"aplicada": False,
                            "erros": ["limite de passos atingido"]}
                if isinstance(dados, dict) \
                        and "depende_de" not in dados \
                        and "depends_on" not in dados \
                        and self._estado["passos"]:
                    dados = {**dados, "depende_de": [
                        self._estado["passos"][-1]["id"]]}
                novos = validar_passos(
                    [dados], scopes=self.scopes,
                    allow_network=self.allow_network,
                    max_passos=self.max_passos,
                    ids_existentes=set(passos))
                self._estado["passos"].extend(novos)
                if self._estado["status"] == "concluida":
                    self._estado["status"] = "em_execucao"
                return {"aplicada": True,
                        "detalhe": f"passo {novos[0]['id']} adicionado"}
            if acao in ("substituir_args", "substituir_verificacao"):
                pid = str((dados or {}).get("passo") or "")
                if pid not in passos:
                    return {"aplicada": False,
                            "erros": [f"passo desconhecido: {pid!r}"]}
                passo = passos[pid]
                if acao == "substituir_args":
                    novos_args = (dados or {}).get("args")
                    if not isinstance(novos_args, dict) \
                            or not _json_ok(novos_args):
                        return {"aplicada": False,
                                "erros": ["args devem ser objeto JSON"]}
                    for chave, valor in novos_args.items():
                        if chave in _CHAVES_CAMINHO \
                                and isinstance(valor, str) \
                                and valor != "." \
                                and not _caminho_relativo_ok(valor):
                            return {"aplicada": False, "erros": [
                                f"caminho fora do workspace: {valor!r}"]}
                    if novos_args == passo["args"]:
                        return {"aplicada": True,
                                "detalhe": f"args de {pid} já eram esses"}
                    passo["args"] = novos_args
                else:
                    motivos = []
                    verificacao = _normalizar_verificacao(
                        (dados or {}).get("verificacao"), pid, motivos)
                    if motivos:
                        return {"aplicada": False, "erros": motivos}
                    passo["verificacao"] = verificacao
                passo["fingerprint"] = _fingerprint(passo)
                invalidados = self._invalidar(
                    pid, f"orientação {acao} em ponto seguro")
                return {"aplicada": True,
                        "detalhe": f"{acao} em {pid}; invalidados: "
                                   f"{', '.join(invalidados) or 'nenhum'}"}
            if acao == "remover_passo":
                pid = str(dados or "")
                if pid not in passos:
                    return {"aplicada": False,
                            "erros": [f"passo desconhecido: {pid!r}"]}
                if passos[pid]["estado"] == "verificado":
                    return {"aplicada": False, "erros": [
                        "passo já verificado não é removido (evidência)"]}
                if self._dependentes_transitivos(pid):
                    return {"aplicada": False, "erros": [
                        "passo tem dependentes; remova-os primeiro"]}
                if len(self._estado["passos"]) <= 1:
                    return {"aplicada": False,
                            "erros": ["plano ficaria sem passos"]}
                self._estado["passos"] = [
                    p for p in self._estado["passos"] if p["id"] != pid]
                return {"aplicada": True, "detalhe": f"passo {pid} removido"}
        except PlanoInvalido as exc:
            return {"aplicada": False, "erros": exc.motivos}
        return {"aplicada": False, "erros": [f"ação desconhecida: {acao!r}"]}

    def _aplicar_steering(self) -> list[dict]:
        aplicadas = []
        for item in self._orientacoes_pendentes():
            resultado = self._aplicar_uma_orientacao(item["orientacao"])
            registo = {"id": item["id"], "origem": item.get("origem"),
                       "orientacao": item["orientacao"],
                       "aplicada": resultado["aplicada"],
                       "detalhe": resultado.get("detalhe"),
                       "erros": resultado.get("erros") or [],
                       "ts": time.time()}
            self._estado["orientacoes_consumidas"].append(item["id"])
            self._estado["orientacoes_aplicadas"].append(registo)
            aplicadas.append(registo)
            self._registar("orientacao_aplicada" if registo["aplicada"]
                           else "orientacao_nao_aplicada",
                           registo["detalhe"] or "; ".join(registo["erros"]))
        if aplicadas:
            self._salvar()
        return aplicadas

    # --------------------------------------------------------- interrupção
    def interrupt(self, motivo="interrupção pedida",
                  origem="utilizador") -> dict:
        """Pede paragem no próximo ponto seguro (persistido)."""
        if self._carregar() is None:
            raise ErroPlanejador(
                "sem plano: chame plan() antes de interrupt()")
        if self._estado["status"] == "cancelada":
            raise ErroPlanejador(
                "plano cancelado é terminal: nada para interromper; "
                "crie um plano novo com plan()")
        item = {"id": uuid.uuid4().hex, "motivo": str(motivo)[:500],
                "origem": str(origem or "utilizador"), "ts": time.time()}
        self._escrever_atomico(
            self._dir_plano() / INTERRUPCAO,
            json.dumps(item, ensure_ascii=False, sort_keys=True))
        return dict(item)

    interromper = interrupt

    def _interrupcao_pendente(self) -> dict | None:
        caminho = self._dir_plano() / INTERRUPCAO
        if not caminho.is_file():
            return None
        try:
            item = json.loads(caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"id": "ilegivel",
                    "motivo": "pedido de interrupção ilegível",
                    "origem": "sistema", "ts": time.time()}
        registada = self._estado.get("interrupcao") or {}
        if item.get("id") == registada.get("id") \
                and registada.get("reconhecida"):
            return None
        return item

    # ------------------------------------------------------- pausar/cancelar
    @staticmethod
    def _normalizar_origem(origem) -> str:
        texto = str(origem or "chat").strip().casefold()
        texto = _ALIASES_ORIGEM.get(texto, texto)
        if texto not in ORIGENS_CONTROLE:
            raise ErroPlanejador(
                f"origem desconhecida {origem!r} (válidas: "
                f"{', '.join(sorted(ORIGENS_CONTROLE))})")
        return texto

    def _pedido_controle(self, ficheiro, motivo, origem, padrao) -> dict:
        item = {"id": uuid.uuid4().hex,
                "motivo": str(motivo or padrao)[:500],
                "origem": self._normalizar_origem(origem),
                "ts": time.time()}
        # Ficheiro próprio (como a interrupção): um executor noutro
        # processo lê-o no ponto seguro sem o pedido ser sobrescrito
        # pelos checkpoints que ele próprio grava.
        self._escrever_atomico(
            self._dir_plano() / ficheiro,
            json.dumps(item, ensure_ascii=False, sort_keys=True))
        return item

    def _retirar_pedido(self, ficheiro, item) -> None:
        caminho = self._dir_plano() / ficheiro
        try:
            atual = json.loads(caminho.read_text(encoding="utf-8"))
            if atual.get("id") == item.get("id"):
                caminho.unlink()
        except (OSError, ValueError):
            pass

    def _pedido_pendente(self, ficheiro, chave, rotulo) -> dict | None:
        caminho = self._dir_plano() / ficheiro
        if not caminho.is_file():
            return None
        try:
            item = json.loads(caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            item = {"id": "ilegivel",
                    "motivo": f"pedido de {rotulo} ilegível",
                    "origem": "chat", "ts": time.time()}
        registado = self._estado.get(chave) or {}
        if item.get("id") == registado.get("id") \
                and registado.get("reconhecida"):
            return None
        return item

    def _pausa_pendente(self) -> dict | None:
        return self._pedido_pendente(PAUSA, "pausa", "pausa")

    def _cancelamento_pendente(self) -> dict | None:
        return self._pedido_pendente(
            CANCELAMENTO, "cancelamento", "cancelamento")

    def _verificados(self) -> list[str]:
        return [p["id"] for p in self._estado["passos"]
                if p["estado"] == "verificado"]

    def _aplicar_pausa(self, pedido) -> dict:
        """Aplica a pausa já num ponto seguro e persiste ``pausada``."""
        feitos = self._verificados()
        self._estado["pausa"] = {
            **pedido, "reconhecida": True,
            "reconhecida_na_retomada": False,
            "aplicada_em": time.time(), "passos_verificados": feitos}
        self._estado["status"] = "pausada"
        aviso = (f"Pausada ({pedido.get('motivo')}; origem: "
                 f"{pedido.get('origem')}). Checkpoint salvo após: "
                 f"{', '.join(feitos) or 'nenhum passo'}. Retome com "
                 "execute(): continua sem repetir o que está verificado.")
        self._estado["aviso"] = aviso
        self._registar("pausada", aviso)
        self._salvar()
        return self._resumo(aviso)

    def _aplicar_cancelamento(self, pedido) -> dict:
        """Aplica o cancelamento terminal num ponto seguro."""
        cancelados = []
        for passo in self._estado["passos"]:
            if passo["estado"] == "verificado":
                continue
            passo["estado"] = "cancelado"
            passo["pending_action"] = None
            passo["approval_id"] = None
            passo["erro"] = (f"cancelado ({pedido.get('origem')}): "
                             f"{pedido.get('motivo')}")[:500]
            cancelados.append(passo["id"])
        feitos = self._verificados()
        self._estado["cancelamento"] = {
            **pedido, "reconhecida": True,
            "aplicada_em": time.time(), "passos_verificados": feitos,
            "passos_cancelados": cancelados}
        self._estado["status"] = "cancelada"
        aviso = (f"Cancelada ({pedido.get('motivo')}; origem: "
                 f"{pedido.get('origem')}). Passos verificados ficam: "
                 f"{', '.join(feitos) or 'nenhum'}; cancelados: "
                 f"{', '.join(cancelados) or 'nenhum'}. É terminal: "
                 "execute() não executa mais nada; crie um plano novo "
                 "com plan().")
        self._estado["aviso"] = aviso
        self._registar("cancelada", aviso)
        self._salvar()
        return self._resumo(aviso)

    def pause(self, motivo="pausa pedida", origem="chat") -> dict:
        """Pausa real e persistida; devolve o resumo do plano.

        A executar (``em_execucao``, possivelmente noutro processo):
        grava o pedido e o executor para no próximo ponto seguro com
        status ``pausada`` — o resumo devolvido ainda diz
        ``em_execucao`` e traz ``pausa_solicitada``. Sem execução a
        decorrer, marca logo ``pausada``. Retomável com ``execute()``
        sem repetir passo verificado. ``concluida``/``cancelada``
        levantam ``ErroPlanejador``; já ``pausada`` é idempotente."""
        origem = self._normalizar_origem(origem)
        if self._carregar() is None:
            raise ErroPlanejador("sem plano: chame plan() antes de pause()")
        status = self._estado["status"]
        if status == "concluida":
            raise ErroPlanejador(
                "plano já concluído não pode ser pausado")
        if status == "cancelada":
            raise ErroPlanejador(
                "plano cancelado é terminal e não pode ser pausado; "
                "crie um plano novo com plan()")
        pausa = self._estado.get("pausa") or {}
        if status == "pausada" and pausa.get("reconhecida") \
                and not pausa.get("reconhecida_na_retomada"):
            return self._resumo()
        pedido = self._pedido_controle(PAUSA, motivo, origem,
                                       "pausa pedida")
        self._carregar()  # reler: outro processo pode ter avançado
        status = self._estado["status"]
        if status in ("concluida", "cancelada"):
            self._retirar_pedido(PAUSA, pedido)
            raise ErroPlanejador(
                f"plano {status} não pode ser pausado")
        if status == "em_execucao":
            aviso = (f"Pausa pedida ({pedido['motivo']}; origem: "
                     f"{origem}): o executor para no próximo ponto "
                     "seguro e o status passa a pausada.")
            resumo = self._resumo(aviso)
            resumo["pausa"] = {**pedido, "reconhecida": False}
            resumo["pausa_solicitada"] = dict(pedido)
            return resumo
        return self._aplicar_pausa(pedido)

    pausar = pause

    def cancel(self, motivo="cancelamento pedido",
               origem="chat") -> dict:
        """Cancela de forma real, persistida e terminal.

        A executar: grava o pedido e o executor para no próximo ponto
        seguro (resumo ainda ``em_execucao``, com
        ``cancelamento_solicitado``). Sem execução a decorrer, aplica
        logo: status ``cancelada`` e passos não verificados ficam
        ``cancelado``. ``execute()`` posterior devolve o resumo
        ``cancelada`` sem executar nada; só ``plan()`` novo substitui.
        Cancelar ``concluida`` levanta ``ErroPlanejador``; já
        ``cancelada`` é idempotente."""
        origem = self._normalizar_origem(origem)
        if self._carregar() is None:
            raise ErroPlanejador(
                "sem plano: chame plan() antes de cancel()")
        status = self._estado["status"]
        if status == "concluida":
            raise ErroPlanejador(
                "plano já concluído não pode ser cancelado")
        if status == "cancelada":
            return self._resumo()
        pedido = self._pedido_controle(CANCELAMENTO, motivo, origem,
                                       "cancelamento pedido")
        self._carregar()  # reler: outro processo pode ter avançado
        status = self._estado["status"]
        if status == "concluida":
            self._retirar_pedido(CANCELAMENTO, pedido)
            raise ErroPlanejador(
                "plano já concluído não pode ser cancelado")
        if status == "cancelada":
            return self._resumo()
        if status == "em_execucao":
            aviso = (f"Cancelamento pedido ({pedido['motivo']}; "
                     f"origem: {origem}): o executor para no próximo "
                     "ponto seguro e o plano fica cancelada (terminal).")
            resumo = self._resumo(aviso)
            resumo["cancelamento"] = {**pedido, "reconhecida": False}
            resumo["cancelamento_solicitado"] = dict(pedido)
            return resumo
        return self._aplicar_cancelamento(pedido)

    cancelar = cancel

    # ---------------------------------------------------------- verificação
    def _verificar_criterio(self, criterio, resultado: str) -> dict:
        tipo = criterio["tipo"]
        ok, detalhe = False, ""
        if tipo == "resultado_nao_vazio":
            ok = bool((resultado or "").strip())
            detalhe = f"{len(resultado or '')} caracteres de resultado"
        elif tipo == "resultado_contem":
            ok = criterio["texto"].casefold() in (resultado or "").casefold()
            detalhe = f"procurado {criterio['texto']!r} no resultado"
        elif tipo == "resultado_nao_contem":
            ok = criterio["texto"].casefold() not in \
                (resultado or "").casefold()
            detalhe = f"{criterio['texto']!r} ausente do resultado"
        elif tipo == "resultado_minimo_caracteres":
            ok = len(resultado or "") >= criterio["minimo"]
            detalhe = (f"{len(resultado or '')} >= {criterio['minimo']} "
                       "caracteres")
        else:  # critérios de caminho: reler o disco, confinado
            caminho = self._caminho_confinado(criterio["caminho"])
            if caminho is None:
                detalhe = "caminho fora do workspace ou link simbólico"
            elif tipo == "caminho_existe":
                ok = caminho.exists()
                detalhe = f"{criterio['caminho']} existe={ok}"
            elif tipo == "arquivo_ausente":
                ok = not caminho.exists()
                detalhe = f"{criterio['caminho']} ausente={ok}"
            elif not caminho.is_file():
                detalhe = f"{criterio['caminho']} não é arquivo existente"
            else:
                conteudo = caminho.read_bytes()
                if tipo == "arquivo_nao_vazio":
                    ok = len(conteudo) > 0
                    detalhe = f"{len(conteudo)} bytes"
                elif tipo == "arquivo_contem":
                    texto = conteudo.decode("utf-8-sig", errors="replace")
                    ok = criterio["texto"].casefold() in texto.casefold()
                    detalhe = (f"procurado {criterio['texto']!r} em "
                               f"{criterio['caminho']} "
                               f"({len(conteudo)} bytes, "
                               f"sha256={_sha(texto)[:16]})")
                elif tipo == "arquivo_json_valido":
                    try:
                        json.loads(conteudo.decode("utf-8-sig"))
                        ok, detalhe = True, "JSON válido"
                    except ValueError as exc:
                        detalhe = f"JSON inválido: {exc}"
        return {"tipo": tipo, "ok": bool(ok), "detalhe": detalhe[:300]}

    def _verificar_passo(self, passo, resultado: str) -> dict:
        criterios = [self._verificar_criterio(c, resultado)
                     for c in passo["verificacao"]]
        return {"ok": all(c["ok"] for c in criterios),
                "criterios": criterios,
                "resultado_sha256": _sha(resultado or ""),
                "resultado_caracteres": len(resultado or ""),
                "verificado_em": time.time()}

    def _evidencia_ainda_valida(self, passo) -> bool:
        """Passo verificado só é saltado se fingerprint+evidência batem
        e os critérios de caminho continuam a passar no disco."""
        if passo["estado"] != "verificado":
            return False
        if passo.get("fingerprint") != _fingerprint(passo):
            return False
        evidencia = passo.get("evidencia") or {}
        if not evidencia.get("ok"):
            return False
        for criterio in passo["verificacao"]:
            if criterio["tipo"].startswith(("caminho_", "arquivo_")):
                if not self._verificar_criterio(
                        criterio, passo.get("resultado") or "")["ok"]:
                    return False
        return True

    # ------------------------------------------------------------- execução
    def _resolver_args(self, valor, por_id):
        if isinstance(valor, dict):
            if set(valor) == {"$resultado_de"}:
                ref = por_id.get(str(valor["$resultado_de"]))
                if ref is None or ref["estado"] != "verificado":
                    raise ErroPlanejador(
                        f"resultado de {valor['$resultado_de']!r} ainda "
                        "não verificado")
                return ref.get("resultado") or ""
            return {k: self._resolver_args(v, por_id)
                    for k, v in valor.items()}
        if isinstance(valor, list):
            return [self._resolver_args(v, por_id) for v in valor]
        return valor

    def _hook(self, nome, evento):
        hook = self.hooks.get(nome)
        if hook:
            hook(evento)

    def _executar_passo(self, passo) -> str:
        """Executa um passo (com retries limitados se não sensível).

        Devolve o novo estado do passo. Aprovação/espera/permissão
        seguem a semântica de ``RoleExecutor`` sem repetir ação
        sensível: sensível tem exatamente uma tentativa por execução."""
        por_id = {p["id"]: p for p in self._estado["passos"]}
        sensivel = needs_approval(passo["ferramenta"], self.sensitive)
        limite = 1 if sensivel else self.max_tentativas
        while True:
            passo["tentativas"] += 1
            try:
                args = self._resolver_args(passo["args"], por_id)
            except ErroPlanejador as exc:
                passo["estado"], passo["erro"] = "falhou", str(exc)
                self._salvar()
                return "falhou"
            self._hook("antes_passo", {"passo": passo["id"],
                                       "ferramenta": passo["ferramenta"],
                                       "tentativa": passo["tentativas"],
                                       "workspace": str(self.raiz)})
            subtask = {
                "role": passo["papel"], "title": passo["titulo"],
                "tool": passo["ferramenta"], "args": args,
                "index": self._estado["passos"].index(passo),
                "_plan_id": self.plan_id,
                "_objective": self._estado["objetivo"],
                "pending_action": passo.get("pending_action"),
                "steps": [],
            }
            try:
                saida = self._executor(subtask)
            except WaitingApproval as exc:
                passo["estado"] = "aguardando_aprovacao"
                passo["pending_action"] = exc.pending_action
                passo["approval_id"] = exc.approval_id
                passo["erro"] = exc.reason
                self._registar("aguardando_aprovacao",
                               f"{passo['id']}: {exc.reason}")
                self._salvar()
                return "aguardando_aprovacao"
            except WaitingExecutor as exc:
                passo["estado"] = "aguardando_executor"
                passo["erro"] = exc.reason
                self._registar("aguardando_executor",
                               f"{passo['id']}: {exc.reason}")
                self._salvar()
                return "aguardando_executor"
            except PermissionDenied as exc:
                passo["estado"] = "sem_permissao"
                passo["erro"] = exc.reason
                self._registar("sem_permissao",
                               f"{passo['id']}: {exc.reason}")
                self._salvar()
                return "sem_permissao"
            except RuntimeError as exc:  # ferramenta falhou (executor)
                passo["erro"] = str(exc)[:1000]
                self._registar("passo_falhou",
                               f"{passo['id']} tentativa "
                               f"{passo['tentativas']}: {passo['erro']}")
                self._salvar()
                if passo["tentativas"] < limite:
                    continue
                passo["estado"] = "falhou"
                self._salvar()
                return "falhou"
            passo["execucoes"] += 1
            passo["pending_action"] = None
            passo["approval_id"] = None
            executados = [s for s in saida.get("steps") or [] if s.get("ok")]
            resultado = str(executados[-1].get("result") or "") \
                if executados else str(saida.get("result") or "")
            passo["resultado"] = resultado[:2000]
            evidencia = self._verificar_passo(passo, passo["resultado"])
            passo["evidencia"] = evidencia
            if evidencia["ok"]:
                passo["estado"] = "verificado"
                passo["erro"] = None
                self._registar("passo_verificado",
                               f"{passo['id']} ({passo['ferramenta']})")
                self._salvar()
                self._hook("apos_passo", {"passo": passo["id"],
                                          "workspace": str(self.raiz)})
                return "verificado"
            falhados = [c["tipo"] for c in evidencia["criterios"]
                        if not c["ok"]]
            passo["erro"] = ("verificação falhou: "
                             + ", ".join(falhados))
            self._registar("verificacao_falhou",
                           f"{passo['id']}: {passo['erro']}")
            self._salvar()
            if passo["tentativas"] < limite:
                continue
            passo["estado"] = "verificacao_falhou"
            self._salvar()
            return "verificacao_falhou"

    def execute(self, limite_passos=None) -> dict:
        """Executa/retoma até concluir, aguardar, interromper ou falhar.

        ``limite_passos`` executa no máximo N passos nesta chamada e
        devolve ``pausada``. Retomar um plano ``falhou``/
        ``verificacao_falhou`` tenta de novo o passo falhado (útil após
        steering); passo verificado nunca é repetido. Plano
        ``cancelada`` é terminal: devolve o resumo sem executar nada.
        Pedido de cancelar/pausar ainda pendente (ex.: executor morreu
        antes do ponto seguro) é aplicado antes de qualquer passo."""
        if self._carregar() is None:
            raise ErroPlanejador("sem plano: chame plan() antes de execute()")
        if self._estado["status"] == "cancelada":
            cancelamento = self._estado.get("cancelamento") or {}
            return self._resumo(
                "Plano cancelado"
                + (f" ({cancelamento.get('motivo')}; origem: "
                   f"{cancelamento.get('origem')})"
                   if cancelamento else "")
                + ": execute() não executa nada. Crie um plano novo "
                  "com plan().")
        if self._estado["status"] != "concluida":
            pedido = self._cancelamento_pendente()
            if pedido is not None:
                return self._aplicar_cancelamento(pedido)
            pedido = self._pausa_pendente()
            if pedido is not None:
                return self._aplicar_pausa(pedido)
        aviso = None
        anterior = self._estado.get("interrupcao") or {}
        if self._estado["status"] == "interrompida" and anterior \
                and not anterior.get("reconhecida_na_retomada"):
            anterior["reconhecida"] = True
            anterior["reconhecida_na_retomada"] = True
            anterior["retomada_em"] = time.time()
            feitos = [p["id"] for p in self._estado["passos"]
                      if p["estado"] == "verificado"]
            aviso = (f"Fui interrompida ({anterior.get('motivo')}). "
                     "Reconheço a interrupção e retomo do checkpoint, "
                     "sem repetir os passos já verificados: "
                     f"{', '.join(feitos) or 'nenhum'}.")
            self._registar("retomada_apos_interrupcao", aviso)
        pausa = self._estado.get("pausa") or {}
        if aviso is None and self._estado["status"] == "pausada" \
                and pausa.get("reconhecida") \
                and not pausa.get("reconhecida_na_retomada"):
            pausa["reconhecida_na_retomada"] = True
            pausa["retomada_em"] = time.time()
            feitos = self._verificados()
            aviso = (f"Estava pausada ({pausa.get('motivo')}; origem: "
                     f"{pausa.get('origem')}). Retomo do checkpoint, "
                     "sem repetir os passos já verificados: "
                     f"{', '.join(feitos) or 'nenhum'}.")
            self._registar("retomada_apos_pausa", aviso)
        # Evidência que já não bate (disco/fingerprint) não é saltada.
        for passo in list(self._estado["passos"]):
            if passo["estado"] == "verificado" \
                    and not self._evidencia_ainda_valida(passo):
                self._invalidar(passo["id"],
                                "evidência no disco não confere")
        # Retomada manual após falha/espera: nova ronda de tentativas.
        for passo in self._estado["passos"]:
            if passo["estado"] in ("falhou", "verificacao_falhou",
                                   "aguardando_executor"):
                passo["estado"] = "pendente"
                passo["tentativas"] = 0
        self._estado["status"] = "em_execucao"
        self._estado["aviso"] = aviso
        self._salvar()

        executados = 0
        try:
            while True:
                # Ponto seguro: cancelar (terminal) e pausar vencem
                # steering/interrupção; depois steering, depois
                # interrupção (ordem histórica preservada).
                pedido = self._cancelamento_pendente()
                if pedido is not None:
                    return self._aplicar_cancelamento(pedido)
                pedido = self._pausa_pendente()
                if pedido is not None:
                    return self._aplicar_pausa(pedido)
                self._aplicar_steering()
                pendente = self._interrupcao_pendente()
                if pendente is not None:
                    feitos = [p["id"] for p in self._estado["passos"]
                              if p["estado"] == "verificado"]
                    self._estado["interrupcao"] = {
                        **pendente, "reconhecida": True,
                        "reconhecida_na_retomada": False,
                        "passos_verificados": feitos}
                    self._estado["status"] = "interrompida"
                    aviso = (f"Interrupção reconhecida "
                             f"({pendente.get('motivo')}). Parei num "
                             "ponto seguro com o checkpoint salvo após: "
                             f"{', '.join(feitos) or 'nenhum passo'}. A "
                             "retomada continua daqui sem repetir o que "
                             "está verificado.")
                    self._estado["aviso"] = aviso
                    self._registar("interrompida", aviso)
                    self._salvar()
                    return self._resumo(aviso)
                por_id = {p["id"]: p for p in self._estado["passos"]}
                if all(p["estado"] == "verificado"
                       for p in self._estado["passos"]):
                    # Conclusão só com evidência de verificação por passo.
                    assert all((p.get("evidencia") or {}).get("ok")
                               for p in self._estado["passos"])
                    self._estado["status"] = "concluida"
                    self._registar("concluida",
                                   "todos os passos verificados")
                    self._salvar()
                    return self._resumo(aviso)
                prontos = [p for p in self._estado["passos"]
                           if p["estado"] in ("pendente",
                                              "aguardando_aprovacao")
                           and all(por_id[d]["estado"] == "verificado"
                                   for d in p["depende_de"])]
                if not prontos:
                    bloqueados = [p["id"] for p in self._estado["passos"]
                                  if p["estado"] != "verificado"]
                    self._estado["status"] = "bloqueada"
                    aviso = ("Sem passo executável: dependências por "
                             f"verificar em {', '.join(bloqueados)}.")
                    self._estado["aviso"] = aviso
                    self._salvar()
                    return self._resumo(aviso)
                if limite_passos is not None \
                        and executados >= limite_passos:
                    self._estado["status"] = "pausada"
                    aviso = aviso or ("Pausa por limite de passos; "
                                      "checkpoint salvo para retomar.")
                    self._estado["aviso"] = aviso
                    self._salvar()
                    return self._resumo(aviso)
                passo = prontos[0]
                resultado = self._executar_passo(passo)
                executados += 1
                if resultado == "verificado":
                    continue
                # Estados de espera/falha param a execução honestamente.
                self._estado["status"] = resultado
                aviso = f"Passo {passo['id']}: {passo.get('erro')}"
                if resultado == "verificacao_falhou":
                    aviso += ("; a tarefa NÃO está concluída "
                              "(ver evidência do passo).")
                self._estado["aviso"] = aviso
                self._salvar()
                return self._resumo(aviso)
        except KeyboardInterrupt:
            feitos = [p["id"] for p in self._estado["passos"]
                      if p["estado"] == "verificado"]
            self._estado["interrupcao"] = {
                "id": uuid.uuid4().hex, "motivo": "interrupção por teclado",
                "origem": "teclado", "ts": time.time(),
                "reconhecida": True, "reconhecida_na_retomada": False,
                "passos_verificados": feitos}
            self._estado["status"] = "interrompida"
            aviso = ("Interrupção por teclado reconhecida. Checkpoint "
                     f"salvo após: {', '.join(feitos) or 'nenhum passo'}; "
                     "a retomada continua daqui sem repetir o verificado.")
            self._estado["aviso"] = aviso
            self._registar("interrompida", aviso)
            self._salvar()
            return self._resumo(aviso)

    executar = execute
