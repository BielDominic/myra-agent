# -*- coding: utf-8 -*-
"""Rotas das fases seguintes, extraídas de agent.py (modularização segura).

Paridade: mesmos caminhos/métodos/respostas; autenticação continua no
middleware global de agent.py. Módulos de domínio vivem em tasks/.
"""
from __future__ import annotations

import os

from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()


# --- Fases seguintes: objetivos, aprendizado, multiagentes, proativo,
# casa, contexto com permissão e suporte (módulos testados em tasks/) ---
def _erro(exc):
    code = 403 if isinstance(exc, PermissionError) else 422
    return JSONResponse({"status": "erro", "result": str(exc)}, status_code=code)


@router.get("/goals")
def goals_list(estado: str = None):
    from tasks import goals as _goals
    return {"status": "ok", "goals": _goals.listar_objetivos(estado)}


@router.post("/goals")
def goals_create(payload: dict = None):
    from tasks import goals as _goals
    payload = payload or {}
    try:
        return {"status": "ok", "goal": _goals.criar_objetivo(
            payload.get("titulo"), payload.get("descricao", ""),
            payload.get("criterios_sucesso"), payload.get("prazo"))}
    except ValueError as exc:
        return _erro(exc)


@router.post("/goals/{goal_id}/checkpoint")
def goals_checkpoint(goal_id: int, payload: dict = None):
    from tasks import goals as _goals
    payload = payload or {}
    try:
        return {"status": "ok", "goal": _goals.registrar_checkpoint(
            goal_id, payload.get("progresso"), payload.get("evidencia"),
            payload.get("proximo_passo", ""))}
    except ValueError as exc:
        return _erro(exc)


@router.post("/goals/{goal_id}/control")
def goals_control(goal_id: int, payload: dict = None):
    from tasks import goals as _goals
    payload = payload or {}
    acao = str(payload.get("acao", "")).strip().lower()
    try:
        if acao == "pausar":
            goal = _goals.pausar_objetivo(goal_id)
        elif acao == "retomar":
            goal = _goals.retomar_objetivo(goal_id)
        elif acao == "cancelar":
            goal = _goals.cancelar_objetivo(goal_id, payload.get("motivo", ""))
        elif acao == "concluir":
            goal = _goals.concluir_objetivo(goal_id, payload.get("evidencia"))
        elif acao == "bloquear":
            goal = _goals.bloquear_objetivo(goal_id, payload.get("motivo", ""))
        elif acao == "desbloquear":
            goal = _goals.desbloquear_objetivo(goal_id)
        else:
            raise ValueError(f"ação inválida: {acao}")
        return {"status": "ok", "goal": goal}
    except ValueError as exc:
        return _erro(exc)


@router.get("/goals/{goal_id}/report")
def goals_report(goal_id: int, lang: str = "pt-BR"):
    from tasks import goals as _goals
    try:
        return {"status": "ok", **_goals.relatorio_progresso(goal_id, lang)}
    except ValueError as exc:
        return _erro(exc)


@router.get("/learning/status")
def learning_status():
    from tasks import learning as _learning
    return {"status": "ok", **_learning.estado_consentimento(),
            "preferencias": _learning.listar_preferencias(),
            "pendentes": _learning.listar_pendentes(),
            "skills": _learning.listar_skills()}


@router.post("/learning/consent")
def learning_consent(payload: dict = None):
    from tasks import learning as _learning
    return {"status": "ok",
            **_learning.definir_consentimento(bool((payload or {}).get("ativo")))}


@router.post("/learning/learn")
def learning_learn(payload: dict = None):
    from tasks import learning as _learning
    payload = payload or {}
    try:
        return {"status": "ok", "result": _learning.aprender(
            payload.get("titulo"), payload.get("conteudo"),
            payload.get("fonte", "conversa"), payload.get("confianca", 1.0))}
    except (ValueError, PermissionError) as exc:
        return _erro(exc)


