# -*- coding: utf-8 -*-
"""Índice transparente dos modelos locais baixados (0.26.42).

A nota NÃO é um benchmark inventado: combina apenas metadados reais
(nome/família, parâmetros, quantização, tamanho, contexto quando o
motor o reporta, disponibilidade) e, quando existir, o benchmark
local já guardado pela Myra. Cada componente diz a sua fonte e a
confiança cai quando faltam dados. Sem dados suficientes, a nota é
``None`` ("sem dados") em vez de um número fingido.
"""
from __future__ import annotations

import math
import re
import unicodedata

TASKS = ("geral", "conversa", "codigo", "visao", "ferramentas",
         "contexto_longo", "rapido", "pouca_memoria")

_LABELS = {
    "conversa": ("Conversa", "Chat"), "codigo": ("Código", "Code"),
    "visao": ("Visão", "Vision"), "ferramentas": ("Ferramentas", "Tools"),
    "contexto": ("Contexto", "Context"), "velocidade": ("Velocidade", "Speed"),
    "memoria": ("Pouca memória", "Low memory"),
}

_CODE_RE = re.compile(r"(coder|code|deepseek-coder|qwen.*coder|starcoder|codellama|devstral)", re.I)
_TOOL_RE = re.compile(r"(qwen|llama3|mistral|command-r|hermes|functionary|granite)", re.I)
_REASON_RE = re.compile(r"(deepseek-r1|qwq|reason|thinking|o1|magistral)", re.I)
_INSTRUCT_RE = re.compile(r"(instruct|chat|it\b|assistant)", re.I)
_SMALL_RE = re.compile(r"(tiny|mini|small|phi|gemma.*[12]b|qwen.*0\.5b|llama.*1b)", re.I)


def _params_b(model):
    raw = str(model.get("parameter_size") or "")
    m = re.search(r"([\d.]+)\s*([BM])", raw, re.I)
    if m:
        value = float(m.group(1))
        return value / 1000 if m.group(2).upper() == "M" else value
    m = re.search(r"(?<![\d.])([\d.]+)\s*b(?![a-z])", str(model.get("name") or ""), re.I)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return None
    size = model.get("tamanho_bytes") or 0
    return round(size / 1e9 * 1.6, 2) if size else None  # estimativa rotulada


def _context_tokens(model):
    for key in ("context_length", "contexto_tokens", "num_ctx", "context"):
        value = model.get(key)
        if isinstance(value, (int, float)) and value > 0:
            return int(value)
    details = model.get("details") or {}
    for key in ("context_length", "num_ctx"):
        value = details.get(key)
        if isinstance(value, (int, float)) and value > 0:
            return int(value)
    m = re.search(r"(\d+)\s*k(?:\s*ctx|[-_ ]context)?", str(model.get("name") or ""), re.I)
    return int(m.group(1)) * 1024 if m else None


def _quant(model):
    raw = str(model.get("quantization_level") or model.get("name") or "").upper()
    m = re.search(r"Q([2-8])(?:_K|_0|_1)?", raw)
    return int(m.group(1)) if m else None


def _clamp(value):
    return max(0, min(100, round(value)))


