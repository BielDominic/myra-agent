# -*- coding: utf-8 -*-
"""Documentos locais reais, gerados sem rede e só com a stdlib.

A Myra gera, dentro de ``<workspace>/documentos/`` (confinado):

- **apresentação** HTML: slides navegáveis (botões, setas do teclado,
  contador, barra de progresso), preto/branco, responsiva e com CSS de
  impressão que mostra todos os slides;
- **planilha** CSV (abre no Excel/LibreOffice) + HTML com a mesma tabela
  para preview na conversa;
- **documento** HTML e/ou Markdown a partir de título + seções.

Limite honesto: NÃO gera ``.pptx``/``.xlsx``/``.docx`` binários — os
requirements do projeto não trazem python-pptx/openpyxl e este módulo
não adiciona dependência. HTML/CSV/Markdown são formatos reais e
abrem em qualquer navegador/planilha/editor.

Segurança: todo o texto do usuário é escapado (``html.escape``), o HTML
gerado não referencia script/estilo/fonte externos (CSP
``default-src 'none'``), células de CSV que começariam uma fórmula
(``= + - @``) são neutralizadas, os nomes são reduzidos a um slug sem
separadores de caminho, nada sai de ``<workspace>/documentos/`` (nem por
symlink), arquivo existente só é substituído com ``sobrescrever=True``
e mesmo assim apenas se tiver sido gerado pela Myra (marcador no
conteúdo) — arquivo alheio nunca é sobrescrito. Há limites de tamanho
para título, itens, linhas e bytes finais.

API para rotas/preview na conversa::

    from tasks import local_documents as docs
    r = docs.gerar_apresentacao(ws, "vendas", "Vendas 2026",
                                [{"titulo": "Resumo", "itens": ["..."]}])
    r = docs.gerar_planilha(ws, "estoque", "Estoque",
                            ["Produto", "Qtd"], [["Teclado", 3]])
    r = docs.gerar_documento(ws, "relatorio", "Relatório",
                             [{"titulo": "Intro", "paragrafos": ["..."]}])
    html = docs.preview_html(ws, r["preview_arquivo"])   # str ou None
    docs.listar_documentos(ws); docs.capacidades()

Cada geração devolve evidência: arquivos com caminho relativo, bytes e
SHA-256 do conteúdo gravado. Erros de validação levantam
``DocumentoErro`` (subclasse de ``ValueError``) com mensagem em pt-BR.
"""
from __future__ import annotations

import csv
import hashlib
import html
import io
import os
import re
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

SUBPASTA = "documentos"
MARCADOR = "myra-documento"
MAX_TITULO = 200
MAX_NOME = 80
MAX_TEXTO = 2_000          # por item/parágrafo/célula longa
MAX_CELULA = 1_000
MAX_SLIDES = 100
MAX_ITENS = 50             # itens por slide/seção
MAX_SECOES = 100
MAX_COLUNAS = 50
MAX_LINHAS = 5_000
MAX_BYTES = 2_000_000      # teto do arquivo final gerado/preview


class DocumentoErro(ValueError):
    """Pedido inválido ou recusado (validação, confinamento, colisão)."""


# ------------------------------------------------------------------ base
def _texto(valor, campo: str, limite: int = MAX_TEXTO,
           obrigatorio: bool = False, linha_unica: bool = False) -> str:
    if valor is None:
        valor = ""
    if not isinstance(valor, str):
        raise DocumentoErro(f"{campo} deve ser texto.")
    if "\x00" in valor:
        raise DocumentoErro(f"{campo} contém caractere inválido.")
    valor = valor.strip()
    if linha_unica:
        valor = re.sub(r"\s+", " ", valor)
    if obrigatorio and not valor:
        raise DocumentoErro(f"{campo} é obrigatório.")
    if len(valor) > limite:
        raise DocumentoErro(
            f"{campo} passa do limite de {limite} caracteres "
            f"({len(valor)} recebidos).")
    return valor


def _lista(valor, campo: str, limite: int) -> list:
    if valor is None:
        return []
    if not isinstance(valor, (list, tuple)):
        raise DocumentoErro(f"{campo} deve ser uma lista.")
    if len(valor) > limite:
        raise DocumentoErro(
            f"{campo} passa do limite de {limite} itens "
            f"({len(valor)} recebidos).")
    return list(valor)