@router.post("/learning/pending/{pending_id}")
def learning_pending(pending_id: int, payload: dict = None):
    from tasks import learning as _learning
    try:
        if (payload or {}).get("confirmar"):
            result = _learning.confirmar_pendente(pending_id)
        else:
            result = _learning.rejeitar_pendente(pending_id)
        return {"status": "ok", "result": result}
    except (ValueError, LookupError) as exc:
        return _erro(exc)


@router.post("/learning/forget")
def learning_forget(payload: dict = None):
    from tasks import learning as _learning
    try:
        return {"status": "ok",
                "result": _learning.esquecer((payload or {}).get("memory_id"))}
    except (ValueError, LookupError) as exc:
        return _erro(exc)


@router.post("/skills")
def skills_create(payload: dict = None):
    from tasks import learning as _learning
    payload = payload or {}
    try:
        return {"status": "ok", "skill": _learning.criar_skill(
            payload.get("nome"), payload.get("descricao", ""),
            payload.get("passos"), payload.get("ferramentas", ()))}
    except ValueError as exc:
        return _erro(exc)


@router.post("/skills/test")
def skills_test(payload: dict = None):
    from tasks import learning as _learning
    try:
        return {"status": "ok",
                "result": _learning.testar_skill((payload or {}).get("nome"))}
    except (ValueError, LookupError) as exc:
        return _erro(exc)


@router.get("/multiagent/plans")
def multiagent_plans():
    from tasks import multiagent as _multi
    return {"status": "ok", "plans": _multi.list_plans()}


@router.post("/multiagent/plans")
def multiagent_create(payload: dict = None):
    from tasks import multiagent as _multi
    try:
        return {"status": "ok",
                "plan": _multi.create_plan((payload or {}).get("objetivo"))}
    except ValueError as exc:
        return _erro(exc)


@router.post("/multiagent/plans/{plan_id}/control")
def multiagent_control(plan_id: str, payload: dict = None):
    from tasks import multiagent as _multi
    try:
        return {"status": "ok", "plan": _multi.control(
            plan_id, (payload or {}).get("acao", ""))}
    except ValueError as exc:
        return _erro(exc)


@router.get("/proactive/status")
def proactive_status():
    from tasks import proactive as _proactive
    return {"status": "ok", **_proactive.status(),
            "monitors": _proactive.list_monitors()}


@router.post("/proactive/monitors")
def proactive_add(payload: dict = None):
    from tasks import proactive as _proactive
    payload = payload or {}
    try:
        return {"status": "ok", "monitor": _proactive.add_monitor(
            payload.get("tipo"), payload.get("alvo"),
            payload.get("intervalo_segundos", 3600))}
    except ValueError as exc:
        return _erro(exc)


@router.post("/proactive/pause")
def proactive_pause(payload: dict = None):
    from tasks import proactive as _proactive
    return {"status": "ok",
            **_proactive.set_paused(bool((payload or {}).get("pausado")))}


@router.get("/home-assistant/status")
def home_assistant_status():
    from tasks import home_assistant as _ha
    return {"status": "ok", **_ha.status()}


@router.post("/home-assistant/configure")
def home_assistant_configure(payload: dict = None):
    from tasks import home_assistant as _ha
    payload = payload or {}
    try:
        return {"status": "ok", **_ha.configure(
            payload.get("base_url"), payload.get("token"))}
    except ValueError as exc:
        return _erro(exc)


@router.get("/home-assistant/entities")
def home_assistant_entities():
    from tasks import home_assistant as _ha
    try:
        return {"status": "ok", "entities": _ha.list_entities()}
    except (ValueError, OSError) as exc:
        return _erro(exc)


@router.post("/home-assistant/service")
def home_assistant_service(payload: dict = None):
    from tasks import home_assistant as _ha
    payload = payload or {}
    try:
        return {"status": "ok", **_ha.call_service(
            payload.get("dominio"), payload.get("servico"),
            payload.get("entity_id"), bool(payload.get("confirmar")))}
    except (ValueError, OSError) as exc:
        return _erro(exc)