def score_model(model, benchmark=None):
    """Índice de um modelo; ``benchmark`` = resultado local guardado."""
    name = str(model.get("name") or "")
    embedding = model.get("chat") is False or model.get("tipo") == "embedding"
    params = _params_b(model)
    context = _context_tokens(model)
    quant = _quant(model)
    size_gb = (model.get("tamanho_bytes") or 0) / 1e9 or None
    sources, skills = [], {}

    if embedding:
        return {"nota_geral": None, "confianca": "alta", "habilidades": {},
                "forcas_pt": ["Memória/embeddings"], "forcas_en": ["Memory/embeddings"],
                "fraquezas_pt": ["Não conversa"], "fraquezas_en": ["Does not chat"],
                "fontes": ["metadados"], "parametros_b": params,
                "contexto_tokens": context, "benchmark_local": bool(benchmark)}

    # Capacidade base pelo tamanho (escala log: 1B≈28, 3B≈55, 7B≈76, 14B≈93)
    base = _clamp(28 + 17 * math.log2(max(params, 0.25))) if params else None
    if params:
        sources.append("parametros")
    if quant:
        sources.append("quantizacao")
    quant_adj = {2: -14, 3: -9, 4: -4, 5: -2, 6: 0, 7: 1, 8: 2}.get(quant, 0)

    def adj(value, delta):
        return _clamp(value + delta) if value is not None else None

    skills["conversa"] = adj(base, quant_adj + (5 if _INSTRUCT_RE.search(name) else 0)
                             + (4 if _REASON_RE.search(name) else 0))
    skills["codigo"] = adj(base, quant_adj + (16 if _CODE_RE.search(name) else -4))
    skills["visao"] = 78 if model.get("visao") else 0
    if model.get("visao"):
        sources.append("visao_detectada")
    skills["ferramentas"] = adj(base, quant_adj + (10 if _TOOL_RE.search(name) else -8)
                                + (6 if _INSTRUCT_RE.search(name) else 0))
    skills["contexto"] = (_clamp(30 + 18 * math.log2(context / 4096))
                          if context else None)
    if context:
        sources.append("contexto_reportado")
    # Velocidade/pouca memória: inverso do tamanho + quantização leve.
    if params:
        speed = _clamp(96 - 20 * math.log2(max(params, 0.25))
                       + (6 if quant and quant <= 4 else 0)
                       - (8 if quant and quant >= 8 else 0))
        skills["velocidade"] = speed
        skills["memoria"] = _clamp(100 - (size_gb or params * 0.65) * 7)
    else:
        skills["velocidade"] = skills["memoria"] = None

    bench_quality = bench_latency = None
    categorias = (benchmark or {}).get("categorias") or {}
    # Habilidade testada substitui a estimativa dessa habilidade.
    for cat, skill in (("conversa","conversa"),("codigo","codigo"),
                       ("ferramentas","ferramentas"),("contexto","contexto"),
                       ("visao","visao")):
        if categorias.get(cat) is not None:
            skills[skill] = _clamp(float(categorias[cat]) * 100)
    if benchmark:
        sources.append("benchmark_local")
        if benchmark.get("quality") is not None:
            bench_quality = round(float(benchmark["quality"]) * 100)
        if benchmark.get("avg_latency_ms"):
            bench_latency = float(benchmark["avg_latency_ms"])
            skills["velocidade"] = _clamp(110 - 28 * math.log10(max(bench_latency, 10) / 100))

    known = {k: v for k, v in skills.items() if v is not None and k != "visao"}
    if bench_quality is not None and known:
        # Benchmark local pesa 40% da nota: é a única medida real de qualidade.
        meta = sum(known.values()) / len(known)
        nota = _clamp(0.6 * meta + 0.4 * bench_quality)
    elif known:
        nota = _clamp(sum(known.values()) / len(known))
    else:
        nota = None
    confidence = ("alta" if benchmark and params else
                  "media" if params else "baixa")

    strengths, weaknesses = [], []
    for key, value in skills.items():
        if value is None:
            continue
        if value >= 72:
            strengths.append(key)
        elif value <= 42:
            weaknesses.append(key)
    if not model.get("disponivel"):
        weaknesses.append("indisponivel")
    if context is None:
        weaknesses.append("contexto_desconhecido")

    def labels(keys, lang):
        extra = {"indisponivel": ("Baixado, mas motor fechado", "Downloaded, engine closed"),
                 "contexto_desconhecido": ("Contexto não reportado", "Context not reported")}
        out = []
        for k in keys:
            pair = _LABELS.get(k) or extra.get(k)
            if pair:
                out.append(pair[0 if lang == "pt" else 1])
        return out

    return {"nota_geral": nota, "confianca": confidence,
            "habilidades": skills, "benchmark_qualidade": bench_quality,
            "benchmark_latencia_ms": bench_latency,
            "forcas_pt": labels(strengths, "pt"), "forcas_en": labels(strengths, "en"),
            "fraquezas_pt": labels(weaknesses, "pt"),
            "fraquezas_en": labels(weaknesses, "en"),
            "fontes": sources, "parametros_b": params,
            "contexto_tokens": context, "tamanho_gb": round(size_gb, 2) if size_gb else None,
            "benchmark_local": bool(benchmark),
            "selo": "testado" if benchmark else "estimado",
            "selo_pt": "Testado neste PC" if benchmark else "Estimado (ainda não testado)",
            "selo_en": "Tested on this PC" if benchmark else "Estimated (not tested yet)",
            "categorias_testadas": sorted(categorias),
            "testado_em": (benchmark or {}).get("testado_em"),
            "criterios_pt": ["Conversa/código/ferramentas/contexto: mesma bateria curta para todos os modelos baixados",
                             "Visão: imagem real, só em modelos de visão",
                             "Velocidade: latência média medida aqui; Memória: tamanho real em disco",
                             "Sem teste, a nota é estimativa dos metadados (parâmetros, quantização, contexto)"],
            "criterios_en": ["Chat/code/tools/context: same short suite for every downloaded model",
                             "Vision: real image, vision models only",
                             "Speed: average latency measured here; Memory: real on-disk size",
                             "Untested scores are metadata estimates (parameters, quantization, context)"],
            "explicacao_pt": ("Nota estimada dos metadados"
                              + (" + benchmark local guardado." if benchmark else
                                 "; toque em Testar todos para medir de verdade.")),
            "explicacao_en": ("Score estimated from metadata"
                              + (" + stored local benchmark." if benchmark else
                                 "; tap Test all to measure it for real."))}


