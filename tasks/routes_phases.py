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
    steer (orientar sem parar), interrupt (reconhecida e retomável).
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
                payload.get("motivo") or "interrupção pedida")
        else:
            raise ValueError(f"ação inválida: {acao}")
        return {"status": "ok", "result": result}
    except (_planner.ErroPlanejador, ValueError, OSError) as exc:
        return _erro(exc)


@router.post("/documents/generate")
def documents_generate(payload: dict = None):
    """Documentos locais + preview; formato pptx/xlsx/docx gera binário OOXML."""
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
            if formato == "docx":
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


@router.get("/widget/preferences")
def widget_preferences():
    """Widget abre ao iniciar a Myra por padrão; configurável."""
    from tasks import user_data as _user_data
    settings = _user_data.load_settings()
    return {"status": "ok",
            "widget_autostart": settings.get("widget_autostart", True)}


@router.post("/widget/preferences")
def widget_preferences_save(payload: dict = None):
    from tasks import user_data as _user_data
    payload = payload or {}
    if "widget_autostart" not in payload:
        return _erro(ValueError("widget_autostart é obrigatório"))
    settings = _user_data.save_settings(
        {"widget_autostart": bool(payload["widget_autostart"])})
    return {"status": "ok",
            "widget_autostart": settings.get("widget_autostart", True)}