@router.get("/context/status")
def context_status():
    from tasks import context_sources as _ctx
    return {"status": "ok", **_ctx.status()}


@router.post("/context/grant")
def context_grant(payload: dict = None):
    from tasks import context_sources as _ctx
    payload = payload or {}
    try:
        if payload.get("revogar"):
            return {"status": "ok", **_ctx.revoke(payload.get("fonte"))}
        return {"status": "ok", **_ctx.grant(
            payload.get("fonte"), payload.get("segundos", 3600))}
    except ValueError as exc:
        return _erro(exc)


@router.post("/support/diagnostic")
def support_diagnostic(payload: dict = None):
    from tasks import support as _support
    payload = payload or {}
    report = _support.diagnostic_report(
        payload.get("descricao", ""), payload.get("lang", "pt-BR"))
    repo = os.environ.get("MYRA_UPDATE_REPO", "").strip()
    if repo:
        try:
            report["issue_url"] = _support.issue_url(
                repo, payload.get("titulo", "Problema na Myra"),
                report["markdown"])
        except ValueError:
            pass
    return report




@router.post("/multiagent/plans/{plan_id}/run")
def multiagent_run(plan_id: str, payload: dict = None):
    """Executa com o executor real por papel (ferramentas do planner).

    Sensível/destrutivo aguarda aprovação; sem modelo/ferramenta o
    estado é aguardando_* honesto, nunca sucesso fingido.
    """
    from tasks import multiagent as _multi
    try:
        if (payload or {}).get("tudo"):
            result = _multi.run_all(plan_id)
        else:
            result = _multi.run_next_real(plan_id)
        return {"status": "ok", **result}
    except ValueError as exc:
        return _erro(exc)


@router.post("/learning/consolidate")
def learning_consolidate(payload: dict = None):
    from tasks import learning as _learning
    payload = payload or {}
    try:
        return {"status": "ok", "result": _learning.consolidar_memoria(
            payload.get("limiar_similaridade", 0.85),
            dry_run=bool(payload.get("dry_run")))}
    except (ValueError, PermissionError) as exc:
        return _erro(exc)


@router.get("/learning/consolidate/{consolidacao_id}")
def learning_consolidate_report(consolidacao_id: int):
    from tasks import learning as _learning
    try:
        return {"status": "ok",
                "result": _learning.relatorio_consolidacao(consolidacao_id)}
    except (ValueError, LookupError) as exc:
        return _erro(exc)


@router.post("/learning/consolidate/{consolidacao_id}/undo")
def learning_consolidate_undo(consolidacao_id: int):
    from tasks import learning as _learning
    try:
        return {"status": "ok",
                "result": _learning.desfazer_consolidacao(consolidacao_id)}
    except (ValueError, LookupError) as exc:
        return _erro(exc)


@router.post("/long-task/loja-local")
def long_task_loja_local(payload: dict = None):
    """Tarefa complexa local segura: loja estática sem publicar.

    Confinada a <workspace>/loja-local; checkpoints/steering/retomada
    e conclusão só com verificação. Nome é subpasta simples validada.
    """
    import re as _re
    from tasks import long_task as _long
    from tasks import user_data as _user_data
    payload = payload or {}
    nome = str(payload.get("pasta") or "loja-local").strip()
    if not _re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", nome):
        return _erro(ValueError("pasta inválida"))
    workspace = _user_data.workspace_dir() / nome
    try:
        tarefa = _long.TarefaLongaLojaLocal(
            workspace, nome_loja=payload.get("nome_loja"),
            slogan=payload.get("slogan"),
            cor_destaque=payload.get("cor_destaque"))
        acao = str(payload.get("acao") or "executar").strip().lower()
        if acao == "orientar":
            result = tarefa.orientar(payload.get("orientacao") or "")
        elif acao == "interromper":
            result = tarefa.interromper(
                payload.get("motivo") or "interrupção pedida")
        elif acao == "estado":
            result = tarefa.estado()
        elif acao in ("executar", "retomar"):
            result = tarefa.executar(payload.get("limite_passos"))
        else:
            raise ValueError(f"ação inválida: {acao}")
        return {"status": "ok", "result": result}
    except (ValueError, OSError) as exc:
        return _erro(exc)