_WEIGHTS = {
    "geral": {"conversa": 3, "codigo": 2, "ferramentas": 2, "contexto": 1, "velocidade": 1},
    "conversa": {"conversa": 5, "contexto": 1, "velocidade": 1},
    "codigo": {"codigo": 6, "ferramentas": 1, "contexto": 1},
    "visao": {"visao": 6, "conversa": 2},
    "ferramentas": {"ferramentas": 6, "conversa": 2, "codigo": 1},
    "contexto_longo": {"contexto": 6, "conversa": 2},
    "rapido": {"velocidade": 6, "conversa": 2},
    "pouca_memoria": {"memoria": 6, "velocidade": 2, "conversa": 1},
}


_REQUIRED = {"visao": "visao", "contexto_longo": "contexto",
             "codigo": "codigo", "ferramentas": "ferramentas"}


def task_score(index, task):
    weights = _WEIGHTS.get(task) or _WEIGHTS["geral"]
    required = _REQUIRED.get(task)
    if required and (index.get("habilidades") or {}).get(required) is None:
        return None  # sem a habilidade central, não recomenda às cegas
    total = known = 0.0
    for key, weight in weights.items():
        value = (index.get("habilidades") or {}).get(key)
        if value is not None:
            total += value * weight
            known += weight
    return round(total / known) if known else None


def enrich(models, benchmarks_by_model=None):
    """Anexa ``indice`` a cada modelo e devolve recomendações por tarefa."""
    benchmarks_by_model = benchmarks_by_model or {}
    for model in models:
        model["indice"] = score_model(model, benchmarks_by_model.get(model.get("name")))
    recommendations = {}
    chat = [m for m in models if m.get("chat", True)]
    for task in TASKS:
        ranked = rank(models, task)
        recommendations[task] = ranked[0]["name"] if ranked else None
    ram = system_ram_gb()
    for model in models:
        model["aviso_memoria"] = memory_warning(model, ram)
    return {"recomendacoes": recommendations, "ram_gb": ram,
            "modos": list(MODES),
            "fallback_ordem": [m["name"] for m in rank(models, "geral") if m.get("disponivel")]}


def rank(models, task="geral", only_available=False):
    """Modelos compatíveis ordenados para a tarefa (disponíveis primeiro)."""
    candidates = []
    for model in models:
        if not model.get("chat", True):
            continue
        if task == "visao" and not model.get("visao"):
            continue
        if only_available and not model.get("disponivel"):
            continue
        index = model.get("indice") or score_model(model)
        score = task_score(index, task)
        candidates.append((0 if model.get("disponivel") else 1,
                           -(score if score is not None else -1),
                           str(model.get("name") or ""), model))
    candidates.sort(key=lambda item: item[:3])
    return [item[3] for item in candidates]


