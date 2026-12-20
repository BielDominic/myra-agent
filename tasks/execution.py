# -*- coding: utf-8 -*-
"""Fonte única de verdade da execução de tarefas da Myra.

Antes, o estado vivia num dict global do agent.py (``_widget_status``) que
qualquer rota sobrescrevia: uma tarefa só, sem origem, sem fase fina, e o
widget "finalizava" localmente ao clicar em cancelar/fechar. Este módulo
centraliza tudo:

- várias tarefas ao mesmo tempo (recebidas/enfileiradas + a que executa);
- fases reais: recebida → planejando → executando (passo X) →
  aguardando_aprovacao / aguardando_resposta → pausada → concluida /
  falhou / cancelada (terminais só quando o backend confirma);
- origem de cada tarefa (chat, telegram, voz, widget, remoto, rotina,
  sistema) e timestamps de cada transição;
- eventos numerados (``seq``) persistidos no task_store, para o widget
  reconectar (SSE com replay por ``Last-Event-ID``) e reconciliar por
  polling sem inventar estado;
- controles válidos calculados aqui: a interface só mostra o que o
  backend aceita agora (aprovar/recusar, pausar, continuar, parar,
  cancelar, responder, desfazer, repetir, dispensar).

O snapshot mantém os campos legados (``state``, ``passo_atual``...) que o
Tauri/overlay já consomem — paridade sem quebrar clientes antigos.
"""
from __future__ import annotations

import threading
import time
import uuid

RECEBIDA = "recebida"
PLANEJANDO = "planejando"
EXECUTANDO = "executando"
AGUARDANDO_APROVACAO = "aguardando_aprovacao"
AGUARDANDO_RESPOSTA = "aguardando_resposta"
PAUSADA = "pausada"
CONCLUIDA = "concluida"
FALHOU = "falhou"
CANCELADA = "cancelada"

FASES_TERMINAIS = (CONCLUIDA, FALHOU, CANCELADA)
FASES_ATIVAS = (RECEBIDA, PLANEJANDO, EXECUTANDO, AGUARDANDO_APROVACAO,
                AGUARDANDO_RESPOSTA, PAUSADA)
ORIGENS = ("chat", "telegram", "voz", "widget", "plataforma", "remoto",
           "rotina", "sistema")

# Transições permitidas. Terminal não volta: repetir cria tarefa nova.
TRANSICOES = {
    RECEBIDA: {PLANEJANDO, EXECUTANDO, PAUSADA, CANCELADA, FALHOU, CONCLUIDA,
               AGUARDANDO_APROVACAO, AGUARDANDO_RESPOSTA},
    PLANEJANDO: {EXECUTANDO, PAUSADA, CANCELADA, FALHOU, CONCLUIDA,
                 AGUARDANDO_APROVACAO, AGUARDANDO_RESPOSTA, PLANEJANDO},
    EXECUTANDO: {PLANEJANDO, EXECUTANDO, PAUSADA, CANCELADA, FALHOU,
                 CONCLUIDA, AGUARDANDO_APROVACAO, AGUARDANDO_RESPOSTA},
    AGUARDANDO_APROVACAO: {EXECUTANDO, PLANEJANDO, PAUSADA, CANCELADA,
                           FALHOU, CONCLUIDA},
    AGUARDANDO_RESPOSTA: {EXECUTANDO, PLANEJANDO, PAUSADA, CANCELADA,
                          FALHOU, CONCLUIDA},
    PAUSADA: {RECEBIDA, PLANEJANDO, EXECUTANDO, CANCELADA, FALHOU},
    CONCLUIDA: set(),
    FALHOU: set(),
    CANCELADA: set(),
}

_LEGACY_STATE = {
    RECEBIDA: "running", PLANEJANDO: "running", EXECUTANDO: "running",
    AGUARDANDO_APROVACAO: "question", AGUARDANDO_RESPOSTA: "question",
    PAUSADA: "running", CONCLUIDA: "done", FALHOU: "error",
    CANCELADA: "idle",
}