def _pasta_tarefa(payload, padrao):
    import re as _re
    from tasks import user_data as _user_data
    nome = str((payload or {}).get("pasta") or padrao).strip()
    if not _re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", nome):
        raise ValueError("pasta inválida")
    return _user_data.workspace_dir() / nome


@router.post("/planner")
def planner(payload: dict = None):
    """Planejador geral: objetivo livre -> passos verificáveis.

    Ações: plan (decompõe e persiste), execute/retomar, state,
    steer (orientar sem parar), interrupt (reconhecida e retomável),
    pause/pausar (checkpoint, retomável) e cancel/cancelar (terminal).
    Mesma rota para painel, chat, Hey Myra, Telegram e widget.
    Confinado a <workspace>/<pasta>; aprovações sensíveis pendem.
    """
    from tasks import general_planner as _planner
    payload = payload or {}
    try:
        workspace = _pasta_tarefa(payload, "tarefa-geral")
        plano = _planner.GeneralPlanner(
            workspace, plan_id=payload.get("plan_id"),
            allow_network=bool(payload.get("allow_network")))
        acao = str(payload.get("acao") or "plan").strip().lower()
        if acao == "plan":
            result = plano.plan(payload.get("objetivo") or "")
        elif acao in ("execute", "executar", "retomar"):
            result = plano.execute(payload.get("limite_passos"))
        elif acao == "state":
            result = plano.state()
        elif acao in ("steer", "orientar"):
            result = plano.steer(payload.get("orientacao") or "",
                                 payload.get("origem") or "chat")
        elif acao in ("interrupt", "interromper"):
            result = plano.interrupt(
                payload.get("motivo") or "interrupção pedida",
                payload.get("origem") or "chat")
        elif acao in ("pause", "pausar"):
            result = plano.pause(
                payload.get("motivo") or "pausa pedida",
                payload.get("origem") or "chat")
        elif acao in ("cancel", "cancelar"):
            result = plano.cancel(
                payload.get("motivo") or "cancelamento pedido",
                payload.get("origem") or "chat")
        else:
            raise ValueError(f"ação inválida: {acao}")
        return {"status": "ok", "result": result}
    except (_planner.ErroPlanejador, ValueError, OSError) as exc:
        return _erro(exc)