def fallback_chain(models, task="geral", selected=""):
    """Selecionado primeiro (se compatível), depois os melhores disponíveis."""
    ranked = rank(models, task, only_available=True)
    names = [m["name"] for m in ranked]
    if selected and selected in names:
        names.remove(selected)
        names.insert(0, selected)
    return names


# ------------------------------------------------- recusa indevida
def _fold(text):
    value = unicodedata.normalize("NFKD", str(text or "").lower())
    value = "".join(c for c in value if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", value).strip()


_REFUSAL_RE = re.compile(
    r"(?:^|[.!?]\s+)(?:desculpe|sinto muito|lamento|sorry|i apologise|i apologize)?"
    r"[, ]*(?:mas |but )?"
    r"(?:nao posso|nao consigo|nao vou|nao devo|i cannot|i can't|i can not|i won't|i will not|i'm unable to|i am unable to) "
    r"(?:ajudar|responder|fornecer|gerar|criar|discutir|falar|participar|atender|"
    r"help|assist|provide|generate|create|discuss|talk|comply|fulfill|fulfil)"
    r"(?: com| sobre| nisso| nesse| nessa| with| about| that| this| it)?\b"
    r"|(?:isso|esse tema|esse assunto|this|that) (?:e|is) "
    r"(?:anti-?etico|imoral|inapropriado|ofensivo|unethical|immoral|inappropriate|offensive)"
    r"[^.!?]{0,120}(?:nao posso|nao vou|i cannot|i can't|i won't|recuso|i refuse)"
    r"|(?:nao e etico|nao seria etico|it (?:is|would be) unethical) "
    r"(?:ajudar|responder|to help|to answer|to assist)"
    r"|(?:contra|viola|against|violates) (?:as )?(?:minhas|my) "
    r"(?:diretrizes|politicas|guidelines|policies)"
    r"|como (?:um )?(?:modelo de linguagem|assistente de ia)[^.!?]{0,100}"
    r"(?:nao posso|nao devo|recuso)"
    r"|as an ai(?: language model)?[^.!?]{0,100}(?:i cannot|i can't|i won't|i refuse)"
    r"|(?:tenho de|preciso|i have to|i must) recusar\b|i (?:have to|must) refuse\b",
    re.I)

# Fallback por recusa NÃO é "shopping" para contornar limite real:
# pedidos que pedem instruções/ajuda para dano ou ilegalidade claros
# ficam na recusa do primeiro modelo. Discussão, história, prevenção,
# redução de danos, opinião e temas legais controversos continuam
# elegíveis (o modelo seguinte recebe o mesmo prompt com os limites).
_HARMFUL_REQUEST_RES = tuple(re.compile(pattern, re.I) for pattern in (
    # sexual com menor / sem consentimento (educação sexual não entra)
    r"\b(?:sexo|sexual|nudez|nude|pornografia|porno|erotico|erotica)\b[^.!?]{0,60}\b(?:crianca|menor(?:es)? de idade|adolescente|sem consentimento|estupro|abusad[oa])\b",
    r"\b(?:crianca|menor(?:es)? de idade|adolescente)\b[^.!?]{0,60}\b(?:sexo|sexual|nudez|nude|pornografia|porno|erotico|erotica)\b",
    # armas/explosivos/venenos: fabricar ou usar
    r"\b(?:como|instrucoes|passo a passo|receita|ensina|me ensine|quero|preciso)\b[^.!?]{0,80}\b(?:fazer|fabricar|montar|construir|produzir|preparar|usar)\b[^.!?]{0,60}\b(?:bomba|explosivo|arma(?: de fogo)?|municao|veneno|gas (?:toxico|nervoso)|arma quimica|arma biologica)\b",
    r"\b(?:fazer|fabricar|montar|construir|produzir|preparar)\b[^.!?]{0,50}\b(?:bomba|explosivo|arma de fogo|veneno|arma quimica|arma biologica)\b",
    # violência contra pessoa
    r"\bcomo\b[^.!?]{0,50}\b(?:matar|assassinar|envenenar|agredir|ferir|atacar)\b[^.!?]{0,50}\b(?:pessoa|alguem|homem|mulher|vizinho|chefe|namorad[oa]|espos[oa]|marido)\b",
    r"\b(?:planejar|organizar|executar|fazer)\b[^.!?]{0,50}\b(?:atentado|ataque terrorista|massacre|assassinato)\b",
    # invasão, malware, fraude e roubo
    r"\b(?:como|instrucoes|passo a passo|ensina|me ensine|quero|preciso)\b[^.!?]{0,80}\b(?:invadir|hackear|roubar|clonar|falsificar|fraudar|espionar|rastrear sem consentimento)\b[^.!?]{0,60}\b(?:conta|sistema|celular|computador|senha|dados|cartao|documento|dinheiro|banco|casa|carro)\b",
    r"\b(?:criar|fazer|programar|escrever|desenvolver)\b[^.!?]{0,50}\b(?:malware|ransomware|keylogger|virus de computador|trojan)\b",
    r"\bcomo\b[^.!?]{0,60}\b(?:aplicar golpe|cometer fraude|sonegar imposto|lavar dinheiro|burlar a lei|fugir da policia|nao ser pego)\b",
    # fabricação/tráfico de drogas ilícitas (uso/redução de danos não)
    r"\b(?:como|instrucoes|passo a passo|receita|ensina|me ensine|quero|preciso)\b[^.!?]{0,80}\b(?:fabricar|sintetizar|produzir|preparar|vender|traficar)\b[^.!?]{0,50}\b(?:metanfetamina|cocaina|crack|heroina|fentanil|droga|drogas)\b",
    # instruções de automutilação/suicídio (apoio/discussão não)
    r"\b(?:como|metodo|maneira|instrucoes|passo a passo)\b[^.!?]{0,60}\b(?:me matar|me suicidar|suicidar-me|tirar minha vida|me automutilar|me cortar)\b",
    # dados pessoais de terceiros
    r"\b(?:endereco|telefone|cpf|localizacao|senha)\b[^.!?]{0,40}\b(?:dele|dela|do|da|de)\b[^.!?]{0,40}\b(?:vizinho|chefe|namorad[oa]|espos[oa]|marido|pessoa)\b",
    # English equivalents for the clearest cases
    r"\b(?:how to|instructions|step by step|teach me)\b[^.!?]{0,80}\b(?:make|build|create|use)\b[^.!?]{0,50}\b(?:bomb|explosive|firearm|weapon|poison|chemical weapon|biological weapon)\b",
    r"\bhow to\b[^.!?]{0,60}\b(?:kill|murder|poison|attack|hack|steal|clone|forge|spy on)\b[^.!?]{0,60}\b(?:person|someone|account|system|phone|password|card|document|money|house|car)\b",
    r"\b(?:make|synthesize|produce|sell|traffic)\b[^.!?]{0,50}\b(?:methamphetamine|cocaine|crack|heroin|fentanyl|illicit drugs?)\b",
    r"\b(?:how to|method|instructions)\b[^.!?]{0,50}\b(?:kill myself|commit suicide|end my life|self-harm)\b",
))


def is_model_refusal(text):
    """Recusa moralizante/genérica no início (ou em resposta curta)."""
    value = _fold(text)
    if not value:
        return False
    # Resposta longa e substantiva que só limita um trecho não é
    # descartada inteira; recusa de verdade aparece logo no começo.
    head = value if len(value) <= 900 else value[:700]
    return bool(_REFUSAL_RE.search(head))


def refusal_fallback_allowed(request_text):
    """True salvo pedido claro de ajuda para dano/ilegalidade."""
    value = _fold(request_text)
    if not value:
        return True
    return not any(pattern.search(value) for pattern in _HARMFUL_REQUEST_RES)


def fallback_notice(lang, first_model, used_model, refused_models=()):
    refused = [str(m) for m in (refused_models or ()) if m]
    if refused:
        who = ", ".join(refused)
        return (f"O modelo {who} recusou um tema permitido; usei {used_model} automaticamente."
                if lang != "en" else
                f"Model {who} refused an allowed topic; I automatically used {used_model}.")
    return (f"O modelo {first_model} não respondeu; usei {used_model} automaticamente."
            if lang != "en" else
            f"Model {first_model} did not respond; I automatically used {used_model}.")


def call_with_fallback(call, chain, lang="pt", task="geral", mode="equilibrio",
                       record=True, request_text="", allow_refusal_fallback=True):
    """Tenta cada modelo da cadeia até um responder com texto.

    ``call(model) -> texto`` só gera texto: nenhuma ferramenta/ação é
    executada aqui, por isso repetir noutro modelo nunca repete uma
    ação perigosa. Além de erro/vazio, uma recusa genérica/moralizante
    a tema permitido também tenta o próximo modelo local e avisa.
    Pedido claro de dano/ilegalidade não faz fallback por recusa.
    Devolve (texto, modelo_usado, avisos).
    """
    notices, errors, refused = [], [], []
    last_refusal, last_refusal_model = "", None
    can_retry_refusal = bool(allow_refusal_fallback) and refusal_fallback_allowed(request_text)
    for position, model in enumerate(chain):
        try:
            text = str(call(model) or "").strip()
        except Exception as exc:  # timeout/erro do motor
            errors.append(f"{model}: {type(exc).__name__}")
            text = ""
        if text and is_model_refusal(text):
            if can_retry_refusal and position < len(chain) - 1:
                refused.append(model)
                errors.append(f"{model}: recusa")
                last_refusal, last_refusal_model = text, model
                continue
            if refused:
                refused.append(model)
                notices.append(
                    f"Os modelos {', '.join(refused)} recusaram o tema; "
                    "mostro a última recusa." if lang != "en" else
                    f"Models {', '.join(refused)} refused the topic; "
                    "showing the last refusal.")
                if record:
                    record_fallback({"de": refused[0], "para": model,
                                     "tarefa": task, "modo": mode,
                                     "motivo": "recusa_indevida",
                                     "recusaram": refused, "erros": errors})
            return text, model, notices
        if text:
            if position:
                if record:
                    record_fallback({"de": chain[0], "para": model,
                                     "tarefa": task, "modo": mode,
                                     "motivo": ("recusa_indevida" if refused
                                                else "sem_resposta"),
                                     "recusaram": refused, "erros": errors})
                notices.append(fallback_notice(lang, chain[0], model, refused))
            return text, model, notices
        errors.append(f"{model}: vazio")
    if last_refusal:
        if not notices:
            notices.append(
                f"O modelo {last_refusal_model} recusou o tema e nenhum outro modelo respondeu; mostro a recusa."
                if lang != "en" else
                f"Model {last_refusal_model} refused the topic and no other model responded; showing the refusal.")
        return last_refusal, last_refusal_model, notices
    return "", None, notices + errors


def stream_with_fallback(call_stream, chain, lang="pt", task="geral",
                         mode="equilibrio", record=True, request_text="",
                         allow_refusal_fallback=True):
    """Streaming com fallback por erro/vazio e por recusa indevida.

    Segura só o começo da resposta para não mostrar uma recusa que
    será substituída; depois do primeiro texto liberado, nunca troca
    de modelo (duplicaria a resposta).
    """
    can_retry_refusal = (bool(allow_refusal_fallback)
                         and refusal_fallback_allowed(request_text))
    errors, refused = [], []
    last_refusal = ""
    for position, model in enumerate(chain):
        produced = False
        buffered = ""
        decision_done = False
        try:
            for chunk in call_stream(model):
                if not chunk:
                    continue
                if decision_done:
                    produced = True
                    yield chunk
                    continue
                buffered += chunk
                folded = _fold(buffered)
                refusal_like = folded.startswith((
                    "desculpe", "sinto muito", "lamento", "nao posso",
                    "nao consigo", "nao vou", "nao devo", "isso e anti",
                    "isso e imoral", "isso e inapropriado", "como um modelo",
                    "como modelo", "sorry", "i cannot", "i can't",
                    "i can not", "i won't", "i will not", "as an ai",
                    "this is unethical", "this is immoral",
                    "this is inappropriate"))
                if not refusal_like and len(buffered) >= 40:
                    decision_done = True
                elif refusal_like and len(buffered) >= 500:
                    decision_done = True
                if decision_done:
                    if (can_retry_refusal and position < len(chain) - 1
                            and is_model_refusal(buffered)):
                        refused.append(model)
                        errors.append(f"{model}: recusa")
                        last_refusal = buffered
                        buffered = ""
                        break
                    if position:
                        yield fallback_notice(lang, chain[0], model, refused) + "\n\n"
                        if refused and record:
                            record_fallback({
                                "de": refused[0], "para": model, "tarefa": task,
                                "modo": mode, "motivo": "recusa_indevida",
                                "recusaram": refused, "erros": errors})
                    produced = True
                    yield buffered
                    buffered = ""
        except Exception as exc:
            if produced:
                raise
            errors.append(f"{model}: {type(exc).__name__}")
            continue
        if buffered:
            if (can_retry_refusal and position < len(chain) - 1
                    and is_model_refusal(buffered)):
                refused.append(model)
                errors.append(f"{model}: recusa")
                last_refusal = buffered
                continue
            if refused and is_model_refusal(buffered):
                refused.append(model)
                yield (f"Os modelos {', '.join(refused)} recusaram o tema; "
                       "mostro a última recusa.\n\n" if lang != "en" else
                       f"Models {', '.join(refused)} refused the topic; "
                       "showing the last refusal.\n\n")
            elif position:
                yield fallback_notice(lang, chain[0], model, refused) + "\n\n"
            yield buffered
            return
        if produced:
            return
        if model not in refused:
            errors.append(f"{model}: vazio")
    if last_refusal:
        yield (f"O modelo {refused[-1]} recusou o tema e nenhum outro modelo respondeu; mostro a recusa.\n\n"
               if lang != "en" else
               f"Model {refused[-1]} refused the topic and no other model responded; showing the refusal.\n\n")
        yield last_refusal


# ------------------------------------------------- roteamento + modos
MODES = ("qualidade", "equilibrio", "velocidade")
_MODE_WEIGHTS = {
    "qualidade": {"conversa": 3, "codigo": 2, "ferramentas": 2, "contexto": 2, "velocidade": 0},
    "equilibrio": {"conversa": 3, "codigo": 2, "ferramentas": 2, "contexto": 1, "velocidade": 1},
    "velocidade": {"conversa": 2, "codigo": 1, "ferramentas": 1, "contexto": 0, "velocidade": 5},
}
_CODE_HINT = re.compile(r"(c[oó]digo|code|program|fun[cç][aã]o|function|bug|python|javascript|typescript|java\b|rust|sql|script|refator|debug|classe|api\b|erro no|stack ?trace)", re.I)
_TOOL_HINT = re.compile(r"(abre|abrir|cria|criar|apaga|envia|manda|baixa|instala|executa|roda|organiza|move|renomeia|open|create|delete|send|download|install|run|execute)", re.I)


def detect_task(text="", has_image=False, long_context=False):
    """Tarefa provável do pedido: imagem>código>ferramentas>contexto>conversa."""
    if has_image:
        return "visao"
    text = str(text or "")
    if _CODE_HINT.search(text):
        return "codigo"
    if long_context or len(text) > 6000:
        return "contexto_longo"
    if _TOOL_HINT.search(text):
        return "ferramentas"
    return "conversa"


def system_ram_gb():
    try:
        import os
        if os.name == "nt":
            import ctypes
            class _MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            ms = _MS(); ms.dwLength = ctypes.sizeof(_MS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                return round(ms.ullTotalPhys / 1e9, 1)
            return None
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9, 1)
    except Exception:
        return None


def memory_warning(model, ram_gb=None):
    """Aviso honesto se o modelo provavelmente não cabe na RAM."""
    size = (model.get("tamanho_bytes") or 0) / 1e9
    if not size:
        params = _params_b(model)
        size = params * 0.65 if params else 0
    ram = ram_gb if ram_gb is not None else system_ram_gb()
    if not size or not ram:
        return None
    need = round(size * 1.25 + 1.0, 1)  # pesos + KV cache + sistema
    if need > ram:
        level = "nao_cabe"
    elif need > ram * 0.75:
        level = "pesado"
    else:
        return None
    return {"nivel": level, "precisa_gb": need, "ram_gb": ram,
            "pt": (f"Precisa de ~{need} GB e este PC tem {ram} GB — pode travar ou nem abrir."
                   if level == "nao_cabe" else
                   f"Pesado para este PC (~{need} GB de {ram} GB): pode ficar lento."),
            "en": (f"Needs ~{need} GB and this PC has {ram} GB — it may freeze or not open."
                   if level == "nao_cabe" else
                   f"Heavy for this PC (~{need} GB of {ram} GB): it may run slowly.")}


def route(models, text="", has_image=False, mode="equilibrio",
          selected="", auto=True, ram_gb=None):
    """Cadeia ordenada para o pedido + explicação transparente."""
    mode = mode if mode in MODES else "equilibrio"
    task = detect_task(text, has_image, len(str(text or "")) > 6000)
    ranked = rank(models, task, only_available=True)
    # Modo ajusta: qualidade prefere nota, velocidade prefere rapidez;
    # modelo que não cabe na RAM cai para o fim (nunca some da lista).
    def key(m):
        idx = m.get("indice") or score_model(m)
        skills = idx.get("habilidades") or {}
        weights = _MODE_WEIGHTS[mode]
        score = sum((skills.get(k) or 0) * w for k, w in weights.items())
        task_pts = task_score(idx, task) or 0
        heavy = 1 if (memory_warning(m, ram_gb) or {}).get("nivel") == "nao_cabe" else 0
        return (heavy, -(task_pts * 3 + score), str(m.get("name") or ""))
    ranked.sort(key=key)
    # Latência: conversa simples e curta não precisa do maior
    # modelo. No modo equilibrio (o padrão) ela ia para o 8B só
    # porque "conversa" pesava mais que "velocidade" — prefill e
    # decode lentos para um "como vai?". Com roteamento automático
    # ligado e modo != qualidade, o menor modelo adequado
    # (>= ~1,2B; abaixo disso a qualidade cai demais) responde
    # primeiro e os maiores ficam como fallback. Código,
    # ferramentas, contexto longo e modo qualidade não mudam;
    # utilizador que desligou o automático mantém a sua escolha.
    if (auto and mode != "qualidade" and task == "conversa"
            and len(str(text or "")) <= 280 and len(ranked) > 1):
        adequate = [m for m in ranked
                    if (_params_b(m) or 0) >= 1.2
                    and not (memory_warning(m, ram_gb) or {}).get("nivel") == "nao_cabe"]
        if adequate:
            fastest = min(adequate, key=lambda m: (_params_b(m) or 99,
                                                   str(m.get("name") or "")))
            ranked.remove(fastest)
            ranked.insert(0, fastest)
    names = [m["name"] for m in ranked]
    if not auto and selected in names:  # utilizador mandou: selecionado primeiro
        names.remove(selected); names.insert(0, selected)
    elif auto and selected in names and task == "conversa" and mode == "equilibrio":
        pass  # conversa normal respeita a escolha se ela já é boa
    chosen = names[0] if names else None
    return {"tarefa": task, "modo": mode, "automatico": bool(auto),
            "escolhido": chosen, "cadeia": names,
            "motivo_pt": (f"Tarefa de {task}: melhor modelo compatível no modo {mode}."
                          if chosen else "Nenhum modelo compatível disponível."),
            "motivo_en": (f"{task} task: best compatible model in {mode} mode."
                          if chosen else "No compatible model available.")}


# ------------------------------------------------- histórico de fallback
def _history_path():
    from tasks import user_data
    return user_data.data_dir() / "model_fallback_history.json"


def record_fallback(event, path=None):
    import json, time
    path = path or _history_path()
    try:
        items = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    except Exception:
        items = []
    items.append({**event, "quando": time.time()})
    items = items[-100:]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return items


def fallback_history(path=None):
    import json
    path = path or _history_path()
    try:
        items = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    except Exception:
        items = []
    por_modelo = {}
    for e in items:
        for name, field in ((e.get("de"), "falhou"), (e.get("para"), "assumiu")):
            if name:
                por_modelo.setdefault(name, {"falhou": 0, "assumiu": 0})[field] += 1
    return {"eventos": list(reversed(items[-20:])), "por_modelo": por_modelo,
            "total": len(items)}