def normalizar_origem(origem) -> str:
    valor = str(origem or "").strip().lower()
    aliases = {"voice": "voz", "remira": "voz", "webui": "chat",
               "remote": "remoto", "routine": "rotina"}
    valor = aliases.get(valor, valor)
    return valor if valor in ORIGENS else "sistema"


def controles_validos(task: dict) -> list[str]:
    """Controles que o backend aceita para esta tarefa, agora."""
    fase = task.get("fase")
    controles: list[str] = []
    if fase == AGUARDANDO_APROVACAO:
        controles += ["aprovar", "recusar"]
    if fase == AGUARDANDO_RESPOSTA:
        controles += ["responder"]
    if fase in (RECEBIDA, PLANEJANDO, EXECUTANDO):
        controles += ["orientar", "pausar", "parar", "cancelar"]
    if fase in (AGUARDANDO_APROVACAO, AGUARDANDO_RESPOSTA):
        # aguardando a pessoa: decidir/responder ou cancelar; pausar aqui
        # esconderia a pendência, então não é um controle válido.
        controles += ["parar", "cancelar"]
    if fase == PAUSADA:
        controles += ["continuar", "parar", "cancelar"]
    if fase in FASES_TERMINAIS:
        controles += ["repetir", "dispensar"]
        if task.get("pode_desfazer"):
            controles.append("desfazer")
    if task.get("resultado") or task.get("erro"):
        controles.append("copiar")
    return controles


def progresso(task: dict):
    """Percentual honesto: 100 só em conclusão real confirmada.

    Em execução, usa a fração de passos conhecida limitada a 95 — a barra
    nunca "termina" sozinha. Falha/cancelamento mostram onde parou.
    """
    fase = task.get("fase")
    if fase == CONCLUIDA:
        return 100
    atual = max(0, int(task.get("passo_num") or 0))
    total = max(0, int(task.get("passo_total") or 0))
    if total > 0 and atual > 0:
        return min(95, round(atual / total * 100))
    if fase in FASES_TERMINAIS:
        return 0
    return None  # indeterminado: a interface mostra atividade, não %