@router.post("/documents/generate")
def documents_generate(payload: dict = None):
    """Documentos locais + preview; pptx/xlsx/docx/pdf geram binário real."""
    from tasks import local_documents as _docs
    from tasks import user_data as _user_data
    payload = payload or {}
    workspace = _user_data.workspace_dir()
    tipo = str(payload.get("tipo") or "documento").strip().lower()
    formato = str(payload.get("formato") or "").strip().lower()
    try:
        if tipo in ("apresentacao", "presentation"):
            gerar = (_docs.gerar_apresentacao_pptx if formato == "pptx"
                     else _docs.gerar_apresentacao)
            result = gerar(
                workspace, payload.get("nome") or "apresentacao",
                payload.get("titulo") or "Apresentação",
                payload.get("slides") or [],
                subtitulo=payload.get("subtitulo"),
                sobrescrever=bool(payload.get("sobrescrever")))
        elif tipo in ("planilha", "spreadsheet"):
            gerar = (_docs.gerar_planilha_xlsx if formato == "xlsx"
                     else _docs.gerar_planilha)
            result = gerar(
                workspace, payload.get("nome") or "planilha",
                payload.get("titulo") or "Planilha",
                payload.get("colunas") or [], payload.get("linhas") or [],
                sobrescrever=bool(payload.get("sobrescrever")))
        elif tipo in ("documento", "document"):
            if formato == "pdf":
                result = _docs.gerar_documento_pdf(
                    workspace, payload.get("nome") or "documento",
                    payload.get("titulo") or "Documento",
                    payload.get("secoes") or [],
                    sobrescrever=bool(payload.get("sobrescrever")))
            elif formato == "docx":
                result = _docs.gerar_documento_docx(
                    workspace, payload.get("nome") or "documento",
                    payload.get("titulo") or "Documento",
                    payload.get("secoes") or [],
                    sobrescrever=bool(payload.get("sobrescrever")))
            else:
                result = _docs.gerar_documento(
                    workspace, payload.get("nome") or "documento",
                    payload.get("titulo") or "Documento",
                    payload.get("secoes") or [],
                    formato=formato or "ambos",
                    sobrescrever=bool(payload.get("sobrescrever")))
        else:
            raise ValueError(f"tipo inválido: {tipo}")
        return {"status": "ok", "result": result,
                "preview_url": "/documents/preview?nome=" + str(
                    result.get("preview_arquivo") or "")}
    except (ValueError, OSError) as exc:
        return _erro(exc)


@router.get("/documents")
def documents_list():
    from tasks import local_documents as _docs
    from tasks import user_data as _user_data
    return {"status": "ok",
            "documentos": _docs.listar_documentos(
                _user_data.workspace_dir()),
            "capacidades": _docs.capacidades()}


@router.get("/documents/preview")
def documents_preview(nome: str):
    """Preview na conversa (iframe sandbox); só documentos da Myra."""
    from fastapi.responses import HTMLResponse as _HR
    from tasks import local_documents as _docs
    from tasks import user_data as _user_data
    conteudo = _docs.preview_html(_user_data.workspace_dir(), nome)
    if conteudo is None:
        return _HR("<p>Documento não encontrado.</p>", status_code=404)
    return _HR(conteudo)


# --- Mídias e Documentos: tudo o que a Myra gera, numa aba --------------
@router.get("/media-library")
def media_library_list():
    from tasks import media_library as _lib
    from tasks import user_data as _user_data
    return {"status": "ok", "itens": _lib.listar(_user_data.workspace_dir())}


@router.get("/media-library/download")
def media_library_download(caminho: str):
    from fastapi.responses import FileResponse as _FR
    from tasks import media_library as _lib
    from tasks import user_data as _user_data
    try:
        alvo = _lib.caminho_download(_user_data.workspace_dir(), caminho)
    except FileNotFoundError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)}, status_code=404)
    except ValueError as exc:
        return _erro(exc)
    return _FR(alvo, filename=alvo.name)


@router.post("/media-library/delete")
def media_library_delete(payload: dict = None):
    from tasks import media_library as _lib
    from tasks import user_data as _user_data
    try:
        return {"status": "ok", **_lib.excluir(
            _user_data.workspace_dir(), (payload or {}).get("caminho", ""))}
    except FileNotFoundError as exc:
        return JSONResponse({"status": "erro", "result": str(exc)}, status_code=404)
    except ValueError as exc:
        return _erro(exc)


# Mascote do widget: persistência real no backend (antes só existia no
# localStorage do WebView e "Salvar" não gravava nada no servidor, por
# isso olho/forma/tamanho se perdiam ao reabrir). Guardado em arquivo
# próprio na pasta de dados do usuário; expressão NÃO é configurável
# (segue o estado real) e qualquer campo fora da lista é recusado.
MASCOT_DEFAULTS = {
    "shape": "round", "colorMode": "identidade", "color": "#f5f5f4",
    "eyeColor": "", "eyeShape": "capsule", "size": "normal",
    "sounds": True,
}
_MASCOT_ENUMS = {
    "shape": {"round", "soft", "compact", "drop", "wide", "tall", "large"},
    "colorMode": {"identidade", "personalizada"},
    "eyeShape": {"capsule", "oval"},
    "size": {"pequeno", "normal", "grande"},
}


