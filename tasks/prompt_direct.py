"""Pedidos diretos determinísticos do prompt (plataforma/widget/voz).

Volume, timer, resumo do dia, documento simples e esquecer memória não
dependem do modelo local escolher a ferramenta: executam de verdade ou
dizem honestamente por que não. Devolve (item, texto) ou None.
"""
from __future__ import annotations

import re
import unicodedata


def _norm(t):
    return unicodedata.normalize("NFKD", str(t or "").lower()).encode(
        "ascii", "ignore").decode()


def _volume(low):
    if "volume" not in low and not re.search(r"\b(mudo|mute|silencia|silenciar)\b", low):
        return None
    from tasks import system_volume
    m = re.search(r"volume[^0-9]{0,20}(\d{1,3})\s*%?", low)
    if m:
        r = system_volume.set_volume(min(100, int(m.group(1))))
        if r.get("erro") or r.get("status") == "erro":
            return None, f"Não consegui mudar o volume: {r.get('erro') or r.get('result') or 'sistema recusou'}."
        return r, f"Volume do computador em {min(100, int(m.group(1)))}%."
    if re.search(r"\b(aumenta|aumentar|sobe|subir|mais alto|louder)\b", low):
        atual = system_volume.get_volume()
        base = atual.get("volume")
        if base is None:
            return None, "Não consegui ler o volume atual do computador."
        novo = min(100, int(base) + 10)
        system_volume.set_volume(novo)
        return {"volume": novo}, f"Volume aumentado para {novo}%."
    if re.search(r"\b(diminui|diminuir|baixa|baixar|mais baixo|quieter)\b", low):
        atual = system_volume.get_volume()
        base = atual.get("volume")
        if base is None:
            return None, "Não consegui ler o volume atual do computador."
        novo = max(0, int(base) - 10)
        system_volume.set_volume(novo)
        return {"volume": novo}, f"Volume diminuído para {novo}%."
    if re.search(r"\b(mudo|mute|silencia|silenciar|desliga o som)\b", low):
        system_volume.set_volume(None, True)
        return {"muted": True}, "Som do computador silenciado."
    if re.search(r"\b(desmuta|unmute|liga o som|tira o mudo)\b", low):
        system_volume.set_volume(None, False)
        return {"muted": False}, "Som do computador ligado de novo."
    if re.search(r"\b(qual|quanto|como esta|status)\b", low):
        atual = system_volume.get_volume()
        if atual.get("volume") is None:
            return None, "Não consegui ler o volume do computador agora."
        return atual, f"O volume do computador está em {int(atual['volume'])}%."
    return None


def _timer(t, low):
    if not re.search(r"\b(timer|cronometro|temporizador|contagem regressiva)\b", low):
        return None
    from tasks import music
    if re.search(r"\b(cancela|cancelar|encerra|desliga|apaga)\b", low):
        music.enviar_comando_reproducao({"acao": "timer", "destino": "widget",
                                         "termo": "cancelar"})
        return {}, "Timer cancelado no widget."
    seg = 0.0
    for padrao, mult in ((r"(\d+(?:[.,]\d+)?)\s*(?:h|hora|horas)\b", 3600),
                         (r"(\d+(?:[.,]\d+)?)\s*(?:min|minuto|minutos)\b", 60),
                         (r"(\d+(?:[.,]\d+)?)\s*(?:seg|segundo|segundos)\b", 1)):
        m = re.search(padrao, low)
        if m:
            seg += float(m.group(1).replace(",", ".")) * mult
    music.enviar_comando_reproducao({"acao": "timer", "destino": "widget",
                                     "termo": str(int(seg)), "origem": "chat"})
    if seg:
        rotulo = (f"{int(seg // 60)} min" if seg >= 60 and seg % 60 == 0
                  else f"{int(seg)} segundos" if seg < 60 else f"{int(seg // 60)} min {int(seg % 60)}s")
        return {"segundos": seg}, f"Timer de {rotulo} iniciado no widget — ele substitui o relógio e avisa no fim."
    return {"segundos": 0}, "Cronômetro iniciado no widget, contando o tempo decorrido."


def _resumo(low):
    if not re.search(r"\b(resumo do (meu )?dia|resumo diario|daily (summary|briefing)|"
                     r"como (esta|vai) (o )?meu dia|o que (eu )?tenho (para )?hoje)\b", low):
        return None
    from tasks import daily_briefing
    b = daily_briefing.build()
    return b, b["texto"]