def _slug(nome) -> str:
    """Nome de arquivo seguro: sem caminho, sem extensão, só [a-z0-9-]."""
    bruto = _texto(nome, "nome", MAX_NOME, obrigatorio=True)
    if "/" in bruto or "\\" in bruto or "\x00" in bruto:
        raise DocumentoErro("nome não pode conter caminho (/, \\).")
    sem_ext = re.sub(r"\.(html?|csv|md|markdown)$", "", bruto,
                     flags=re.IGNORECASE)
    ascii_ = unicodedata.normalize("NFKD", sem_ext)
    ascii_ = ascii_.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_).strip("-")[:MAX_NOME].strip("-")
    if not slug or slug in {".", ".."}:
        raise DocumentoErro(
            "nome inválido: use letras/números (ex.: 'relatorio-vendas').")
    return slug


def _pasta(workspace) -> Path:
    """<workspace>/documentos resolvido e confinado (symlink não escapa)."""
    if workspace is None or str(workspace).strip() == "":
        raise DocumentoErro("workspace é obrigatório.")
    raiz = Path(workspace).expanduser().resolve()
    pasta = raiz / SUBPASTA
    pasta.mkdir(parents=True, exist_ok=True)
    resolvida = pasta.resolve()
    if resolvida.parent != raiz:
        raise DocumentoErro(
            "pasta de documentos fora do workspace (symlink recusado).")
    return resolvida


def _destino(pasta: Path, nome_arquivo: str) -> Path:
    destino = pasta / nome_arquivo
    if destino.parent != pasta or destino.is_symlink():
        raise DocumentoErro(f"destino recusado: {nome_arquivo}")
    return destino


def _eh_da_myra(caminho: Path) -> bool:
    """True se o arquivo tem o marcador da Myra (HTML/MD) ou é o CSV de
    uma planilha cuja tabela HTML irmã tem o marcador."""
    try:
        if caminho.suffix.lower() == ".csv":
            irma = caminho.with_suffix(".html")
            return irma.is_file() and _eh_da_myra(irma)
        with caminho.open("rb") as fh:
            return MARCADOR.encode() in fh.read(4096)
    except OSError:
        return False