def _validar_mascote(payload, base=None):
    """Mescla ``payload`` (parcial ou completo) sobre ``base``/padrões,
    validando cada campo. Levanta ValueError sem gravar nada."""
    import re as _re
    if not isinstance(payload, dict):
        raise ValueError("mascot deve ser um objeto")
    desconhecidos = sorted(set(payload) - set(MASCOT_DEFAULTS))
    if desconhecidos:
        raise ValueError(
            "campos de mascote inválidos: " + ", ".join(desconhecidos))
    cfg = {**MASCOT_DEFAULTS, **(base or {})}
    for campo, valor in payload.items():
        if campo in _MASCOT_ENUMS:
            if valor not in _MASCOT_ENUMS[campo]:
                raise ValueError(f"{campo} inválido: {valor!r}")
            cfg[campo] = valor
        elif campo == "color":
            if not isinstance(valor, str) or not _re.fullmatch(
                    r"#[0-9a-fA-F]{6}", valor):
                raise ValueError(f"color inválida: {valor!r}")
            cfg[campo] = valor.lower()
        elif campo == "eyeColor":
            if valor == "":
                cfg[campo] = ""
            elif isinstance(valor, str) and _re.fullmatch(
                    r"#[0-9a-fA-F]{6}", valor):
                cfg[campo] = valor.lower()
            else:
                raise ValueError(f"eyeColor inválida: {valor!r}")
        elif campo == "sounds":
            if not isinstance(valor, bool):
                raise ValueError(f"sounds deve ser booleano: {valor!r}")
            cfg[campo] = valor
    return cfg


def _mascot_path():
    from tasks import user_data as _user_data
    return _user_data.data_dir() / "widget_mascot.json"


def _load_mascot():
    """Mascote salvo ou None (nunca salvo / arquivo inválido)."""
    import json as _json
    try:
        raw = _json.loads(_mascot_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict) or not raw:
        return None
    try:
        return _validar_mascote(raw)
    except ValueError:
        return None