def _documento(t, low):
    m = re.search(r"\b(?:cria|criar|crie|gera|gerar|faz|fazer|monta|montar)\b\s+"
                  r"(?:um|uma)?\s*(pdf|docx|documento|apresentacao|pptx|planilha|xlsx)\b\s*(.*)",
                  low)
    if not m:
        return None
    tipo = m.group(1)
    tema = re.sub(r"^(sobre|de|do|da|com|para)\s+", "", m.group(2).strip(" .!?")) or "Documento"
    titulo = tema[:80].capitalize()
    from tasks import local_documents as docs, user_data
    ws = user_data.workspace_dir()
    nome = re.sub(r"[^a-z0-9]+", "-", _norm(titulo)).strip("-")[:50] or "documento"
    secoes = [{"titulo": titulo, "texto": f"Documento criado pela Myra sobre: {tema}."}]
    try:
        if tipo == "pdf":
            r = docs.gerar_documento_pdf(ws, nome, titulo, secoes, sobrescrever=True)
        elif tipo in ("docx", "documento"):
            r = docs.gerar_documento_docx(ws, nome, titulo, secoes, sobrescrever=True)
        elif tipo in ("apresentacao", "pptx"):
            r = docs.gerar_apresentacao_pptx(
                ws, nome, titulo, [{"titulo": titulo, "texto": tema}],
                sobrescrever=True)
        else:
            r = docs.gerar_planilha_xlsx(ws, nome, titulo, ["Item"], [[tema]],
                                         sobrescrever=True)
    except Exception as exc:
        return None, f"Não consegui gerar o arquivo ({type(exc).__name__}: {exc})."
    arquivo = r.get("arquivo") or r.get("path") or r.get("caminho") or nome
    return r, (f"Criei “{titulo}” ({tipo.upper()}): {arquivo}. Está na aba "
               "Mídias e Documentos para baixar ou excluir. Se quiser, peça "
               "para eu detalhar o conteúdo.")


def _esquecer(t, low):
    m = re.search(r"\b(?:esquece|esquecer|apaga da memoria|remove da memoria)\b\s+(?:que\s+)?(.+)",
                  low)
    if not m:
        return None
    termo = m.group(1).strip(" .!?")
    try:
        from tasks import learning
        palavras = [p for p in termo.split() if len(p) > 3]
        achados = [i for i in learning.listar_preferencias()
                   if any(p in _norm(str(i.get("titulo", "")) + " " +
                                        str(i.get("conteudo", "")))
                          for p in palavras)] if palavras else []
    except Exception:
        achados = []
    apagados = 0
    for item in achados or []:
        mid = item.get("id") if isinstance(item, dict) else None
        if mid is not None:
            try:
                learning.esquecer(mid)
                apagados += 1
            except Exception:
                pass
    if apagados:
        return {"apagados": apagados}, f"Esqueci {apagados} memória(s) sobre “{termo}”."
    return None, (f"Não encontrei memória guardada sobre “{termo}” para esquecer. "
                  "Veja em Configurações > Memória o que está guardado.")


_SITES = {
    "google": "https://www.google.com", "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com", "maps": "https://maps.google.com",
    "google maps": "https://maps.google.com", "github": "https://github.com",
    "whatsapp": "https://web.whatsapp.com",
    "instagram": "https://www.instagram.com",
}

def _open_url(url):
    import webbrowser
    return webbrowser.open_new_tab(url)

def _focus_chrome():
    try:
        from computer.windows import focus_window
        return focus_window("Chrome").get("status") == "ok"
    except Exception:
        return False

def _abrir_site(t, low):
    """Abre/foca site direto, em paralelo: nunca espera tarefa em curso
    nem o planner. Com Chrome já aberto, foca a janela e abre aba nova."""
    m = re.search(r"\b(?:abre|abrir|abra|foca|focar|mostra|mostrar|vai para|ir para|open)\b"
                  r"\s+(?:o\s+|a\s+|no\s+|na\s+)?(.+)", low)
    if not m:
        return None
    alvo = m.group(1).strip(" .!?")
    alvo = re.sub(r"\s+(no navegador|no chrome|por favor)$", "", alvo)
    url = _SITES.get(alvo)
    nome = alvo.title()
    if not url:
        dm = re.fullmatch(r"(?:https?://)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)(/\S*)?", alvo)
        if not dm:
            return None
        url = "https://" + dm.group(1) + (dm.group(2) or "")
        nome = dm.group(1)
    focou = _focus_chrome()
    try:
        abriu = _open_url(url)
    except Exception as exc:
        return None, f"Não consegui abrir {nome} ({type(exc).__name__})."
    if not abriu:
        return None, f"Não consegui abrir {nome}: nenhum navegador respondeu."
    return {"url": url, "focou_chrome": focou}, (
        f"{nome} aberto" + (" no Chrome que já estava aberto." if focou
                            else " no navegador."))

def handle_direct_prompt(texto):
    t = str(texto or "").strip()
    if not t:
        return None
    low = _norm(t)
    r = _abrir_site(t, low)
    if r:
        return r
    for fn in (_volume, _resumo):
        r = fn(low)
        if r:
            return r
    r = _timer(t, low)
    if r:
        return r
    r = _documento(t, low)
    if r:
        return r
    return _esquecer(t, low)