def _gravar(pasta: Path, nome_arquivo: str, conteudo: bytes,
            sobrescrever: bool) -> dict:
    if len(conteudo) > MAX_BYTES:
        raise DocumentoErro(
            f"documento gerado passa do limite de {MAX_BYTES} bytes "
            f"({len(conteudo)} bytes); reduza o conteúdo.")
    destino = _destino(pasta, nome_arquivo)
    if destino.exists():
        if not _eh_da_myra(destino):
            raise DocumentoErro(
                f"'{nome_arquivo}' já existe e não foi gerado pela Myra; "
                "não sobrescrevo arquivo alheio. Escolha outro nome.")
        if not sobrescrever:
            raise DocumentoErro(
                f"'{nome_arquivo}' já existe; passe sobrescrever=True "
                "para gerar de novo por cima.")
    fd, tmp = tempfile.mkstemp(dir=pasta, prefix=".myra-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(conteudo)
        os.replace(tmp, destino)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return {"nome": nome_arquivo,
            "caminho": f"{SUBPASTA}/{nome_arquivo}",
            "bytes": len(conteudo),
            "sha256": hashlib.sha256(conteudo).hexdigest()}


def _resultado(tipo: str, titulo: str, arquivos: list[dict],
               preview_arquivo: str | None) -> dict:
    return {
        "ok": True,
        "tipo": tipo,
        "titulo": titulo,
        "arquivos": arquivos,
        "preview_arquivo": preview_arquivo,
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


_CSS_BASE = """
:root{color-scheme:light dark}
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,-apple-system,'Segoe UI',sans-serif;
 background:#fff;color:#000;line-height:1.55}
@media(prefers-color-scheme:dark){body{background:#000;color:#fff}}
a{color:inherit}
@media print{body{background:#fff;color:#000}}
"""


def _pagina(tipo: str, titulo: str, corpo: str, css: str = "",
            script: str = "") -> bytes:
    doc = f"""<!DOCTYPE html>
<!-- {MARCADOR}:tipo={tipo} -->
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:">
<title>{html.escape(titulo)}</title>
<style>{_CSS_BASE}{css}</style>
</head>
<body>
{corpo}
{script}
</body>
</html>
"""
    return doc.encode("utf-8")


def _itens_html(itens: list[str]) -> str:
    if not itens:
        return ""
    lis = "".join(f"<li>{html.escape(i)}</li>" for i in itens)
    return f"<ul>{lis}</ul>"


def _normalizar_blocos(blocos, campo: str, limite: int) -> list[dict]:
    """Slides/seções: [{titulo, texto?, paragrafos?, itens?}] validados."""
    saida = []
    for i, bloco in enumerate(_lista(blocos, campo, limite), 1):
        if isinstance(bloco, str):
            bloco = {"titulo": bloco}
        if not isinstance(bloco, dict):
            raise DocumentoErro(f"{campo}[{i}] deve ser um objeto "
                                "{titulo, itens/paragrafos}.")
        titulo = _texto(bloco.get("titulo"), f"{campo}[{i}].titulo",
                        MAX_TITULO, obrigatorio=True,
                        linha_unica=True)
        paragrafos = [_texto(p, f"{campo}[{i}].paragrafos", MAX_TEXTO)
                      for p in _lista(bloco.get("paragrafos"),
                                      f"{campo}[{i}].paragrafos", MAX_ITENS)]
        texto = _texto(bloco.get("texto"), f"{campo}[{i}].texto", MAX_TEXTO)
        if texto:
            paragrafos.insert(0, texto)
        itens = [_texto(x, f"{campo}[{i}].itens", MAX_TEXTO)
                 for x in _lista(bloco.get("itens"),
                                 f"{campo}[{i}].itens", MAX_ITENS)]
        saida.append({"titulo": titulo,
                      "paragrafos": [p for p in paragrafos if p],
                      "itens": [x for x in itens if x]})
    if not saida:
        raise DocumentoErro(f"{campo}: informe ao menos um item.")
    return saida


# ---------------------------------------------------------- apresentação
_CSS_SLIDES = """
main{max-width:960px;margin:0 auto;padding:24px 20px 96px}
.slide{display:none;min-height:60vh;padding:32px 8px}
.slide.ativo{display:block}
.slide h1{font-size:clamp(28px,6vw,52px);line-height:1.1;margin:.2em 0}
.slide h2{font-size:clamp(24px,4.5vw,40px);line-height:1.15;margin:.2em 0 .5em}
.slide p,.slide li{font-size:clamp(16px,2.4vw,22px)}
.subtitulo{opacity:.75;font-size:clamp(16px,2.6vw,24px)}
nav.barra{position:fixed;left:0;right:0;bottom:0;display:flex;gap:12px;
 align-items:center;justify-content:center;padding:12px;
 background:inherit;border-top:1px solid currentColor}
nav.barra button{font:inherit;padding:8px 18px;border:1px solid currentColor;
 background:transparent;color:inherit;border-radius:999px;cursor:pointer}
nav.barra button:disabled{opacity:.35;cursor:default}
#progresso{position:fixed;top:0;left:0;height:4px;background:currentColor;
 width:0;transition:width .2s}
@media print{nav.barra,#progresso{display:none}
 .slide{display:block;min-height:auto;page-break-after:always}}
"""

_JS_SLIDES = """<script>
(function(){var s=document.querySelectorAll('.slide'),i=0;
var ant=document.getElementById('anterior'),pro=document.getElementById('proximo'),
cont=document.getElementById('contador'),bar=document.getElementById('progresso');
function mostrar(n){i=Math.max(0,Math.min(s.length-1,n));
s.forEach(function(el,j){el.classList.toggle('ativo',j===i)});
cont.textContent=(i+1)+' / '+s.length;
bar.style.width=((i+1)/s.length*100)+'%';
ant.disabled=i===0;pro.disabled=i===s.length-1;}
ant.addEventListener('click',function(){mostrar(i-1)});
pro.addEventListener('click',function(){mostrar(i+1)});
document.addEventListener('keydown',function(e){
if(e.key==='ArrowRight'||e.key===' '){mostrar(i+1)}
if(e.key==='ArrowLeft'){mostrar(i-1)}});
mostrar(0);})();
</script>"""


def gerar_apresentacao(workspace, nome, titulo, slides, *,
                       subtitulo=None, sobrescrever=False) -> dict:
    """Apresentação HTML navegável: capa (titulo/subtitulo) + slides.

    ``slides``: lista de ``{"titulo": str, "itens": [str], "texto": str}``
    (``texto``/``paragrafos`` opcionais). Devolve evidência com SHA-256.
    """
    titulo = _texto(titulo, "titulo", MAX_TITULO, obrigatorio=True,
                        linha_unica=True)
    subtitulo = _texto(subtitulo, "subtitulo", MAX_TITULO)
    blocos = _normalizar_blocos(slides, "slides", MAX_SLIDES)
    capa = (f'<section class="slide"><h1>{html.escape(titulo)}</h1>'
            + (f'<p class="subtitulo">{html.escape(subtitulo)}</p>'
               if subtitulo else "")
            + "</section>")
    secoes = [capa]
    for b in blocos:
        ps = "".join(f"<p>{html.escape(p)}</p>" for p in b["paragrafos"])
        secoes.append(f'<section class="slide"><h2>'
                      f'{html.escape(b["titulo"])}</h2>{ps}'
                      f'{_itens_html(b["itens"])}</section>')
    corpo = (f'<div id="progresso"></div><main>{"".join(secoes)}</main>'
             '<nav class="barra"><button id="anterior" type="button">'
             'Anterior</button><span id="contador"></span>'
             '<button id="proximo" type="button">Próximo</button></nav>')
    conteudo = _pagina("apresentacao", titulo, corpo, _CSS_SLIDES,
                       _JS_SLIDES)
    pasta = _pasta(workspace)
    arquivo = _gravar(pasta, f"{_slug(nome)}.html", conteudo, sobrescrever)
    r = _resultado("apresentacao", titulo, [arquivo], arquivo["nome"])
    r["slides"] = len(blocos) + 1
    return r


# -------------------------------------------------------------- planilha
def _celula(valor, onde: str):
    if valor is None or isinstance(valor, bool):
        return "" if valor is None else ("sim" if valor else "não")
    if isinstance(valor, (int, float)):
        return valor
    if isinstance(valor, str):
        return _texto(valor, onde, MAX_CELULA)
    raise DocumentoErro(f"{onde}: célula deve ser texto, número ou vazio.")


def _csv_seguro(valor) -> str:
    """Neutraliza injeção de fórmula (=,+,-,@,tab,CR) ao abrir no Excel."""
    if not isinstance(valor, str):
        return valor
    texto = valor
    if texto[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + texto
    return texto


_CSS_TABELA = """
main{max-width:1100px;margin:0 auto;padding:24px 16px 48px}
h1{font-size:clamp(22px,4vw,34px)}
.rolagem{overflow-x:auto}
table{border-collapse:collapse;width:100%}
caption{text-align:left;opacity:.75;padding:8px 0}
th,td{border:1px solid currentColor;padding:8px 10px;text-align:left;
 vertical-align:top;overflow-wrap:anywhere}
th{background:#000;color:#fff}
@media(prefers-color-scheme:dark){th{background:#fff;color:#000}}
td.num{text-align:right;font-variant-numeric:tabular-nums}
@media print{th{background:#fff;color:#000}}
"""


def gerar_planilha(workspace, nome, titulo, colunas, linhas, *,
                   delimitador=";", sobrescrever=False) -> dict:
    """Planilha real: ``<nome>.csv`` (Excel/LibreOffice) + ``<nome>.html``
    com a mesma tabela para preview. Delimitador padrão ``;`` (Excel
    pt-BR); aceita ``,``. Não é ``.xlsx`` binário."""
    titulo = _texto(titulo, "titulo", MAX_TITULO, obrigatorio=True,
                        linha_unica=True)
    if delimitador not in (";", ","):
        raise DocumentoErro("delimitador deve ser ';' ou ','.")
    cols = [_texto(c, "colunas", MAX_TITULO, obrigatorio=True,
                        linha_unica=True)
            for c in _lista(colunas, "colunas", MAX_COLUNAS)]
    if not cols:
        raise DocumentoErro("colunas: informe ao menos uma coluna.")
    dados = []
    for i, linha in enumerate(_lista(linhas, "linhas", MAX_LINHAS), 1):
        if not isinstance(linha, (list, tuple)):
            raise DocumentoErro(f"linhas[{i}] deve ser uma lista.")
        if len(linha) != len(cols):
            raise DocumentoErro(
                f"linhas[{i}] tem {len(linha)} células; "
                f"esperado {len(cols)} (uma por coluna).")
        dados.append([_celula(v, f"linhas[{i}]") for v in linha])

    buf = io.StringIO(newline="")
    escritor = csv.writer(buf, delimiter=delimitador)
    escritor.writerow([_csv_seguro(c) for c in cols])
    for linha in dados:
        escritor.writerow([_csv_seguro(v) for v in linha])
    # BOM UTF-8: Excel reconhece acentos do pt-BR sem importar manualmente.
    csv_bytes = b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")

    ths = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    trs = []
    for linha in dados:
        tds = "".join(
            f'<td class="num">{html.escape(str(v))}</td>'
            if isinstance(v, (int, float)) and not isinstance(v, bool)
            else f"<td>{html.escape(str(v))}</td>" for v in linha)
        trs.append(f"<tr>{tds}</tr>")
    corpo = (f"<main><h1>{html.escape(titulo)}</h1>"
             f'<div class="rolagem"><table>'
             f"<caption>{len(dados)} linha(s) · {len(cols)} coluna(s)"
             f"</caption><thead><tr>{ths}</tr></thead>"
             f"<tbody>{''.join(trs)}</tbody></table></div></main>")
    html_bytes = _pagina("planilha", titulo, corpo, _CSS_TABELA)

    pasta = _pasta(workspace)
    slug = _slug(nome)
    # Valida os dois destinos antes de gravar qualquer um (sem meia-planilha).
    for nome_arq in (f"{slug}.csv", f"{slug}.html"):
        destino = _destino(pasta, nome_arq)
        if destino.exists() and not _eh_da_myra(destino):
            raise DocumentoErro(
                f"'{nome_arq}' já existe e não foi gerado pela Myra; "
                "não sobrescrevo arquivo alheio. Escolha outro nome.")
        if destino.exists() and not sobrescrever:
            raise DocumentoErro(
                f"'{nome_arq}' já existe; passe sobrescrever=True "
                "para gerar de novo por cima.")
    arquivos = [_gravar(pasta, f"{slug}.csv", csv_bytes, sobrescrever),
                _gravar(pasta, f"{slug}.html", html_bytes, sobrescrever)]
    r = _resultado("planilha", titulo, arquivos, f"{slug}.html")
    r.update({"colunas": len(cols), "linhas": len(dados),
              "delimitador": delimitador})
    return r


# ------------------------------------------------------------- documento
_CSS_DOC = """
main{max-width:820px;margin:0 auto;padding:24px 20px 64px}
h1{font-size:clamp(26px,5vw,42px);line-height:1.15}
h2{font-size:clamp(20px,3.5vw,28px);margin-top:1.6em}
nav.indice{border:1px solid currentColor;padding:12px 20px;margin:20px 0}
nav.indice ol{margin:8px 0;padding-left:22px}
@media print{nav.indice{display:none}}
"""


def gerar_documento(workspace, nome, titulo, secoes, *,
                    formato="ambos", sobrescrever=False) -> dict:
    """Documento a partir de título + seções ``{titulo, paragrafos, itens}``.

    ``formato``: ``"html"`` (preview na conversa, com índice), ``"md"``
    (Markdown) ou ``"ambos"`` (padrão). Não é ``.docx``/PDF binário.
    """
    titulo = _texto(titulo, "titulo", MAX_TITULO, obrigatorio=True,
                        linha_unica=True)
    if formato not in ("html", "md", "ambos"):
        raise DocumentoErro("formato deve ser 'html', 'md' ou 'ambos'.")
    blocos = _normalizar_blocos(secoes, "secoes", MAX_SECOES)
    pasta = _pasta(workspace)
    slug = _slug(nome)
    arquivos, preview = [], None

    if formato in ("html", "ambos"):
        indice = "".join(
            f'<li><a href="#secao-{i}">{html.escape(b["titulo"])}</a></li>'
            for i, b in enumerate(blocos, 1))
        partes = [f"<main><h1>{html.escape(titulo)}</h1>",
                  f'<nav class="indice"><strong>Índice</strong>'
                  f"<ol>{indice}</ol></nav>"]
        for i, b in enumerate(blocos, 1):
            ps = "".join(f"<p>{html.escape(p)}</p>" for p in b["paragrafos"])
            partes.append(f'<section id="secao-{i}"><h2>'
                          f'{html.escape(b["titulo"])}</h2>{ps}'
                          f'{_itens_html(b["itens"])}</section>')
        partes.append("</main>")
        conteudo = _pagina("documento", titulo, "".join(partes), _CSS_DOC)
        arquivos.append(_gravar(pasta, f"{slug}.html", conteudo,
                                sobrescrever))
        preview = f"{slug}.html"

    if formato in ("md", "ambos"):
        linhas = [f"<!-- {MARCADOR}:tipo=documento -->", "", f"# {titulo}"]
        for b in blocos:
            linhas += ["", f"## {b['titulo']}"]
            for p in b["paragrafos"]:
                linhas += ["", p]
            if b["itens"]:
                linhas += [""] + [f"- {item}" for item in b["itens"]]
        conteudo = ("\n".join(linhas) + "\n").encode("utf-8")
        arquivos.append(_gravar(pasta, f"{slug}.md", conteudo, sobrescrever))

    r = _resultado("documento", titulo, arquivos, preview)
    r.update({"secoes": len(blocos), "formato": formato})
    return r


# ------------------------------------------------------- preview/listagem
def preview_html(workspace, nome_arquivo) -> str | None:
    """HTML de um documento gerado pela Myra, para iframe na conversa.

    Só serve ``.html`` dentro de ``<workspace>/documentos/`` com o
    marcador da Myra e dentro do limite de tamanho; qualquer outro
    pedido (caminho, arquivo alheio, inexistente) devolve ``None``.
    O HTML já nasce escapado e sem referências externas.
    """
    if not isinstance(nome_arquivo, str):
        return None
    nome = nome_arquivo.strip()
    if (not nome or "/" in nome or "\\" in nome
            or not nome.lower().endswith(".html")):
        return None
    try:
        pasta = _pasta(workspace)
    except DocumentoErro:
        return None
    caminho = pasta / nome
    if caminho.is_symlink() or not caminho.is_file():
        return None
    if caminho.stat().st_size > MAX_BYTES or not _eh_da_myra(caminho):
        return None
    try:
        return caminho.read_text(encoding="utf-8")
    except OSError:
        return None


def listar_documentos(workspace) -> list[dict]:
    """Documentos gerados pela Myra no workspace (nome, tipo, bytes,
    SHA-256), mais recentes primeiro. Arquivos alheios são ignorados."""
    pasta = _pasta(workspace)
    itens = []
    for caminho in pasta.iterdir():
        if (caminho.is_symlink() or not caminho.is_file()
                or caminho.suffix.lower() not in (".html", ".csv", ".md")
                or not _eh_da_myra(caminho)):
            continue
        dados = caminho.read_bytes()
        tipo = "planilha" if caminho.suffix.lower() == ".csv" else None
        m = re.search(rb"myra-documento:tipo=([a-z]+)", dados[:4096])
        if m:
            tipo = m.group(1).decode("ascii", "ignore")
        itens.append({
            "nome": caminho.name,
            "caminho": f"{SUBPASTA}/{caminho.name}",
            "tipo": tipo,
            "bytes": len(dados),
            "sha256": hashlib.sha256(dados).hexdigest(),
            "modificado_em": datetime.fromtimestamp(
                caminho.stat().st_mtime, timezone.utc
            ).isoformat(timespec="seconds"),
            "_mtime": caminho.stat().st_mtime,
        })
    itens.sort(key=lambda d: d["_mtime"], reverse=True)
    for item in itens:
        del item["_mtime"]
    return itens


def capacidades() -> dict:
    """O que este gerador faz — e o que não faz — para rotas/UI."""
    return {
        "local": True,
        "rede": False,
        "dependencias": "somente stdlib do Python",
        "pasta": SUBPASTA,
        "formatos": {
            "apresentacao": "HTML navegável (slides, teclado, impressão)",
            "planilha": "CSV + HTML (tabela para preview)",
            "documento": "HTML com índice e/ou Markdown",
        },
        "nao_gera": [".pptx", ".xlsx", ".docx", "PDF binário"],
        "limites": {
            "titulo_caracteres": MAX_TITULO,
            "slides": MAX_SLIDES,
            "secoes": MAX_SECOES,
            "colunas": MAX_COLUNAS,
            "linhas": MAX_LINHAS,
            "bytes_por_arquivo": MAX_BYTES,
        },
    }