def _save_mascot(cfg):
    import json as _json
    path = _mascot_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(_json.dumps(cfg, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    tmp.replace(path)
    return cfg


# --- Login local: bloqueio PIN/senha, logout, biometria opcional ---
@router.get("/lock/status")
def lock_status():
    from tasks import local_lock
    return local_lock.status()


@router.post("/lock/setup")
def lock_setup(payload: dict = None):
    from tasks import local_lock
    p = payload or {}
    try:
        return local_lock.setup(
            p.get("kind") or "pin", p.get("secret") or "",
            current=p.get("current") or "",
            auto_lock_minutes=p.get("auto_lock_minutes") or 0,
            biometric_enabled=bool(p.get("biometric_enabled")))
    except (ValueError, PermissionError) as exc:
        return _erro(exc)


@router.post("/lock/unlock")
def lock_unlock(payload: dict = None):
    from tasks import local_lock
    try:
        return local_lock.unlock((payload or {}).get("secret") or "")
    except PermissionError as exc:
        return _erro(exc)


@router.post("/lock/unlock-biometric")
def lock_unlock_biometric():
    from tasks import local_lock
    try:
        return local_lock.unlock_biometric()
    except PermissionError as exc:
        return _erro(exc)


@router.post("/lock/lock")
def lock_lock():
    from tasks import local_lock
    return local_lock.lock()


@router.post("/lock/remove")
def lock_remove(payload: dict = None):
    from tasks import local_lock
    try:
        return local_lock.remove((payload or {}).get("current") or "")
    except PermissionError as exc:
        return _erro(exc)


@router.post("/lock/settings")
def lock_settings(payload: dict = None):
    from tasks import local_lock
    p = payload or {}
    try:
        return local_lock.update_settings(
            p.get("current") or "",
            auto_lock_minutes=p.get("auto_lock_minutes"),
            biometric_enabled=p.get("biometric_enabled"))
    except (ValueError, PermissionError) as exc:
        return _erro(exc)


@router.get("/widget/preferences")
def widget_preferences():
    """Widget abre ao iniciar a Myra por padrão; configurável.
    ``mascot`` é None enquanto nunca foi salvo no backend (o frontend
    mantém/migra o que tiver no localStorage)."""
    from tasks import user_data as _user_data
    from tasks import widget_local_settings as _widget_local
    settings = _user_data.load_settings()
    return {"status": "ok",
            "widget_autostart": settings.get("widget_autostart", True),
            "mascot": _load_mascot(),
            "local": _widget_local.load()}


@router.post("/widget/preferences")
def widget_preferences_save(payload: dict = None):
    """Aceita ``widget_autostart`` e/ou ``mascot`` (parcial ou completo).
    Mascote inválido é recusado inteiro, sem gravar parcial."""
    from tasks import user_data as _user_data
    payload = payload or {}
    if not any(k in payload for k in
               ("widget_autostart", "mascot", "local")):
        return _erro(ValueError(
            "widget_autostart, mascot ou local é obrigatório"))
    mascot = _load_mascot()
    if "mascot" in payload:
        try:
            mascot = _validar_mascote(payload["mascot"], base=mascot)
        except ValueError as exc:
            return _erro(exc)
    settings = _user_data.load_settings()
    if "widget_autostart" in payload:
        settings = _user_data.save_settings(
            {"widget_autostart": bool(payload["widget_autostart"])})
    if "mascot" in payload:
        _save_mascot(mascot)
    from tasks import widget_local_settings as _wl
    local = (_wl.save(payload.get("local") or {})
             if "local" in payload else _wl.load())
    return {"status": "ok",
            "widget_autostart": settings.get("widget_autostart", True),
            "mascot": mascot, "local": local}


# --- Extras de vida diária + aprendizagem de comportamento ---
@router.get("/daily-life/status")
def daily_life_status():
    from tasks import daily_life
    return {"status": "ok", **daily_life.status()}


@router.post("/daily-life/{acao}")
def daily_life_acao(acao: str, payload: dict = None):
    from tasks import daily_life as dl
    p = payload or {}
    try:
        if acao == "personalidade":
            result = dl.definir_personalidade(p.get("nome"))
        elif acao == "reuniao":
            result = dl.modo_reuniao(bool(p.get("ativo")))
        elif acao == "clipboard":
            result = (dl.clipboard_definir(bool(p.get("ativo")))
                      if "ativo" in p else
                      dl.clipboard_registrar(p.get("texto", "")))
        elif acao == "posicao":
            result = dl.posicao_tela(p.get("tela"), p.get("x"), p.get("y"))
        elif acao == "retorno":
            result = dl.retorno_ausencia(p.get("ausente_desde"))
        elif acao == "dormir":
            result = dl.dormir_resumo()
        elif acao == "acordar":
            result = dl.acordar()
        elif acao == "contexto":
            result = dl.reagir_contexto(p.get("contexto", ""))
        elif acao == "evento":
            result = dl.registrar_evento(p.get("tipo", "geral"),
                                         p.get("texto", ""))
        elif acao == "aprender":
            result = dl.aprender_comportamento(p.get("titulo"),
                                               p.get("conteudo"))
        elif acao == "corrigir":
            result = dl.corrigir_comportamento(p.get("memory_id"),
                                               p.get("titulo"),
                                               p.get("conteudo"))
        elif acao == "esquecer":
            result = dl.esquecer_comportamento(p.get("memory_id"))
        else:
            raise ValueError("ação desconhecida: " + acao)
        return {"status": "ok", "result": result}
    except (ValueError, LookupError, PermissionError) as exc:
        return _erro(exc)