class ExecutionHub:
    """Registro vivo de tarefas + barramento de eventos (thread-safe)."""

    def __init__(self, store=None):
        self._lock = threading.RLock()
        self._tasks: dict[str, dict] = {}
        self._seq = 0
        self._listeners: list = []        # (loop, asyncio.Queue)
        self._callbacks: list = []        # callables síncronos (testes/hooks)
        self._store = store               # tasks.task_store ou None
        self._answers: dict[str, dict] = {}
        self._answer_events: dict[str, threading.Event] = {}

    # ---------------------------------------------------------- eventos
    def subscribe(self, loop, queue):
        with self._lock:
            self._listeners.append((loop, queue))

    def unsubscribe(self, loop, queue):
        with self._lock:
            self._listeners = [(l, q) for l, q in self._listeners
                               if q is not queue]

    def on_event(self, callback):
        self._callbacks.append(callback)
        return callback

    def _emit(self, task: dict, tipo: str, detalhe: str = "") -> dict:
        self._seq += 1
        evento = {
            "seq": self._seq,
            "tipo": tipo,
            "task_id": task["task_id"],
            "fase": task["fase"],
            "origem": task["origem"],
            "passo_num": task.get("passo_num") or 0,
            "passo_total": task.get("passo_total") or 0,
            "detalhe": str(detalhe or "")[:500],
            "ts": time.time(),
        }
        task["ultimo_seq"] = self._seq
        if self._store is not None:
            try:
                self._store.registrar_evento(
                    task["task_id"], tipo, detalhe=evento["detalhe"],
                    passo=evento["passo_num"] or None, dados=evento)
            except Exception:
                pass  # persistência nunca derruba a execução
        snapshot = self.snapshot()
        mensagem = {"evento": evento, "snapshot": snapshot}
        for loop, queue in list(self._listeners):
            try:
                if not loop.is_closed():
                    loop.call_soon_threadsafe(queue.put_nowait, mensagem)
            except Exception:
                pass
        for callback in list(self._callbacks):
            try:
                callback(mensagem)
            except Exception:
                pass
        return evento

    def limpar(self):
        """Limpa o registro vivo (testes/isolamento; não apaga o histórico
        persistido no task_store)."""
        with self._lock:
            self._tasks.clear()
            self._answers.clear()
            self._answer_events.clear()

    # ---------------------------------------------------------- tarefas
    def registrar(self, objetivo, origem="sistema", task_id=None,
                  passo_total=0, conversa=False) -> dict:
        agora = time.time()
        tid = task_id or f"task-{int(agora)}-{uuid.uuid4().hex[:8]}"
        with self._lock:
            existente = self._tasks.get(tid)
            if existente is not None:
                return self._public(existente)
            task = {
                "task_id": tid, "objetivo": str(objetivo or ""),
                "origem": normalizar_origem(origem), "fase": RECEBIDA,
                "conversa": bool(conversa),
                "ferramenta": None, "passo_num": 0,
                "passo_total": int(passo_total or 0), "historico": [],
                "resultado": None, "erro": None, "pergunta": None,
                "approval_id": None, "confirmacao": None,
                "pode_desfazer": False, "dispensada": False,
                "cancelamento_solicitado": False, "pausa_solicitada": False,
                "computer_activity": False, "overlay": None,
                "target_x": None, "target_y": None, "target_label": None,
                "orientacoes": [], "interrupcoes": [],
                "resposta_parcial": "", "criado_em": agora, "iniciado_em": None,
                "atualizado_em": agora, "terminado_em": None,
                "revisao": 0, "ultimo_seq": 0,
            }
            self._tasks[tid] = task
            self._emit(task, "recebida", task["objetivo"][:200])
            return self._public(task)

    def obter(self, task_id) -> dict | None:
        with self._lock:
            task = self._tasks.get(str(task_id or ""))
            return self._public(task) if task else None

    def ativa(self) -> dict | None:
        """Tarefa em destaque: quem executa/aguarda resposta primeiro;
        uma recebida na fila nunca esconde a que está a executar.
        Sem ativa, a terminal não dispensada mais recente."""
        with self._lock:
            ordenadas = sorted(self._tasks.values(),
                               key=lambda t: t["atualizado_em"], reverse=True)
            for fases in ((AGUARDANDO_APROVACAO, AGUARDANDO_RESPOSTA),
                          (EXECUTANDO, PLANEJANDO), (RECEBIDA,), (PAUSADA,)):
                for task in ordenadas:
                    if task["fase"] in fases:
                        return task
            for task in ordenadas:
                if not task.get("dispensada"):
                    return task
            return None

    def atualizar(self, task_id=None, fase=None, tipo=None, detalhe="",
                  **campos) -> dict | None:
        """Atualiza campos e/ou fase validando a transição.

        Transição inválida (ex.: concluir uma tarefa já cancelada) é
        recusada e devolve None — ninguém finaliza por engano.
        """
        with self._lock:
            task = (self._tasks.get(str(task_id)) if task_id
                    else self.ativa())
            if task is None:
                return None
            if fase is not None and fase != task["fase"]:
                if fase not in TRANSICOES.get(task["fase"], set()):
                    return None
                task["fase"] = fase
                if fase in (PLANEJANDO, EXECUTANDO) and not task["iniciado_em"]:
                    task["iniciado_em"] = time.time()
                if fase in FASES_TERMINAIS:
                    task["terminado_em"] = time.time()
                    task["computer_activity"] = False
                    task["pergunta"] = None
                if fase != PAUSADA:
                    task["dispensada"] = False
            for chave, valor in campos.items():
                if chave in task:
                    task[chave] = valor
            task["atualizado_em"] = time.time()
            task["revisao"] += 1
            self._emit(task, tipo or fase or "atualizada", detalhe)
            return self._public(task)

    def orientar(self, task_id, mensagem, origem="chat") -> dict | None:
        """Steering: orientação em tempo real sem parar a tarefa."""
        from tasks import steering as _steering
        item = _steering.orientar(task_id, mensagem, origem)
        if item is None:
            return None
        with self._lock:
            task = self._tasks.get(str(task_id))
            if task is None or task["fase"] in FASES_TERMINAIS:
                return None
            task.setdefault("orientacoes", []).append(item)
        return self.atualizar(task_id, tipo="orientacao_recebida",
                              detalhe=item["mensagem"][:200])

    def registrar_interrupcao(self, task_id, motivo,
                              origem="sistema") -> dict | None:
        """Consciência de interrupção: regista, pausa e avisa o motivo."""
        from tasks import steering as _steering
        item = _steering.registrar_interrupcao(task_id, motivo, origem)
        with self._lock:
            task = self._tasks.get(str(task_id))
            if task is None:
                return None
            task.setdefault("interrupcoes", []).append(item)
            fase = task["fase"]
        aviso = f"Fui interrompida ({item['motivo']})."
        if fase in (EXECUTANDO, PLANEJANDO, RECEBIDA):
            return self.atualizar(task_id, fase=PAUSADA,
                                  tipo="interrompida", detalhe=aviso,
                                  pausa_solicitada=True)
        return self.atualizar(task_id, tipo="interrompida", detalhe=aviso)

    def retomar_apos_interrupcao(self, task_id) -> dict | None:
        from tasks import steering as _steering
        aviso = _steering.reconhecer_e_retomar(task_id)
        return self.atualizar(task_id, fase=EXECUTANDO,
                              tipo="retomada_apos_interrupcao",
                              detalhe=aviso or "retomada",
                              pausa_solicitada=False)

    def dispensar(self, task_id=None) -> dict | None:
        """Fecha o cartão de uma tarefa terminal (não cancela nada)."""
        with self._lock:
            task = (self._tasks.get(str(task_id)) if task_id
                    else self.ativa())
            if task is None or task["fase"] not in FASES_TERMINAIS:
                return None
            task["dispensada"] = True
            task["atualizado_em"] = time.time()
            task["revisao"] += 1
            self._emit(task, "dispensada")
            return self._public(task)

    # ---------------------------------------------- pergunta / resposta
    def perguntar(self, task_id, pergunta, approval_id=None,
                  confirmacao=None) -> dict | None:
        fase = AGUARDANDO_APROVACAO if (approval_id or confirmacao) \
            else AGUARDANDO_RESPOSTA
        return self.atualizar(
            task_id, fase=fase, tipo=fase, detalhe=str(pergunta)[:200],
            pergunta=str(pergunta), approval_id=approval_id,
            confirmacao=confirmacao)

    def responder(self, task_id, resposta) -> dict | None:
        with self._lock:
            task = self._tasks.get(str(task_id or ""))
            if task is None or task["fase"] != AGUARDANDO_RESPOSTA:
                return None
            self._answers[task["task_id"]] = {
                "resposta": str(resposta), "ts": time.time()}
            evento = self._answer_events.get(task["task_id"])
            if evento is not None:
                evento.set()
            return self.atualizar(task["task_id"], fase=EXECUTANDO,
                                  tipo="respondida",
                                  detalhe=str(resposta)[:200],
                                  pergunta=None)

    def aguardar_resposta(self, task_id, timeout=300):
        """Bloqueia a thread da tarefa até o usuário responder (ou None)."""
        with self._lock:
            if task_id in self._answers:
                return self._answers.pop(task_id)["resposta"]
            evento = self._answer_events.setdefault(
                task_id, threading.Event())
        if evento.wait(timeout):
            with self._lock:
                dados = self._answers.pop(task_id, None)
                return dados["resposta"] if dados else None
        return None

    # ---------------------------------------------------------- snapshot
    def _public(self, task: dict) -> dict:
        dados = {k: v for k, v in task.items()}
        dados["terminal"] = task["fase"] in FASES_TERMINAIS
        dados["progresso"] = progresso(task)
        dados["controles"] = controles_validos(task)
        dados["state"] = _LEGACY_STATE.get(task["fase"], "idle")
        return dados

    def snapshot(self) -> dict:
        """Snapshot completo + campos legados da tarefa em destaque."""
        with self._lock:
            tarefas = [self._public(t) for t in sorted(
                self._tasks.values(),
                key=lambda t: t["atualizado_em"], reverse=True)]
            destaque = self.ativa()
            base = {
                "seq": self._seq,
                "tarefas": tarefas,
                "ativas": sum(1 for t in tarefas
                              if t["fase"] in FASES_ATIVAS),
            }
            if destaque is None:
                # Mesmo conjunto de chaves com ou sem tarefa (contrato estável)
                base.update({
                    "state": "idle", "fase": None, "task_id": None,
                    "objetivo": None, "origem": None, "passo_atual": None,
                    "ferramenta": None, "passo_num": 0, "passo_total": 0,
                    "iniciado_em": None, "terminado_em": None,
                    "criado_em": None, "atualizado_em": None,
                    "resultado": None, "erro": None, "historico": [],
                    "computer_activity": False, "progresso": None,
                    "controles": [], "pergunta": None, "overlay": None,
                    "target_x": None, "target_y": None,
                    "target_label": None, "approval_id": None,
                    "confirmacao": None, "pode_desfazer": False,
                    "dispensada": False, "cancelamento_solicitado": False,
                    "pausa_solicitada": False, "revisao": 0,
                    "ultimo_seq": self._seq, "terminal": False,
                    "orientacoes": [], "interrupcoes": [], "conversa": False,
                    "resposta_parcial": "",
                })
                return base
            pub = self._public(destaque)
            # passo_atual legado: "PAUSADO" era o sinal que o widget antigo
            # lia; a fase nova vai em `fase` e a ferramenta em `ferramenta`.
            passo_atual = ("PAUSADO" if destaque["fase"] == PAUSADA
                           else destaque.get("ferramenta"))
            base.update(pub)
            base["passo_atual"] = passo_atual
            return base

    def historico(self, limite=30) -> list[dict]:
        """Histórico consistente: memória viva + persistido (sem duplicar)."""
        with self._lock:
            # Automacao = tarefas/acoes reais. Conversa normal ("oi")
            # fica no chat e nunca entra em atividade/historico.
            vivas = {t["task_id"]: self._public(t)
                     for t in self._tasks.values() if not t.get("conversa")}
        if self._store is not None:
            try:
                for registo in self._store.listar_tasks(limite=limite):
                    tid = registo["task_id"]
                    if tid in vivas or registo.get("conversa"):
                        continue
                    estado = registo.get("estado")
                    fase = {"concluido": CONCLUIDA, "falhou": FALHOU,
                            "cancelado": CANCELADA, "pausado": PAUSADA,
                            "em_execucao": EXECUTANDO,
                            "interrompido": PAUSADA}.get(estado, estado)
                    vivas[tid] = {
                        "task_id": tid, "objetivo": registo.get("objetivo"),
                        "origem": normalizar_origem(registo.get("origem")),
                        "fase": fase, "state": _LEGACY_STATE.get(fase, "idle"),
                        "passo_num": registo.get("passo_atual") or 0,
                        "passo_total": registo.get("max_passos") or 0,
                        "resultado": registo.get("resultado_final"),
                        "erro": registo.get("erro"),
                        "criado_em": registo.get("criado_em"),
                        "atualizado_em": registo.get("atualizado_em"),
                        "terminado_em": registo.get("terminado_em"),
                        "terminal": fase in FASES_TERMINAIS,
                        "conversa": False,
                        "historico": [],
                    }
                    vivas[tid]["progresso"] = progresso(vivas[tid])
                    vivas[tid]["controles"] = controles_validos(vivas[tid])
            except Exception:
                pass
        ordenadas = sorted(vivas.values(),
                           key=lambda t: t.get("atualizado_em") or 0,
                           reverse=True)
        return ordenadas[: int(limite)]

    def eventos_desde(self, seq: int, limite=200) -> list[dict]:
        """Replay para reconexão SSE (eventos persistidos com seq > dado)."""
        if self._store is None:
            return []
        try:
            return self._store.listar_eventos_desde(int(seq), limite)
        except Exception:
            return []
