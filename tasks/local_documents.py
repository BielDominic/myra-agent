# -*- coding: utf-8 -*-
"""Documentos locais reais, gerados sem rede e só com a stdlib.

A Myra gera, dentro de ``<workspace>/documentos/`` (confinado):

- **apresentação** HTML: slides navegáveis (botões, setas do teclado,
  contador, barra de progresso), preto/branco, responsiva e com CSS de
  impressão que mostra todos os slides;
- **planilha** CSV (abre no Excel/LibreOffice) + HTML com a mesma tabela
  para preview na conversa;
- **documento** HTML e/ou Markdown a partir de título + seções;
- **binários Office reais** ``.pptx``/``.xlsx``/``.docx`` (OOXML =
  ZIP+XML montado só com a stdlib, sem python-pptx/openpyxl/python-docx
  e sem dependência nova), sempre acompanhados do preview HTML acima
  (a planilha também mantém o CSV; o documento, também o Markdown);
- **PDF binário real** ``.pdf`` (A4 paginado, fontes Type1 Helvetica/
  Helvetica-Bold em WinAnsi, xref próprio, só stdlib), com o mesmo
  preview HTML + Markdown do documento.

Slides/seções aceitam ainda ``tabela`` (``{"colunas", "linhas"}``) e
``imagem`` (``{"arquivo": caminho relativo confinado ao workspace,
"legenda"?}``, PNG/JPEG validados por assinatura e dimensões).
Tabela/imagem são renderizadas no preview HTML (imagem como data
URI), no Markdown (tabela Markdown; imagem como referência relativa
ao workspace — o arquivo não é copiado), no ``.docx`` (``w:tbl`` +
DrawingML) e no PDF (tabela com grade; JPEG embutido via DCTDecode;
PNG RGB/RGBA/cinza de 8 bits sem entrelaçamento decodificado com
zlib, alfa composto sobre branco). O ``.pptx`` ainda não suporta
tabela/imagem e recusa explicitamente em vez de ignorar em silêncio.

Limites honestos dos binários: preto/branco — sem gráficos, notas do
orador, animações, fórmulas (célula de texto nunca vira fórmula),
datas/moeda formatadas nem macros. No PDF, PNG em paleta, de 16 bits
ou entrelaçado e JPEG de 4 componentes/12 bits são recusados com
erro claro, e caracteres fora do WinAnsi (emoji, CJK) viram ``?``
(após tentar transliteração ASCII).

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
    # Binários (+ preview HTML; mesmos argumentos das funções acima):
    r = docs.gerar_apresentacao_pptx(ws, "vendas", "Vendas 2026", slides)
    r = docs.gerar_planilha_xlsx(ws, "estoque", "Estoque", colunas, linhas)
    r = docs.gerar_documento_docx(ws, "relatorio", "Relatório", secoes)
    r = docs.gerar_documento_pdf(ws, "relatorio", "Relatório", secoes)
    html = docs.preview_html(ws, r["preview_arquivo"])   # str ou None
    docs.listar_documentos(ws); docs.capacidades()

Cada geração devolve evidência: arquivos com caminho relativo, bytes e
SHA-256 do conteúdo gravado. Erros de validação levantam
``DocumentoErro`` (subclasse de ``ValueError``) com mensagem em pt-BR.
"""
from __future__ import annotations

import base64
import binascii
import csv
import hashlib
import html
import io
import math
import os
import re
import struct
import tempfile
import unicodedata
import zipfile
import zlib
from xml.sax.saxutils import escape as _escape_xml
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
MAX_TABELA_COLUNAS = 20    # tabela dentro de slide/seção
MAX_TABELA_LINHAS = 200    # por tabela
MAX_TABELA_LINHAS_TOTAL = 1_000
MAX_IMAGEM_BYTES = 1_200_000        # por imagem (PNG/JPEG)
MAX_IMAGENS_BYTES_TOTAL = 1_200_000  # soma das imagens do documento
MAX_IMAGEM_DIMENSAO = 10_000        # largura/altura em pixels
MAX_IMAGEM_PIXELS = 16_000_000
MAX_BYTES = 2_000_000      # teto do arquivo final gerado/preview
EXTENSOES_BINARIAS = (".pptx", ".xlsx", ".docx", ".pdf")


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
    sem_ext = re.sub(r"\.(html?|csv|md|markdown|pptx|xlsx|docx|pdf)$", "",
                     bruto, flags=re.IGNORECASE)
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


def _tipo_marcador_binario(caminho: Path) -> str | None:
    """Tipo gravado no marcador do binário, ou None.

    OOXML: marcador em ``docProps/core.xml`` (lê só essa parte do ZIP,
    com teto de tamanho). PDF: marcador nas Keywords do dicionário
    Info, logo no início do arquivo (lê só os primeiros 64 KiB e
    exige a assinatura ``%PDF-``). Arquivo alheio, corrompido ou com
    parte gigante simplesmente não tem marcador.
    """
    if caminho.suffix.lower() == ".pdf":
        try:
            with caminho.open("rb") as fh:
                dados = fh.read(65_536)
        except OSError:
            return None
        if not dados.startswith(b"%PDF-"):
            return None
        m = re.search(rb"myra-documento:tipo=([a-z]+)", dados)
        return m.group(1).decode("ascii", "ignore") if m else None
    try:
        with zipfile.ZipFile(caminho) as zf:
            info = zf.getinfo("docProps/core.xml")
            if info.file_size > 65_536:
                return None
            dados = zf.read(info)
    except (OSError, RuntimeError, KeyError, zipfile.BadZipFile):
        return None
    m = re.search(rb"myra-documento:tipo=([a-z]+)", dados)
    return m.group(1).decode("ascii", "ignore") if m else None


def _eh_da_myra(caminho: Path) -> bool:
    """True se o arquivo tem o marcador da Myra (HTML/MD,
    ``docProps/core.xml`` nos binários OOXML, Keywords do Info no
    PDF) ou é o CSV de uma planilha cuja tabela HTML irmã tem o
    marcador."""
    try:
        sufixo = caminho.suffix.lower()
        if sufixo == ".csv":
            irma = caminho.with_suffix(".html")
            return irma.is_file() and _eh_da_myra(irma)
        if sufixo in EXTENSOES_BINARIAS:
            return _tipo_marcador_binario(caminho) is not None
        with caminho.open("rb") as fh:
            return MARCADOR.encode() in fh.read(4096)
    except OSError:
        return False


def _validar_destino(pasta: Path, nome_arquivo: str,
                     sobrescrever: bool) -> Path:
    """Destino livre ou substituível; levanta DocumentoErro se não."""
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
    return destino


def _gravar(pasta: Path, nome_arquivo: str, conteudo: bytes,
            sobrescrever: bool) -> dict:
    if len(conteudo) > MAX_BYTES:
        raise DocumentoErro(
            f"documento gerado passa do limite de {MAX_BYTES} bytes "
            f"({len(conteudo)} bytes); reduza o conteúdo.")
    destino = _validar_destino(pasta, nome_arquivo, sobrescrever)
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


# ------------------------------------------- tabela/imagem nos blocos
def _dimensoes_imagem(largura: int, altura: int, campo: str) -> None:
    if (largura <= 0 or altura <= 0
            or largura > MAX_IMAGEM_DIMENSAO
            or altura > MAX_IMAGEM_DIMENSAO
            or largura * altura > MAX_IMAGEM_PIXELS):
        raise DocumentoErro(
            f"{campo}: dimensões de imagem recusadas "
            f"({largura}x{altura}); limite de "
            f"{MAX_IMAGEM_DIMENSAO}px por lado e "
            f"{MAX_IMAGEM_PIXELS} pixels no total.")


_PNG_ASSINATURA = b"\x89PNG\r\n\x1a\n"
_PNG_PROFUNDIDADES = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8),
                      4: (8, 16), 6: (8, 16)}


def _info_png(dados: bytes, campo: str) -> dict:
    """Valida a estrutura PNG (chunks + CRC) e devolve o IHDR."""
    pos, ihdr, tem_idat, tem_iend, tem_plte, primeiro = \
        8, None, False, False, False, True
    while pos < len(dados):
        if pos + 8 > len(dados):
            raise DocumentoErro(f"{campo}: PNG truncado.")
        tamanho = struct.unpack(">I", dados[pos:pos + 4])[0]
        tipo = dados[pos + 4:pos + 8]
        fim = pos + 8 + tamanho
        if not tipo.isalpha() or fim + 4 > len(dados):
            raise DocumentoErro(f"{campo}: PNG com chunk inválido.")
        trecho = dados[pos + 8:fim]
        crc = struct.unpack(">I", dados[fim:fim + 4])[0]
        if binascii.crc32(tipo + trecho) & 0xFFFFFFFF != crc:
            raise DocumentoErro(f"{campo}: PNG com CRC inválido "
                                "(arquivo corrompido).")
        if primeiro and tipo != b"IHDR":
            raise DocumentoErro(f"{campo}: PNG sem IHDR inicial.")
        if tipo == b"IHDR":
            if ihdr is not None or tamanho != 13:
                raise DocumentoErro(f"{campo}: PNG com IHDR inválido.")
            largura, altura, profundidade, cor, comp, filtro, \
                entrelace = struct.unpack(">IIBBBBB", trecho)
            if (cor not in _PNG_PROFUNDIDADES
                    or profundidade not in _PNG_PROFUNDIDADES[cor]
                    or comp != 0 or filtro != 0
                    or entrelace not in (0, 1)):
                raise DocumentoErro(
                    f"{campo}: PNG com formato inválido "
                    f"(cor={cor}, profundidade={profundidade}).")
            _dimensoes_imagem(largura, altura, campo)
            ihdr = {"largura": largura, "altura": altura,
                    "profundidade": profundidade, "cor": cor,
                    "entrelace": entrelace}
        elif tipo == b"PLTE":
            tem_plte = True
        elif tipo == b"IDAT":
            tem_idat = True
        elif tipo == b"IEND":
            tem_iend = True
            pos = fim + 4
            break
        primeiro = False
        pos = fim + 4
    if ihdr is None or not tem_idat or not tem_iend:
        raise DocumentoErro(f"{campo}: PNG incompleto "
                            "(falta IHDR, IDAT ou IEND).")
    if ihdr["cor"] == 3 and not tem_plte:
        raise DocumentoErro(f"{campo}: PNG em paleta sem PLTE.")
    if dados[pos:].strip(b"\x00"):
        raise DocumentoErro(f"{campo}: PNG com dados após o IEND.")
    return ihdr


_JPEG_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
             0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def _info_jpeg(dados: bytes, campo: str) -> dict:
    """Valida marcadores JPEG até o SOS e devolve o quadro (SOF)."""
    pos, sof, tem_sos = 2, None, False
    while pos < len(dados):
        if dados[pos] != 0xFF:
            raise DocumentoErro(f"{campo}: JPEG com estrutura inválida.")
        while pos < len(dados) and dados[pos] == 0xFF:
            pos += 1
        if pos >= len(dados):
            break
        marcador = dados[pos]
        pos += 1
        if marcador == 0xD9:            # EOI antes do SOS: sem imagem
            break
        if marcador == 0x01 or 0xD0 <= marcador <= 0xD7:
            continue                    # marcadores sem segmento
        if pos + 2 > len(dados):
            raise DocumentoErro(f"{campo}: JPEG truncado.")
        tamanho = struct.unpack(">H", dados[pos:pos + 2])[0]
        if tamanho < 2 or pos + tamanho > len(dados):
            raise DocumentoErro(f"{campo}: JPEG com segmento inválido.")
        trecho = dados[pos + 2:pos + tamanho]
        if marcador in _JPEG_SOF:
            if sof is not None or len(trecho) < 6:
                raise DocumentoErro(f"{campo}: JPEG com quadro inválido.")
            precisao = trecho[0]
            altura, largura = struct.unpack(">HH", trecho[1:5])
            componentes = trecho[5]
            if (componentes not in (1, 3, 4)
                    or len(trecho) != 6 + 3 * componentes):
                raise DocumentoErro(
                    f"{campo}: JPEG com {componentes} componentes "
                    "inválido.")
            _dimensoes_imagem(largura, altura, campo)
            sof = {"largura": largura, "altura": altura,
                   "precisao": precisao, "componentes": componentes,
                   "quadro": marcador}
        elif marcador == 0xDA:          # SOS: dados de varredura a seguir
            tem_sos = True
            pos += tamanho
            break
        pos += tamanho
    if sof is None or not tem_sos:
        raise DocumentoErro(f"{campo}: JPEG incompleto "
                            "(falta quadro ou varredura).")
    if not dados.rstrip().endswith(b"\xff\xd9"):
        raise DocumentoErro(f"{campo}: JPEG sem marcador de fim (EOI).")
    return sof


def _carregar_imagem(workspace, valor, campo: str) -> dict:
    """Imagem {arquivo, legenda?} lida do workspace, confinada.

    ``arquivo`` é caminho relativo à raiz do workspace: absoluto,
    ``..``, componente vazio e symlink em qualquer trecho são
    recusados. O formato é o da assinatura (PNG/JPEG), não o da
    extensão; dimensões e tamanho têm teto.
    """
    if not isinstance(valor, dict):
        raise DocumentoErro(f"{campo} deve ser um objeto "
                            "{arquivo, legenda?}.")
    arquivo = _texto(valor.get("arquivo"), f"{campo}.arquivo", 500,
                     obrigatorio=True)
    if any(ord(c) < 0x20 for c in arquivo):
        raise DocumentoErro(f"{campo}.arquivo contém caractere inválido.")
    legenda = _texto(valor.get("legenda"), f"{campo}.legenda",
                     MAX_TITULO, linha_unica=True)
    rel = arquivo.replace("\\", "/")
    if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        raise DocumentoErro(
            f"{campo}.arquivo deve ser caminho relativo ao workspace "
            f"(recebido: {arquivo!r}).")
    partes = rel.split("/")
    if any(p in ("", ".", "..") for p in partes):
        raise DocumentoErro(
            f"{campo}.arquivo recusado: sem '..', '.' ou trecho "
            f"vazio (recebido: {arquivo!r}).")
    if workspace is None or str(workspace).strip() == "":
        raise DocumentoErro("workspace é obrigatório para usar imagem.")
    raiz = Path(workspace).expanduser().resolve()
    atual = raiz
    for parte in partes:
        atual = atual / parte
        if atual.is_symlink():
            raise DocumentoErro(
                f"{campo}.arquivo recusado: symlink no caminho "
                f"({arquivo!r}).")
    resolvido = atual.resolve()
    if not resolvido.is_relative_to(raiz):
        raise DocumentoErro(
            f"{campo}.arquivo fora do workspace: {arquivo!r}.")
    if not resolvido.is_file():
        raise DocumentoErro(
            f"{campo}.arquivo não encontrado no workspace: "
            f"{arquivo!r}.")
    if resolvido.stat().st_size > MAX_IMAGEM_BYTES:
        raise DocumentoErro(
            f"{campo}: imagem passa do limite de {MAX_IMAGEM_BYTES} "
            f"bytes ({resolvido.stat().st_size} bytes).")
    dados = resolvido.read_bytes()
    if len(dados) > MAX_IMAGEM_BYTES:
        raise DocumentoErro(f"{campo}: imagem passa do limite de "
                            f"{MAX_IMAGEM_BYTES} bytes.")
    if dados.startswith(_PNG_ASSINATURA):
        formato, mime = "png", "image/png"
        info = _info_png(dados, campo)
    elif dados.startswith(b"\xff\xd8"):
        formato, mime = "jpeg", "image/jpeg"
        info = _info_jpeg(dados, campo)
    else:
        raise DocumentoErro(
            f"{campo}: imagem deve ser PNG ou JPEG "
            "(assinatura não reconhecida).")
    return {"arquivo": "/".join(partes), "legenda": legenda,
            "formato": formato, "mime": mime,
            "largura": info["largura"], "altura": info["altura"],
            "dados": dados, "info": info}


def _normalizar_tabela(valor, campo: str) -> dict:
    """Tabela {colunas, linhas} validada; células viram texto."""
    if not isinstance(valor, dict):
        raise DocumentoErro(f"{campo} deve ser um objeto "
                            "{colunas, linhas}.")
    # Cabeçalho curto: em tabela larga ele precisa caber na página
    # do PDF (repetido a cada quebra) sem estourar a altura útil.
    colunas = [_texto(c, f"{campo}.colunas", 80,
                      obrigatorio=True, linha_unica=True)
               for c in _lista(valor.get("colunas"), f"{campo}.colunas",
                               MAX_TABELA_COLUNAS)]
    if not colunas:
        raise DocumentoErro(f"{campo}.colunas: informe ao menos "
                            "uma coluna.")
    linhas = []
    for i, linha in enumerate(
            _lista(valor.get("linhas"), f"{campo}.linhas",
                   MAX_TABELA_LINHAS), 1):
        if not isinstance(linha, (list, tuple)):
            raise DocumentoErro(f"{campo}.linhas[{i}] deve ser uma lista.")
        if len(linha) != len(colunas):
            raise DocumentoErro(
                f"{campo}.linhas[{i}] tem {len(linha)} células; "
                f"esperado {len(colunas)} (uma por coluna).")
        celulas = []
        for v in linha:
            celula = _celula(v, f"{campo}.linhas[{i}]")
            if isinstance(celula, float) and not math.isfinite(celula):
                raise DocumentoErro(
                    f"{campo}.linhas[{i}]: número não finito "
                    "não entra na tabela.")
            texto = str(celula)
            if len(texto) > MAX_CELULA:
                raise DocumentoErro(
                    f"{campo}.linhas[{i}]: célula passa do limite de "
                    f"{MAX_CELULA} caracteres.")
            celulas.append(texto)
        linhas.append(celulas)
    return {"colunas": colunas, "linhas": linhas}


def _normalizar_blocos(blocos, campo: str, limite: int,
                       workspace=None) -> list[dict]:
    """Slides/seções validados: [{titulo, texto?, paragrafos?, itens?,
    tabela?, imagem?}]. Sem tabela/imagem, o bloco normalizado é
    exatamente o de antes (chaves novas só aparecem quando pedidas).
    Imagem exige ``workspace`` (caminho relativo confinado)."""
    saida = []
    total_imagens = 0
    total_linhas_tabela = 0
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
        normalizado = {"titulo": titulo,
                       "paragrafos": [p for p in paragrafos if p],
                       "itens": [x for x in itens if x]}
        if bloco.get("tabela") is not None:
            tabela = _normalizar_tabela(bloco["tabela"],
                                        f"{campo}[{i}].tabela")
            total_linhas_tabela += len(tabela["linhas"])
            if total_linhas_tabela > MAX_TABELA_LINHAS_TOTAL:
                raise DocumentoErro(
                    f"{campo}: tabelas passam do limite total de "
                    f"{MAX_TABELA_LINHAS_TOTAL} linhas.")
            normalizado["tabela"] = tabela
        if bloco.get("imagem") is not None:
            imagem = _carregar_imagem(workspace, bloco["imagem"],
                                      f"{campo}[{i}].imagem")
            total_imagens += len(imagem["dados"])
            if total_imagens > MAX_IMAGENS_BYTES_TOTAL:
                raise DocumentoErro(
                    f"{campo}: imagens passam do limite total de "
                    f"{MAX_IMAGENS_BYTES_TOTAL} bytes.")
            normalizado["imagem"] = imagem
        saida.append(normalizado)
    if not saida:
        raise DocumentoErro(f"{campo}: informe ao menos um item.")
    return saida


def _tem_rico(blocos: list[dict]) -> bool:
    return any("tabela" in b or "imagem" in b for b in blocos)


_CSS_RICO = """
.rolagem-tabela{overflow-x:auto;margin:16px 0}
table.tabela-documento{border-collapse:collapse;width:100%}
table.tabela-documento th,table.tabela-documento td{
 border:1px solid currentColor;padding:8px 10px;text-align:left;
 vertical-align:top;overflow-wrap:anywhere}
table.tabela-documento th{background:#000;color:#fff}
@media(prefers-color-scheme:dark){
 table.tabela-documento th{background:#fff;color:#000}}
@media print{table.tabela-documento th{background:#fff;color:#000}}
figure.imagem-documento{margin:16px 0}
figure.imagem-documento img{max-width:100%;height:auto;display:block}
figure.imagem-documento figcaption{opacity:.75;font-size:.9em;
 padding-top:6px}
"""


def _rico_html(bloco: dict) -> str:
    """Tabela + imagem do bloco em HTML escapado (imagem: data URI,
    sem referência externa — o CSP do preview já permite ``data:``)."""
    partes = []
    tabela = bloco.get("tabela")
    if tabela:
        ths = "".join(f"<th>{html.escape(c)}</th>"
                      for c in tabela["colunas"])
        trs = "".join(
            "<tr>" + "".join(f"<td>{html.escape(c)}</td>"
                             for c in linha) + "</tr>"
            for linha in tabela["linhas"])
        partes.append(
            '<div class="rolagem-tabela">'
            '<table class="tabela-documento">'
            f"<thead><tr>{ths}</tr></thead>"
            f"<tbody>{trs}</tbody></table></div>")
    imagem = bloco.get("imagem")
    if imagem:
        alt = imagem["legenda"] or Path(imagem["arquivo"]).name
        uri = (f"data:{imagem['mime']};base64,"
               + base64.b64encode(imagem["dados"]).decode("ascii"))
        legenda = (f"<figcaption>{html.escape(imagem['legenda'])}"
                   "</figcaption>" if imagem["legenda"] else "")
        partes.append(
            '<figure class="imagem-documento">'
            f'<img src="{uri}" alt="{html.escape(alt, quote=True)}" '
            f'width="{imagem["largura"]}" height="{imagem["altura"]}">'
            f"{legenda}</figure>")
    return "".join(partes)


def _rico_md(bloco: dict) -> list[str]:
    """Tabela Markdown + imagem como referência relativa segura.

    O ``.md`` mora em ``documentos/``; a referência é calculada a
    partir daí (``../imagens/foto.png`` ou ``foto.png`` se a imagem
    já estiver em ``documentos/``), sempre dentro do workspace. A
    imagem não é copiada — mover só o ``.md`` quebra a referência.
    """
    linhas = []
    tabela = bloco.get("tabela")
    if tabela:
        def celula(texto: str) -> str:
            return (texto.replace("\\", "\\\\").replace("|", "\\|")
                    .replace("\r\n", "<br>").replace("\n", "<br>"))
        linhas += ["",
                   "| " + " | ".join(celula(c)
                                      for c in tabela["colunas"]) + " |",
                   "| " + " | ".join("---" for _ in tabela["colunas"])
                   + " |"]
        linhas += ["| " + " | ".join(celula(c) for c in linha) + " |"
                   for linha in tabela["linhas"]]
    imagem = bloco.get("imagem")
    if imagem:
        arquivo = imagem["arquivo"]
        prefixo = f"{SUBPASTA}/"
        rel = (arquivo[len(prefixo):] if arquivo.startswith(prefixo)
               else f"../{arquivo}")
        destino = rel.replace("<", "%3C").replace(">", "%3E")
        alt = (imagem["legenda"] or Path(arquivo).name) \
            .replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
        linhas += ["", f"![{alt}](<{destino}>)"]
        if imagem["legenda"]:
            linhas += ["", f"*{imagem['legenda']}*"]
    return linhas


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
    (``texto``/``paragrafos``/``tabela``/``imagem`` opcionais).
    Devolve evidência com SHA-256.
    """
    titulo = _texto(titulo, "titulo", MAX_TITULO, obrigatorio=True,
                        linha_unica=True)
    subtitulo = _texto(subtitulo, "subtitulo", MAX_TITULO)
    blocos = _normalizar_blocos(slides, "slides", MAX_SLIDES, workspace)
    capa = (f'<section class="slide"><h1>{html.escape(titulo)}</h1>'
            + (f'<p class="subtitulo">{html.escape(subtitulo)}</p>'
               if subtitulo else "")
            + "</section>")
    secoes = [capa]
    for b in blocos:
        ps = "".join(f"<p>{html.escape(p)}</p>" for p in b["paragrafos"])
        secoes.append(f'<section class="slide"><h2>'
                      f'{html.escape(b["titulo"])}</h2>{ps}'
                      f'{_itens_html(b["itens"])}{_rico_html(b)}</section>')
    corpo = (f'<div id="progresso"></div><main>{"".join(secoes)}</main>'
             '<nav class="barra"><button id="anterior" type="button">'
             'Anterior</button><span id="contador"></span>'
             '<button id="proximo" type="button">Próximo</button></nav>')
    # CSS extra só quando há tabela/imagem: sem rico, HTML idêntico.
    css = _CSS_SLIDES + (_CSS_RICO if _tem_rico(blocos) else "")
    conteudo = _pagina("apresentacao", titulo, corpo, css, _JS_SLIDES)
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


def _normalizar_planilha(titulo, colunas, linhas):
    """(titulo, colunas, dados) validados — mesma regra p/ CSV e XLSX."""
    titulo = _texto(titulo, "titulo", MAX_TITULO, obrigatorio=True,
                        linha_unica=True)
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
    return titulo, cols, dados


def gerar_planilha(workspace, nome, titulo, colunas, linhas, *,
                   delimitador=";", sobrescrever=False) -> dict:
    """Planilha real: ``<nome>.csv`` (Excel/LibreOffice) + ``<nome>.html``
    com a mesma tabela para preview. Delimitador padrão ``;`` (Excel
    pt-BR); aceita ``,``. Para ``.xlsx`` binário, ver
    ``gerar_planilha_xlsx`` (mantém CSV + preview)."""
    if delimitador not in (";", ","):
        raise DocumentoErro("delimitador deve ser ';' ou ','.")
    titulo, cols, dados = _normalizar_planilha(titulo, colunas, linhas)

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
        _validar_destino(pasta, nome_arq, sobrescrever)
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
    """Documento a partir de título + seções ``{titulo, paragrafos,
    itens, tabela?, imagem?}``.

    ``formato``: ``"html"`` (preview na conversa, com índice), ``"md"``
    (Markdown) ou ``"ambos"`` (padrão). Para binário, ver
    ``gerar_documento_docx``/``gerar_documento_pdf`` (mantêm HTML +
    Markdown).
    """
    titulo = _texto(titulo, "titulo", MAX_TITULO, obrigatorio=True,
                        linha_unica=True)
    if formato not in ("html", "md", "ambos"):
        raise DocumentoErro("formato deve ser 'html', 'md' ou 'ambos'.")
    blocos = _normalizar_blocos(secoes, "secoes", MAX_SECOES, workspace)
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
                          f'{_itens_html(b["itens"])}{_rico_html(b)}'
                          "</section>")
        partes.append("</main>")
        css = _CSS_DOC + (_CSS_RICO if _tem_rico(blocos) else "")
        conteudo = _pagina("documento", titulo, "".join(partes), css)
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
            linhas += _rico_md(b)
        conteudo = ("\n".join(linhas) + "\n").encode("utf-8")
        arquivos.append(_gravar(pasta, f"{slug}.md", conteudo, sobrescrever))

    r = _resultado("documento", titulo, arquivos, preview)
    r.update({"secoes": len(blocos), "formato": formato})
    return r


# ------------------------------------------------- binários Office (OOXML)
# .pptx/.xlsx/.docx são ZIP+XML (OOXML). Montados só com zipfile + escape
# de XML da stdlib — nenhuma dependência nova, nenhuma rede. Cada binário
# sai junto do preview HTML já existente (e do CSV/Markdown), com o mesmo
# confinamento, marcador (em docProps/core.xml) e regra de sobrescrever.
_NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
_NS_R = ("http://schemas.openxmlformats.org/officeDocument/2006/"
         "relationships")
_TIPO_REL = _NS_R + "/"
_CT_CORE = ("application/vnd.openxmlformats-package.core-properties+xml")
_CT_APP = ("application/vnd.openxmlformats-officedocument.extended-"
           "properties+xml")


def _xml_limpo(texto: str) -> str:
    """Remove caracteres proibidos no XML 1.0 (controles, surrogates)."""
    return "".join(
        c for c in texto
        if c in "\t\n\r" or (ord(c) >= 0x20
                             and not 0xD800 <= ord(c) <= 0xDFFF
                             and ord(c) not in (0xFFFE, 0xFFFF)))


def _x(texto) -> str:
    """Texto escapado para conteúdo XML."""
    return _escape_xml(_xml_limpo(str(texto)))


def _xa(texto) -> str:
    """Texto escapado e entre aspas, para atributo XML."""
    return '"' + _escape_xml(_xml_limpo(str(texto)),
                              {'"': "&quot;"}) + '"'


def _xml_doc(corpo: str) -> bytes:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            + corpo).encode("utf-8")


def _rels_xml(relacoes) -> bytes:
    """``relacoes``: [(id, tipo_curto_ou_url, alvo)] de um .rels."""
    itens = "".join(
        f'<Relationship Id={_xa(rid)} '
        f'Type={_xa(tipo if "://" in tipo else _TIPO_REL + tipo)} '
        f'Target={_xa(alvo)}/>'
        for rid, tipo, alvo in relacoes)
    return _xml_doc(f'<Relationships xmlns="{_NS_REL}">{itens}'
                    "</Relationships>")


def _content_types_xml(overrides) -> bytes:
    """``overrides``: [(parte_sem_barra, content_type)]."""
    itens = "".join(
        f'<Override PartName={_xa("/" + parte)} '
        f'ContentType={_xa(tipo)}/>' for parte, tipo in overrides)
    return _xml_doc(
        f'<Types xmlns="{_NS_CT}">'
        '<Default Extension="rels" ContentType="application/vnd.'
        'openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f"{itens}</Types>")


def _core_props_xml(tipo: str, titulo: str) -> bytes:
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    marcador = f"{MARCADOR}:tipo={tipo}"
    return _xml_doc(
        '<cp:coreProperties '
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
        'metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{_x(titulo)}</dc:title>"
        "<dc:creator>Myra</dc:creator>"
        "<cp:lastModifiedBy>Myra</cp:lastModifiedBy>"
        f"<dc:description>{_x(marcador)}</dc:description>"
        f"<cp:keywords>{_x(marcador)}</cp:keywords>"
        "<dc:language>pt-BR</dc:language>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{agora}'
        "</dcterms:created>"
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{agora}'
        "</dcterms:modified></cp:coreProperties>")


def _app_props_xml() -> bytes:
    return _xml_doc(
        '<Properties xmlns="http://schemas.openxmlformats.org/'
        'officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/'
        '2006/docPropsVTypes"><Application>Myra</Application>'
        "</Properties>")


def _ooxml_zip(partes) -> bytes:
    """ZIP determinístico das partes [(nome, bytes)] do pacote OOXML."""
    nomes = [nome for nome, _ in partes]
    if len(set(nomes)) != len(nomes):
        raise DocumentoErro("pacote OOXML com parte duplicada (erro interno).")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for nome, dados in partes:
            info = zipfile.ZipInfo(nome, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            zf.writestr(info, dados)
    return buf.getvalue()


def _pacote_ooxml(tipo: str, titulo: str, parte_principal: str,
                  tipo_principal: str, overrides, relacoes_raiz,
                  partes) -> bytes:
    """Fecha o pacote: [Content_Types], _rels/.rels e docProps."""
    todas = [("[Content_Types].xml", _content_types_xml(
        [(parte_principal, tipo_principal),
         ("docProps/core.xml", _CT_CORE),
         ("docProps/app.xml", _CT_APP)] + list(overrides))),
        ("_rels/.rels", _rels_xml(
            [("rId1", "officeDocument", parte_principal),
             ("rId2", "http://schemas.openxmlformats.org/package/2006/"
              "relationships/metadata/core-properties",
              "docProps/core.xml"),
             ("rId3", "extended-properties", "docProps/app.xml")]
            + list(relacoes_raiz))),
        ("docProps/core.xml", _core_props_xml(tipo, titulo)),
        ("docProps/app.xml", _app_props_xml())]
    return _ooxml_zip(todas + list(partes))


def _gravar_binario_com_preview(workspace, nome, extensao, conteudo,
                                sobrescrever, gerar_preview) -> dict:
    """Valida o destino binário ANTES de gerar o preview: colisão em
    qualquer um dos arquivos não deixa geração pela metade."""
    if len(conteudo) > MAX_BYTES:
        raise DocumentoErro(
            f"documento gerado passa do limite de {MAX_BYTES} bytes "
            f"({len(conteudo)} bytes); reduza o conteúdo.")
    pasta = _pasta(workspace)
    nome_binario = f"{_slug(nome)}.{extensao}"
    _validar_destino(pasta, nome_binario, sobrescrever)
    resultado = gerar_preview()
    resultado["arquivos"].append(
        _gravar(pasta, nome_binario, conteudo, sobrescrever))
    resultado["formato"] = extensao + "+html"
    return resultado


# ------------------------------------------------------------------ DOCX
_NS_W = ("http://schemas.openxmlformats.org/wordprocessingml/2006/main")
_CT_DOCX = ("application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document.main+xml")
_CT_W = "application/vnd.openxmlformats-officedocument.wordprocessingml."


def _docx_paragrafo(texto: str, estilo: str | None = None, *,
                    negrito: bool = False, cor: str | None = None,
                    alinhamento: str | None = None) -> str:
    # Sem as opções novas, o XML é exatamente o de antes.
    ppr_partes = ""
    if estilo:
        ppr_partes += f'<w:pStyle w:val="{estilo}"/>'
    if alinhamento:
        ppr_partes += f'<w:jc w:val="{alinhamento}"/>'
    ppr = f"<w:pPr>{ppr_partes}</w:pPr>" if ppr_partes else ""
    rpr = ""
    if negrito or cor:
        rpr = ("<w:rPr>" + ("<w:b/>" if negrito else "")
               + (f'<w:color w:val="{cor}"/>' if cor else "")
               + "</w:rPr>")
    trechos = []
    for i, linha in enumerate(texto.split("\n")):
        if i:
            trechos.append("<w:br/>")
        if linha:
            trechos.append(
                f'<w:t xml:space="preserve">{_x(linha)}</w:t>')
    return f"<w:p>{ppr}<w:r>{rpr}{''.join(trechos)}</w:r></w:p>"


def _docx_tabela(tabela: dict) -> str:
    """``w:tbl`` com grade, cabeçalho preto/branco negrito repetido
    nas páginas seguintes e larguras iguais (área útil A4: 9638)."""
    colunas = tabela["colunas"]
    total = 9638
    largura = total // len(colunas)
    larguras = [largura] * len(colunas)
    larguras[-1] += total - largura * len(colunas)
    bordas = "".join(
        f'<w:{lado} w:val="single" w:sz="4" w:space="0" '
        'w:color="000000"/>'
        for lado in ("top", "left", "bottom", "right",
                     "insideH", "insideV"))
    grade = "".join(f'<w:gridCol w:w="{w}"/>' for w in larguras)

    def celula(texto: str, w: int, cabecalho: bool) -> str:
        sombra = ('<w:shd w:val="clear" w:color="auto" '
                  'w:fill="000000"/>' if cabecalho else "")
        paragrafo = _docx_paragrafo(
            texto, negrito=cabecalho,
            cor="FFFFFF" if cabecalho else None)
        return (f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>'
                f"{sombra}</w:tcPr>{paragrafo}</w:tc>")

    linhas = ['<w:tr><w:trPr><w:tblHeader w:val="true"/></w:trPr>'
              + "".join(celula(c, w, True)
                        for c, w in zip(colunas, larguras)) + "</w:tr>"]
    linhas += ["<w:tr>" + "".join(celula(c, w, False)
                                  for c, w in zip(linha, larguras))
               + "</w:tr>" for linha in tabela["linhas"]]
    return ('<w:tbl><w:tblPr>'
            f'<w:tblW w:w="{total}" w:type="dxa"/>'
            f"<w:tblBorders>{bordas}</w:tblBorders>"
            '<w:tblLayout w:type="fixed"/></w:tblPr>'
            f"<w:tblGrid>{grade}</w:tblGrid>{''.join(linhas)}</w:tbl>")


_NS_WP = ("http://schemas.openxmlformats.org/drawingml/2006/"
          "wordprocessingDrawing")
_NS_PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"


def _docx_imagem(imagem: dict, rid: str, doc_id: int) -> str:
    """Parágrafo com imagem inline DrawingML (``pic:pic``). Escala
    para caber na área útil (6,5 x 8,5 pol), sem ampliar."""
    emu_pol = 914_400
    cx = imagem["largura"] * 9525       # 96 dpi -> EMU
    cy = imagem["altura"] * 9525
    escala = min(1.0, int(6.5 * emu_pol) / cx, int(8.5 * emu_pol) / cy)
    cx, cy = max(1, int(cx * escala)), max(1, int(cy * escala))
    nome = Path(imagem["arquivo"]).name
    descr = imagem["legenda"] or nome
    return (
        '<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:drawing>'
        '<wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        '<wp:effectExtent l="0" t="0" r="0" b="0"/>'
        f'<wp:docPr id="{doc_id}" name={_xa(nome)} descr={_xa(descr)}/>'
        '<wp:cNvGraphicFramePr>'
        '<a:graphicFrameLocks noChangeAspect="1"/>'
        "</wp:cNvGraphicFramePr>"
        '<a:graphic><a:graphicData uri="http://schemas.'
        'openxmlformats.org/drawingml/2006/picture">'
        "<pic:pic><pic:nvPicPr>"
        f'<pic:cNvPr id="{doc_id}" name={_xa(nome)} descr={_xa(descr)}/>'
        '<pic:cNvPicPr><a:picLocks noChangeAspect="1" '
        'noChangeArrowheads="1"/></pic:cNvPicPr></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="{rid}"/>'
        "<a:stretch><a:fillRect/></a:stretch></pic:blipFill>"
        '<pic:spPr><a:xfrm><a:off x="0" y="0"/>'
        f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        "</pic:spPr></pic:pic></a:graphicData></a:graphic>"
        "</wp:inline></w:drawing></w:r></w:p>")


def _docx_bytes(titulo: str, blocos: list[dict]) -> bytes:
    corpo = [_docx_paragrafo(titulo, "Title")]
    midias = []      # [(parte, dados, rid, mime)] das imagens
    for bloco in blocos:
        corpo.append(_docx_paragrafo(bloco["titulo"], "Heading1"))
        # Linha nova vira parágrafo novo (o leitor da Myra e o Word
        # leem igual); em item de lista, mantém quebra dentro do item.
        for paragrafo in bloco["paragrafos"]:
            corpo += [_docx_paragrafo(linha)
                      for linha in paragrafo.split("\n")]
        corpo += [_docx_paragrafo(item, "ListBullet")
                  for item in bloco["itens"]]
        if bloco.get("tabela"):
            corpo.append(_docx_tabela(bloco["tabela"]))
            # Word exige parágrafo depois de tabela no fim do corpo.
            corpo.append(_docx_paragrafo(""))
        if bloco.get("imagem"):
            imagem = bloco["imagem"]
            indice = len(midias) + 1
            extensao = "png" if imagem["formato"] == "png" else "jpg"
            parte = f"word/media/image{indice}.{extensao}"
            rid = f"rId{2 + indice}"    # rId1/rId2: styles/numbering
            midias.append((parte, imagem["dados"], rid, imagem["mime"]))
            corpo.append(_docx_imagem(imagem, rid, indice))
            if imagem["legenda"]:
                corpo.append(_docx_paragrafo(imagem["legenda"],
                                             alinhamento="center"))
    # A4 (11906x16838 twips), margens de 2 cm (1134 twips).
    corpo.append(
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" '
        'w:left="1134" w:header="720" w:footer="720" w:gutter="0"/>'
        "</w:sectPr>")
    # Namespaces de desenho só com imagem: sem imagem, XML idêntico.
    ns_desenho = (f' xmlns:wp="{_NS_WP}" xmlns:a="{_NS_A}" '
                  f'xmlns:pic="{_NS_PIC}"' if midias else "")
    documento = _xml_doc(
        f'<w:document xmlns:w="{_NS_W}" xmlns:r="{_NS_R}"{ns_desenho}>'
        f"<w:body>{''.join(corpo)}</w:body></w:document>")
    estilos = _xml_doc(
        f'<w:styles xmlns:w="{_NS_W}">'
        "<w:docDefaults><w:rPrDefault><w:rPr>"
        '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/>'
        '<w:color w:val="000000"/><w:sz w:val="22"/>'
        '<w:lang w:val="pt-BR"/></w:rPr></w:rPrDefault>'
        "<w:pPrDefault><w:pPr><w:spacing w:after=\"160\" "
        'w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
        "</w:docDefaults>"
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
        '<w:name w:val="Normal"/><w:qFormat/></w:style>'
        '<w:style w:type="paragraph" w:styleId="Title">'
        '<w:name w:val="Title"/><w:basedOn w:val="Normal"/>'
        '<w:next w:val="Normal"/><w:qFormat/>'
        '<w:pPr><w:spacing w:after="300"/></w:pPr>'
        '<w:rPr><w:b/><w:sz w:val="56"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading1">'
        '<w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>'
        '<w:next w:val="Normal"/><w:qFormat/>'
        '<w:pPr><w:keepNext/><w:spacing w:before="360" w:after="120"/>'
        '<w:outlineLvl w:val="0"/></w:pPr>'
        '<w:rPr><w:b/><w:sz w:val="32"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="ListBullet">'
        '<w:name w:val="List Bullet"/><w:basedOn w:val="Normal"/>'
        '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/>'
        "</w:numPr><w:spacing w:after=\"60\"/></w:pPr></w:style>"
        "</w:styles>")
    numeracao = _xml_doc(
        f'<w:numbering xmlns:w="{_NS_W}">'
        '<w:abstractNum w:abstractNumId="0">'
        '<w:lvl w:ilvl="0"><w:start w:val="1"/>'
        '<w:numFmt w:val="bullet"/><w:lvlText w:val="•"/>'
        '<w:lvlJc w:val="left"/>'
        '<w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr>'
        '<w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/>'
        "</w:rPr></w:lvl></w:abstractNum>"
        '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
        "</w:numbering>")
    return _pacote_ooxml(
        "documento", titulo, "word/document.xml", _CT_DOCX,
        [("word/styles.xml", _CT_W + "styles+xml"),
         ("word/numbering.xml", _CT_W + "numbering+xml")]
        + [(parte, mime) for parte, _, _, mime in midias],
        [],
        [("word/document.xml", documento),
         ("word/_rels/document.xml.rels", _rels_xml(
             [("rId1", "styles", "styles.xml"),
              ("rId2", "numbering", "numbering.xml")]
             + [(rid, "image", parte[len("word/"):])
                for parte, _, rid, _ in midias])),
         ("word/styles.xml", estilos),
         ("word/numbering.xml", numeracao)]
        + [(parte, dados) for parte, dados, _, _ in midias])


def gerar_documento_docx(workspace, nome, titulo, secoes, *,
                         sobrescrever=False) -> dict:
    """Documento ``.docx`` real (Word/LibreOffice) + preview HTML +
    Markdown — mesmos argumentos de ``gerar_documento``.

    Título vira estilo Title, seções Heading 1, itens lista com
    marcadores, ``tabela`` vira ``w:tbl`` e ``imagem`` (PNG/JPEG do
    workspace) entra inline com legenda. Sem notas de rodapé.
    """
    titulo_norm = _texto(titulo, "titulo", MAX_TITULO, obrigatorio=True,
                         linha_unica=True)
    blocos = _normalizar_blocos(secoes, "secoes", MAX_SECOES, workspace)
    conteudo = _docx_bytes(titulo_norm, blocos)
    return _gravar_binario_com_preview(
        workspace, nome, "docx", conteudo, sobrescrever,
        lambda: gerar_documento(workspace, nome, titulo, secoes,
                                formato="ambos",
                                sobrescrever=sobrescrever))


# ------------------------------------------------------------------- PDF
# PDF 1.4 montado à mão, só stdlib: catálogo/páginas/fontes Type1
# (Helvetica/Helvetica-Bold, WinAnsi — acentos do pt-BR), streams de
# conteúdo sem compressão (texto extraível), imagens XObject (JPEG
# direto em DCTDecode; PNG 8 bits sem entrelaçamento decodificado
# com zlib e recomprimido em FlateDecode) e xref com offsets exatos.
# Marcador da Myra nas Keywords do dicionário Info (objeto inicial,
# para _tipo_marcador_binario achar nos primeiros 64 KiB).
_PDF_LARGURA = 595.28          # A4 em pontos
_PDF_ALTURA = 841.89
_PDF_MARGEM = 56.0
_PDF_LARGURA_UTIL = _PDF_LARGURA - 2 * _PDF_MARGEM
_PDF_TOPO = _PDF_ALTURA - _PDF_MARGEM
_PDF_FUNDO = _PDF_MARGEM


def _pdf_bytes_texto(texto: str) -> bytes:
    """Texto em WinAnsi (cp1252); fora dele, translitera ou vira '?'."""
    saida = bytearray()
    for c in texto:
        try:
            saida += c.encode("cp1252")
            continue
        except UnicodeEncodeError:
            pass
        ascii_ = unicodedata.normalize("NFKD", c) \
            .encode("ascii", "ignore").decode("ascii")
        saida += ascii_.encode("ascii") if ascii_ else b"?"
    return bytes(saida)


def _pdf_literal(texto: str) -> bytes:
    """String literal PDF escapada (bytes WinAnsi crus, legíveis)."""
    bruto = _pdf_bytes_texto(texto)
    escapado = bytearray()
    for b in bruto:
        if b in (0x5C, 0x28, 0x29):             # \ ( )
            escapado += b"\\" + bytes([b])
        elif b < 0x20 or b == 0x7F:
            escapado += f"\\{b:03o}".encode("ascii")
        else:
            escapado.append(b)
    return b"(" + bytes(escapado) + b")"


def _pdf_largura_texto(texto: str, tamanho: float,
                       negrito: bool = False) -> float:
    """Largura estimada Helvetica (fração de em por classe de glifo)."""
    total = 0.0
    for c in texto:
        if c == " ":
            fator = 0.278
        elif c in "iljtf.,:;!'|()[]{}":
            fator = 0.30
        elif c in "mwMW":
            fator = 0.88
        elif c == "—":
            fator = 1.0
        elif c in "–-":
            fator = 0.40
        elif c.isupper():
            fator = 0.68
        elif c.isdigit():
            fator = 0.556
        else:
            fator = 0.52
        total += fator
    return total * tamanho * (1.03 if negrito else 1.0)


def _pdf_quebrar(texto: str, tamanho: float, largura: float,
                 negrito: bool = False) -> list[str]:
    """Quebra em linhas que cabem em ``largura`` pontos (palavra
    maior que a linha é partida por caracteres)."""
    linhas = []
    for paragrafo in texto.split("\n"):
        palavras = paragrafo.split()
        if not palavras:
            linhas.append("")
            continue
        atual = ""
        for palavra in palavras:
            while _pdf_largura_texto(palavra, tamanho, negrito) > largura:
                corte = max(1, int(len(palavra) * largura
                                   / _pdf_largura_texto(
                                       palavra, tamanho, negrito)))
                while corte > 1 and _pdf_largura_texto(
                        palavra[:corte], tamanho, negrito) > largura:
                    corte -= 1
                if atual:
                    linhas.append(atual)
                    atual = ""
                linhas.append(palavra[:corte])
                palavra = palavra[corte:]
            candidata = f"{atual} {palavra}".strip()
            if atual and _pdf_largura_texto(candidata, tamanho,
                                            negrito) > largura:
                linhas.append(atual)
                atual = palavra
            else:
                atual = candidata
        if atual or not linhas:
            linhas.append(atual)
    return linhas


def _png_para_pdf(imagem: dict) -> tuple[bytes, str]:
    """PNG -> (pixels crus, /DeviceRGB|/DeviceGray) para o XObject.

    Suporta cor 0/2/4/6 (cinza, RGB, cinza+alfa, RGBA) de 8 bits sem
    entrelaçamento, com todos os filtros de linha (incl. Paeth);
    alfa é composto sobre branco. Paleta, 16 bits ou entrelaçado:
    recusa clara (HTML/DOCX aceitam esses PNGs normalmente).
    """
    info = imagem["info"]
    canais_por_cor = {0: 1, 2: 3, 4: 2, 6: 4}
    if (info["entrelace"] or info["profundidade"] != 8
            or info["cor"] not in canais_por_cor):
        nomes = {0: "cinza", 2: "RGB", 3: "paleta",
                 4: "cinza+alfa", 6: "RGBA"}
        raise DocumentoErro(
            "PDF: PNG "
            f"{nomes.get(info['cor'], info['cor'])} de "
            f"{info['profundidade']} bits"
            f"{' entrelaçado' if info['entrelace'] else ''} não é "
            "suportado; o PDF aceita PNG RGB/RGBA/cinza de 8 bits "
            "sem entrelaçamento — converta a imagem ou use JPEG.")
    canais = canais_por_cor[info["cor"]]
    largura, altura = info["largura"], info["altura"]
    idat = bytearray()
    pos = 8
    dados = imagem["dados"]
    while pos + 8 <= len(dados):
        tamanho = struct.unpack(">I", dados[pos:pos + 4])[0]
        tipo = dados[pos + 4:pos + 8]
        if tipo == b"IDAT":
            idat += dados[pos + 8:pos + 8 + tamanho]
        if tipo == b"IEND":
            break
        pos += 12 + tamanho
    passo = largura * canais
    esperado = altura * (passo + 1)
    descomp = zlib.decompressobj()
    try:
        bruto = descomp.decompress(bytes(idat), esperado + 1)
    except zlib.error:
        raise DocumentoErro("PDF: dados PNG corrompidos "
                            "(zlib recusou o IDAT).") from None
    if len(bruto) != esperado or descomp.unconsumed_tail:
        raise DocumentoErro("PDF: dados PNG incompletos ou excedentes "
                            "para as dimensões declaradas.")
    pixels = bytearray(altura * passo)
    anterior = bytearray(passo)
    for linha_i in range(altura):
        base = linha_i * (passo + 1)
        filtro = bruto[base]
        linha = bytearray(bruto[base + 1:base + 1 + passo])
        if filtro == 1:                 # Sub
            for i in range(canais, passo):
                linha[i] = (linha[i] + linha[i - canais]) & 0xFF
        elif filtro == 2:               # Up
            for i in range(passo):
                linha[i] = (linha[i] + anterior[i]) & 0xFF
        elif filtro == 3:               # Average
            for i in range(passo):
                esquerda = linha[i - canais] if i >= canais else 0
                linha[i] = (linha[i]
                            + ((esquerda + anterior[i]) // 2)) & 0xFF
        elif filtro == 4:               # Paeth
            for i in range(passo):
                a = linha[i - canais] if i >= canais else 0
                b = anterior[i]
                c = anterior[i - canais] if i >= canais else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else \
                    (b if pb <= pc else c)
                linha[i] = (linha[i] + pred) & 0xFF
        elif filtro != 0:
            raise DocumentoErro(
                f"PDF: filtro PNG inválido ({filtro}).")
        pixels[linha_i * passo:(linha_i + 1) * passo] = linha
        anterior = linha
    if canais in (1, 3):
        return bytes(pixels), ("/DeviceGray" if canais == 1
                               else "/DeviceRGB")
    # Com alfa: compõe sobre branco (fundo do documento).
    canais_saida = canais - 1
    saida = bytearray(largura * altura * canais_saida)
    for px in range(largura * altura):
        origem = px * canais
        alfa = pixels[origem + canais_saida]
        destino = px * canais_saida
        for k in range(canais_saida):
            valor = pixels[origem + k]
            saida[destino + k] = (
                valor if alfa == 255 else
                255 if alfa == 0 else
                (valor * alfa + 255 * (255 - alfa) + 127) // 255)
    return bytes(saida), ("/DeviceGray" if canais_saida == 1
                          else "/DeviceRGB")


def _pdf_imagem_xobject(imagem: dict) -> tuple[bytes, bytes]:
    """(dicionário sem /Length, stream) do XObject da imagem."""
    if imagem["formato"] == "jpeg":
        info = imagem["info"]
        if (info["precisao"] != 8 or info["componentes"] not in (1, 3)
                or info["quadro"] not in (0xC0, 0xC1, 0xC2)):
            raise DocumentoErro(
                "PDF: JPEG de "
                f"{info['componentes']} componentes/"
                f"{info['precisao']} bits (quadro "
                f"0x{info['quadro']:02X}) não é suportado; o PDF "
                "aceita JPEG cinza ou RGB de 8 bits, baseline/"
                "progressivo — converta a imagem.")
        espaco = "/DeviceGray" if info["componentes"] == 1 \
            else "/DeviceRGB"
        filtro, stream = "/DCTDecode", imagem["dados"]
    else:
        pixels, espaco = _png_para_pdf(imagem)
        filtro, stream = "/FlateDecode", zlib.compress(pixels, 6)
    dicionario = (
        f"<< /Type /XObject /Subtype /Image "
        f"/Width {imagem['largura']} /Height {imagem['altura']} "
        f"/ColorSpace {espaco} /BitsPerComponent 8 "
        f"/Filter {filtro} /Length {len(stream)} >>").encode("ascii")
    return dicionario, stream


def _pdf_num(valor: float) -> str:
    return f"{valor:.2f}".rstrip("0").rstrip(".")


def _pdf_documento(titulo: str, blocos: list[dict]) -> tuple[bytes, int]:
    """(bytes do PDF, nº de páginas). Layout A4, preto/branco."""
    # Imagens primeiro: erro de formato sai antes de qualquer layout.
    imagens = []
    for bloco in blocos:
        if bloco.get("imagem"):
            dicionario, stream = _pdf_imagem_xobject(bloco["imagem"])
            imagens.append({"bloco": bloco, "dicionario": dicionario,
                            "stream": stream,
                            "nome": f"Im{len(imagens) + 1}"})
    por_bloco = {id(i["bloco"]): i for i in imagens}

    paginas: list[list[bytes]] = [[]]
    y = _PDF_TOPO                     # borda superior do próximo bloco

    def nova_pagina():
        nonlocal y
        paginas.append([])
        y = _PDF_TOPO

    def garantir(altura: float):
        if y - altura < _PDF_FUNDO and y < _PDF_TOPO:
            nova_pagina()

    def op_texto(texto, x, base, tamanho, negrito=False,
                 cinza=0.0):
        fonte = "F2" if negrito else "F1"
        paginas[-1].append(
            f"BT /{fonte} {_pdf_num(tamanho)} Tf "
            f"{_pdf_num(cinza)} g {_pdf_num(x)} {_pdf_num(base)} Td "
            .encode("ascii") + _pdf_literal(texto) + b" Tj ET")

    def texto_quebrado(texto, tamanho, entrelinha, *, x=_PDF_MARGEM,
                       largura=_PDF_LARGURA_UTIL, negrito=False,
                       cinza=0.0, espaco_depois=0.0):
        nonlocal y
        for linha in _pdf_quebrar(texto, tamanho, largura, negrito):
            garantir(entrelinha)
            if linha:
                op_texto(linha, x, y - tamanho * 0.85, tamanho,
                         negrito, cinza)
            y -= entrelinha
        y -= espaco_depois

    def retangulo(x, base, largura, altura, *, preenchimento=None,
                  traco=True):
        ops = []
        if preenchimento is not None:
            ops.append(f"{_pdf_num(preenchimento)} g")
        if traco:
            ops.append("0 G 0.5 w")
        modo = "B" if (preenchimento is not None and traco) else \
            ("f" if preenchimento is not None else "S")
        ops.append(f"{_pdf_num(x)} {_pdf_num(base)} "
                   f"{_pdf_num(largura)} {_pdf_num(altura)} re {modo}")
        paginas[-1].append(" ".join(ops).encode("ascii"))

    def desenhar_tabela(tabela):
        nonlocal y
        colunas, linhas = tabela["colunas"], tabela["linhas"]
        pesos = []
        for j, coluna in enumerate(colunas):
            maior = max([len(coluna)]
                        + [len(linha[j]) for linha in linhas])
            pesos.append(max(4.0, min(30.0, maior)) ** 0.5)
        larguras = [_PDF_LARGURA_UTIL * p / sum(pesos) for p in pesos]
        xs = [_PDF_MARGEM]
        for largura in larguras:
            xs.append(xs[-1] + largura)
        tamanho, entrelinha, pad = 9.5, 12.0, 5.0
        cabecalho = [_pdf_quebrar(c, tamanho, larguras[j] - 2 * pad,
                                  negrito=True)
                     for j, c in enumerate(colunas)]
        altura_cab = max(len(c) for c in cabecalho) * entrelinha + 8

        def desenhar_cabecalho():
            nonlocal y
            garantir(altura_cab + entrelinha + 8)
            retangulo(_PDF_MARGEM, y - altura_cab, _PDF_LARGURA_UTIL,
                      altura_cab, preenchimento=0.0)
            for j, celula in enumerate(cabecalho):
                for k, linha in enumerate(celula):
                    op_texto(linha, xs[j] + pad,
                             y - 4 - tamanho * 0.85 - k * entrelinha,
                             tamanho, negrito=True, cinza=1.0)
            y -= altura_cab

        y -= 6
        desenhar_cabecalho()
        for indice, linha in enumerate(linhas):
            celulas = [_pdf_quebrar(c, tamanho, larguras[j] - 2 * pad)
                       for j, c in enumerate(linha)]
            total = max(len(c) for c in celulas)
            feitas = 0
            while feitas < total:
                cabem = int((y - _PDF_FUNDO - 8) // entrelinha)
                if cabem < 1:
                    nova_pagina()
                    desenhar_cabecalho()
                    continue
                trecho = min(cabem, total - feitas)
                altura_linha = trecho * entrelinha + 8
                retangulo(_PDF_MARGEM, y - altura_linha,
                          _PDF_LARGURA_UTIL, altura_linha,
                          preenchimento=0.94 if indice % 2 else 1.0)
                for x in xs[1:-1]:
                    paginas[-1].append(
                        f"0 G 0.5 w {_pdf_num(x)} "
                        f"{_pdf_num(y - altura_linha)} m "
                        f"{_pdf_num(x)} {_pdf_num(y)} l S"
                        .encode("ascii"))
                for j, celula in enumerate(celulas):
                    for k, texto_linha in enumerate(
                            celula[feitas:feitas + trecho]):
                        if texto_linha:
                            op_texto(
                                texto_linha, xs[j] + pad,
                                y - 4 - tamanho * 0.85
                                - k * entrelinha, tamanho)
                y -= altura_linha
                feitas += trecho
                if feitas < total:
                    nova_pagina()
                    desenhar_cabecalho()
        y -= 10

    def desenhar_imagem(bloco):
        nonlocal y
        imagem, entrada = bloco["imagem"], por_bloco[id(bloco)]
        # Tamanho natural a 96 dpi, reduzido para caber na página.
        largura = imagem["largura"] * 72 / 96
        altura = imagem["altura"] * 72 / 96
        escala = min(1.0, _PDF_LARGURA_UTIL / largura, 640.0 / altura)
        largura, altura = largura * escala, altura * escala
        legenda_linhas = (_pdf_quebrar(imagem["legenda"], 9,
                                       _PDF_LARGURA_UTIL)
                          if imagem["legenda"] else [])
        altura_legenda = len(legenda_linhas) * 12 + 4 \
            if legenda_linhas else 0
        y -= 6
        garantir(altura + altura_legenda)
        x = _PDF_MARGEM + (_PDF_LARGURA_UTIL - largura) / 2
        paginas[-1].append(
            f"q {_pdf_num(largura)} 0 0 {_pdf_num(altura)} "
            f"{_pdf_num(x)} {_pdf_num(y - altura)} cm "
            f"/{entrada['nome']} Do Q".encode("ascii"))
        retangulo(x, y - altura, largura, altura,
                  preenchimento=None)
        y -= altura
        for linha in legenda_linhas:
            largura_linha = _pdf_largura_texto(linha, 9)
            op_texto(linha,
                     _PDF_MARGEM
                     + (_PDF_LARGURA_UTIL - largura_linha) / 2,
                     y - 4 - 9 * 0.85, 9, cinza=0.35)
            y -= 12
        y -= 10

    # Título + régua.
    texto_quebrado(titulo, 24, 30, negrito=True, espaco_depois=4)
    garantir(16)
    paginas[-1].append(
        f"0 G 1.5 w {_pdf_num(_PDF_MARGEM)} {_pdf_num(y)} m "
        f"{_pdf_num(_PDF_MARGEM + _PDF_LARGURA_UTIL)} {_pdf_num(y)} l S"
        .encode("ascii"))
    y -= 16

    for indice, bloco in enumerate(blocos):
        if indice:
            y -= 8
        garantir(20 + 15)       # título da seção não fica órfão
        texto_quebrado(bloco["titulo"], 16, 20, negrito=True,
                       espaco_depois=4)
        for paragrafo in bloco["paragrafos"]:
            texto_quebrado(paragrafo, 11, 15, espaco_depois=6)
        for item in bloco["itens"]:
            linhas_item = _pdf_quebrar(item, 11,
                                       _PDF_LARGURA_UTIL - 18)
            for k, linha in enumerate(linhas_item):
                garantir(15)
                if k == 0:
                    op_texto("•", _PDF_MARGEM + 4, y - 11 * 0.85, 11)
                if linha:
                    op_texto(linha, _PDF_MARGEM + 18, y - 11 * 0.85, 11)
                y -= 15
            y -= 2
        if bloco.get("tabela"):
            desenhar_tabela(bloco["tabela"])
        if bloco.get("imagem"):
            desenhar_imagem(bloco)

    total_paginas = len(paginas)
    for numero, ops in enumerate(paginas, 1):
        rodape = f"Página {numero} de {total_paginas}"
        largura_rodape = _pdf_largura_texto(rodape, 9)
        ops.append(
            f"BT /F1 9 Tf 0.35 g "
            f"{_pdf_num((_PDF_LARGURA - largura_rodape) / 2)} 36 Td "
            .encode("ascii") + _pdf_literal(rodape) + b" Tj ET")

    # Objetos: 1 catálogo, 2 páginas, 3/4 fontes, 5 info (marcador
    # logo no início), imagens, depois página+conteúdo alternados.
    objetos: dict[int, bytes] = {}
    proximo = 6
    for entrada in imagens:
        entrada["objeto"] = proximo
        objetos[proximo] = (entrada["dicionario"] + b"\nstream\n"
                            + entrada["stream"] + b"\nendstream")
        proximo += 1
    ids_paginas = []
    recursos_imagens = ""
    if imagens:
        recursos_imagens = " /XObject << " + " ".join(
            f"/{e['nome']} {e['objeto']} 0 R" for e in imagens) + " >>"
    for ops in paginas:
        id_pagina, id_conteudo = proximo, proximo + 1
        proximo += 2
        ids_paginas.append(id_pagina)
        conteudo = b"\n".join(ops) + b"\n"
        objetos[id_pagina] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 "
            f"{_pdf_num(_PDF_LARGURA)} {_pdf_num(_PDF_ALTURA)}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >>"
            f"{recursos_imagens} >> /Contents {id_conteudo} 0 R >>"
        ).encode("ascii")
        objetos[id_conteudo] = (
            f"<< /Length {len(conteudo)} >>\nstream\n".encode("ascii")
            + conteudo + b"endstream")
    agora = datetime.now(timezone.utc).strftime("D:%Y%m%d%H%M%SZ")
    objetos[1] = b"<< /Type /Catalog /Pages 2 0 R /Lang (pt-BR) >>"
    objetos[2] = (
        "<< /Type /Pages /Kids ["
        + " ".join(f"{i} 0 R" for i in ids_paginas)
        + f"] /Count {total_paginas} >>").encode("ascii")
    objetos[3] = (b"<< /Type /Font /Subtype /Type1 "
                  b"/BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objetos[4] = (b"<< /Type /Font /Subtype /Type1 "
                  b"/BaseFont /Helvetica-Bold "
                  b"/Encoding /WinAnsiEncoding >>")
    objetos[5] = (
        b"<< /Title " + _pdf_literal(titulo)
        + b" /Author (Myra) /Creator (Myra) /Producer (Myra) "
        + f"/Keywords ({MARCADOR}:tipo=documento) ".encode("ascii")
        + f"/CreationDate ({agora}) /ModDate ({agora}) >>"
        .encode("ascii"))

    saida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for numero in sorted(objetos):
        offsets[numero] = len(saida)
        saida += f"{numero} 0 obj\n".encode("ascii")
        saida += objetos[numero] + b"\nendobj\n"
    inicio_xref = len(saida)
    total_objetos = max(objetos) + 1
    saida += f"xref\n0 {total_objetos}\n".encode("ascii")
    saida += b"0000000000 65535 f \n"
    for numero in range(1, total_objetos):
        saida += f"{offsets[numero]:010d} 00000 n \n".encode("ascii")
    saida += (f"trailer\n<< /Size {total_objetos} /Root 1 0 R "
              f"/Info 5 0 R >>\nstartxref\n{inicio_xref}\n%%EOF\n"
              ).encode("ascii")
    return bytes(saida), total_paginas


def gerar_documento_pdf(workspace, nome, titulo, secoes, *,
                        sobrescrever=False) -> dict:
    """Documento ``.pdf`` real (A4 paginado, só stdlib, sem rede) +
    preview HTML + Markdown — mesmos argumentos de
    ``gerar_documento``.

    Título, seções, parágrafos e itens com quebra de linha/página e
    rodapé ``Página X de Y``; ``tabela`` com grade e cabeçalho
    repetido; ``imagem`` PNG/JPEG do workspace embutida. Texto em
    WinAnsi (acentos do pt-BR); caractere fora dele vira ``?``.
    """
    titulo_norm = _texto(titulo, "titulo", MAX_TITULO, obrigatorio=True,
                         linha_unica=True)
    blocos = _normalizar_blocos(secoes, "secoes", MAX_SECOES, workspace)
    conteudo, paginas = _pdf_documento(titulo_norm, blocos)
    resultado = _gravar_binario_com_preview(
        workspace, nome, "pdf", conteudo, sobrescrever,
        lambda: gerar_documento(workspace, nome, titulo, secoes,
                                formato="ambos",
                                sobrescrever=sobrescrever))
    resultado["paginas"] = paginas
    return resultado


# ------------------------------------------------------------------ XLSX
_NS_XL = ("http://schemas.openxmlformats.org/spreadsheetml/2006/main")
_CT_XLSX = ("application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet.main+xml")
_CT_XL = "application/vnd.openxmlformats-officedocument.spreadsheetml."


def _coluna_letra(indice: int) -> str:
    """0->A, 25->Z, 26->AA (referência de célula do Excel)."""
    letras = ""
    indice += 1
    while indice:
        indice, resto = divmod(indice - 1, 26)
        letras = chr(65 + resto) + letras
    return letras


def _nome_aba(titulo: str) -> str:
    """Nome de aba válido no Excel: ≤31 chars, sem []:*?/\\ nem ' nas
    pontas; 'History' é reservado."""
    nome = re.sub(r"[\[\]:*?/\\]", " ", titulo).strip().strip("'").strip()
    nome = re.sub(r"\s+", " ", nome)[:31].strip().strip("'").strip()
    if not nome:
        return "Planilha"
    if nome.lower() == "history":
        nome = (nome + " (Myra)")[:31]
    return nome


def _xlsx_celula(ref: str, valor, estilo: int) -> str:
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if (isinstance(valor, float) and not math.isfinite(valor)) or \
                (isinstance(valor, int) and valor.bit_length() > 1024):
            # Excel guarda número como double: fora disso, repararia o
            # arquivo. O CSV continua aceitando o inteiro exato.
            raise DocumentoErro(
                "célula numérica inválida para .xlsx (infinito/NaN); "
                "use um número finito ou texto.")
        return (f'<c r="{ref}" s="{estilo}">'
                f"<v>{valor!r}</v></c>")
    texto = str(valor)
    if not texto:
        return ""
    # inlineStr: texto é sempre texto — "=SOMA(...)" nunca vira fórmula.
    return (f'<c r="{ref}" s="{estilo}" t="inlineStr"><is>'
            f'<t xml:space="preserve">{_x(texto)}</t></is></c>')


def _xlsx_bytes(titulo: str, cols: list, dados: list) -> bytes:
    ultima = f"{_coluna_letra(len(cols) - 1)}{len(dados) + 1}"
    larguras = []
    for j, coluna in enumerate(cols):
        maior = max([len(coluna)]
                    + [len(str(linha[j])) for linha in dados])
        larguras.append(min(max(maior + 2, 12), 48))
    cols_xml = "".join(
        f'<col min="{j + 1}" max="{j + 1}" width="{largura}" '
        'customWidth="1"/>' for j, largura in enumerate(larguras))
    linhas_xml = [
        '<row r="1" ht="30" customHeight="1">' + "".join(
            _xlsx_celula(f"{_coluna_letra(j)}1", coluna, 1)
            for j, coluna in enumerate(cols)) + "</row>"]
    for i, linha in enumerate(dados, 2):
        celulas = "".join(
            _xlsx_celula(f"{_coluna_letra(j)}{i}", valor, 2)
            for j, valor in enumerate(linha))
        linhas_xml.append(f'<row r="{i}">{celulas}</row>')
    orientacao = "landscape" if len(cols) > 6 else "portrait"
    planilha = _xml_doc(
        f'<worksheet xmlns="{_NS_XL}" xmlns:r="{_NS_R}">'
        '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
        f'<dimension ref="A1:{ultima}"/>'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
        'state="frozen"/><selection pane="bottomLeft" '
        'activeCell="A2" sqref="A2"/></sheetView></sheetViews>'
        '<sheetFormatPr defaultRowHeight="15"/>'
        f"<cols>{cols_xml}</cols>"
        f"<sheetData>{''.join(linhas_xml)}</sheetData>"
        f'<autoFilter ref="A1:{ultima}"/>'
        f'<pageSetup paperSize="9" orientation="{orientacao}" '
        'fitToWidth="1" fitToHeight="0"/>'
        '<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" '
        'header="0.3" footer="0.3"/></worksheet>')
    borda = ("<border>" + "".join(
        f'<{lado} style="thin"><color rgb="FF000000"/></{lado}>'
        for lado in ("left", "right", "top", "bottom"))
        + "<diagonal/></border>")
    estilos = _xml_doc(
        f'<styleSheet xmlns="{_NS_XL}">'
        '<fonts count="2">'
        '<font><sz val="11"/><color rgb="FF000000"/>'
        '<name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/>'
        '<name val="Calibri"/></font></fonts>'
        '<fills count="3"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid">'
        '<fgColor rgb="FF000000"/><bgColor rgb="FF000000"/>'
        "</patternFill></fill></fills>"
        f'<borders count="2"><border><left/><right/><top/><bottom/>'
        f"<diagonal/></border>{borda}</borders>"
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" '
        'fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="3">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" '
        'applyFont="1" applyFill="1" applyBorder="1" '
        'applyAlignment="1"><alignment horizontal="center" '
        'vertical="center" wrapText="1"/></xf>'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" '
        'applyBorder="1" applyAlignment="1">'
        '<alignment vertical="top" wrapText="1"/></xf></cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" '
        'builtinId="0"/></cellStyles></styleSheet>')
    workbook = _xml_doc(
        f'<workbook xmlns="{_NS_XL}" xmlns:r="{_NS_R}">'
        '<bookViews><workbookView xWindow="0" yWindow="0" '
        'windowWidth="16000" windowHeight="9000"/></bookViews>'
        f'<sheets><sheet name={_xa(_nome_aba(titulo))} sheetId="1" '
        'r:id="rId1"/></sheets></workbook>')
    return _pacote_ooxml(
        "planilha", titulo, "xl/workbook.xml", _CT_XLSX,
        [("xl/worksheets/sheet1.xml", _CT_XL + "worksheet+xml"),
         ("xl/styles.xml", _CT_XL + "styles+xml")],
        [],
        [("xl/workbook.xml", workbook),
         ("xl/_rels/workbook.xml.rels", _rels_xml(
             [("rId1", "worksheet", "worksheets/sheet1.xml"),
              ("rId2", "styles", "styles.xml")])),
         ("xl/worksheets/sheet1.xml", planilha),
         ("xl/styles.xml", estilos)])


def gerar_planilha_xlsx(workspace, nome, titulo, colunas, linhas, *,
                        delimitador=";", sobrescrever=False) -> dict:
    """Planilha ``.xlsx`` real (Excel/LibreOffice) + CSV + preview HTML
    — mesmos argumentos de ``gerar_planilha``.

    Cabeçalho preto/branco negrito, primeira linha congelada, filtro,
    larguras estimadas e ajuste à página. Números são células
    numéricas; texto (mesmo começando com ``=``) é sempre texto, nunca
    fórmula. Sem fórmulas, datas/moeda formatadas nem várias abas:
    uma aba só, nomeada a partir do título.
    """
    if delimitador not in (";", ","):
        raise DocumentoErro("delimitador deve ser ';' ou ','.")
    titulo_norm, cols, dados = _normalizar_planilha(titulo, colunas,
                                                    linhas)
    conteudo = _xlsx_bytes(titulo_norm, cols, dados)
    resultado = _gravar_binario_com_preview(
        workspace, nome, "xlsx", conteudo, sobrescrever,
        lambda: gerar_planilha(workspace, nome, titulo, colunas, linhas,
                               delimitador=delimitador,
                               sobrescrever=sobrescrever))
    resultado["aba"] = _nome_aba(titulo_norm)
    return resultado


# ------------------------------------------------------------------ PPTX
_NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_NS_P = ("http://schemas.openxmlformats.org/presentationml/2006/main")
_CT_PPTX = ("application/vnd.openxmlformats-officedocument."
            "presentationml.presentation.main+xml")
_CT_P = "application/vnd.openxmlformats-officedocument.presentationml."
_SLIDE_CX, _SLIDE_CY = 12_192_000, 6_858_000   # 16:9 (13,33 x 7,5 pol)


def _a_paragrafo(texto: str, tamanho: int, *, negrito=False,
                 alinhamento="l", bullet=False,
                 espaco_antes=0) -> str:
    """Parágrafo DrawingML; tamanho em pontos (sz = centésimos)."""
    recuo = ' marL="228600" indent="-228600"' if bullet else ""
    marcador = '<a:buChar char="•"/>' if bullet else "<a:buNone/>"
    espaco = (f'<a:spcBef><a:spcPts val="{espaco_antes}"/></a:spcBef>'
              if espaco_antes else "")
    return (
        f'<a:p><a:pPr algn="{alinhamento}"{recuo}>{espaco}{marcador}'
        f'<a:defRPr sz="{tamanho * 100}"/></a:pPr>'
        f'<a:r><a:rPr lang="pt-BR" sz="{tamanho * 100}"'
        f'{" b=\"1\"" if negrito else ""}>'
        '<a:solidFill><a:srgbClr val="000000"/></a:solidFill>'
        '<a:latin typeface="Calibri"/></a:rPr>'
        f"<a:t>{_x(texto)}</a:t></a:r></a:p>")


def _a_paragrafos(texto: str, tamanho: int, **opcoes) -> list:
    return [_a_paragrafo(linha, tamanho, **opcoes)
            for linha in texto.split("\n")]


def _pptx_forma(forma_id: int, nome_forma: str, x: int, y: int,
                cx: int, cy: int, paragrafos, *, placeholder=None,
                ancora="t", preenchimento=None) -> str:
    ph = ""
    if placeholder:
        tipo, idx = placeholder
        ph = (f'<p:ph type="{tipo}"'
              + (f' idx="{idx}"' if idx is not None else "") + "/>")
    fill = (f'<a:solidFill><a:srgbClr val="{preenchimento}"/>'
            "</a:solidFill>" if preenchimento else "<a:noFill/>")
    corpo = ""
    if paragrafos is not None:
        corpo = (
            f'<p:txBody><a:bodyPr wrap="square" anchor="{ancora}">'
            "<a:normAutofit/></a:bodyPr><a:lstStyle/>"
            + ("".join(paragrafos) or _a_paragrafo("", 18))
            + "</p:txBody>")
    return (
        f"<p:sp><p:nvSpPr><p:cNvPr id=\"{forma_id}\" "
        f"name={_xa(nome_forma)}/>"
        '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
        f"<p:nvPr>{ph}</p:nvPr></p:nvSpPr>"
        f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/>'
        f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f"{fill}<a:ln><a:noFill/></a:ln></p:spPr>{corpo}</p:sp>")


def _pptx_sp_tree(formas) -> str:
    return (
        "<p:spTree><p:nvGrpSpPr>"
        '<p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/>'
        "</p:nvGrpSpPr><p:grpSpPr><a:xfrm>"
        '<a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/>'
        f"</a:xfrm></p:grpSpPr>{''.join(formas)}</p:spTree>")


def _pptx_fundo() -> str:
    return ('<p:bg><p:bgPr><a:solidFill>'
            '<a:srgbClr val="FFFFFF"/></a:solidFill>'
            "<a:effectLst/></p:bgPr></p:bg>")


def _pptx_slide_xml(bloco: dict | None, titulo: str,
                    subtitulo: str) -> bytes:
    """bloco=None gera a capa; senão, slide título + parágrafos/itens."""
    pol = 914_400
    if bloco is None:
        formas = [
            _pptx_forma(2, "Faixa", 0, int(2.55 * pol), _SLIDE_CX,
                        int(0.09 * pol), None, preenchimento="000000"),
            _pptx_forma(3, "Título", int(0.7 * pol), int(1.15 * pol),
                        int(11.93 * pol), int(1.3 * pol),
                        [_a_paragrafo(titulo, 44, negrito=True,
                                      alinhamento="ctr")],
                        placeholder=("title", None), ancora="b"),
        ]
        if subtitulo:
            formas.append(_pptx_forma(
                4, "Subtítulo", int(0.7 * pol), int(2.95 * pol),
                int(11.93 * pol), int(1.0 * pol),
                _a_paragrafos(subtitulo, 24, alinhamento="ctr"),
                placeholder=("body", 1)))
    else:
        paragrafos = [par for p in bloco["paragrafos"]
                      for par in _a_paragrafos(p, 24, espaco_antes=600)]
        paragrafos += [par for item in bloco["itens"]
                       for par in _a_paragrafos(item, 24, bullet=True,
                                                espaco_antes=400)]
        formas = [
            _pptx_forma(2, "Faixa", 0, 0, _SLIDE_CX, int(0.09 * pol),
                        None, preenchimento="000000"),
            _pptx_forma(3, "Título", int(0.6 * pol), int(0.35 * pol),
                        int(12.13 * pol), int(1.05 * pol),
                        [_a_paragrafo(bloco["titulo"], 36, negrito=True)],
                        placeholder=("title", None), ancora="ctr"),
            _pptx_forma(4, "Conteúdo", int(0.6 * pol), int(1.65 * pol),
                        int(12.13 * pol), int(5.35 * pol), paragrafos,
                        placeholder=("body", 1)),
        ]
    return _xml_doc(
        f'<p:sld xmlns:a="{_NS_A}" xmlns:r="{_NS_R}" xmlns:p="{_NS_P}">'
        f'<p:cSld>{_pptx_fundo()}{_pptx_sp_tree(formas)}</p:cSld>'
        "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>")


def _pptx_tema_xml() -> bytes:
    cores = "".join(
        f'<a:{nome}><a:srgbClr val="{valor}"/></a:{nome}>'
        for nome, valor in (
            ("dk2", "000000"), ("lt2", "FFFFFF"), ("accent1", "000000"),
            ("accent2", "404040"), ("accent3", "808080"),
            ("accent4", "BFBFBF"), ("accent5", "262626"),
            ("accent6", "595959"), ("hlink", "000000"),
            ("folHlink", "404040")))
    fonte = ('<a:latin typeface="Calibri"/><a:ea typeface=""/>'
             '<a:cs typeface=""/>')
    preenchimentos = "".join(
        "<a:solidFill><a:schemeClr val=\"phClr\">"
        f'<a:lumMod val="{valor}"/></a:schemeClr></a:solidFill>'
        for valor in (100_000, 95_000, 90_000))
    linhas = "".join(
        f'<a:ln w="{largura}" cap="flat" cmpd="sng" algn="ctr">'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:prstDash val="solid"/></a:ln>'
        for largura in (9_525, 19_050, 28_575))
    efeitos = "<a:effectStyle><a:effectLst/></a:effectStyle>" * 3
    return _xml_doc(
        f'<a:theme xmlns:a="{_NS_A}" name="Myra Preto e Branco">'
        "<a:themeElements>"
        '<a:clrScheme name="Preto e Branco">'
        '<a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>'
        '<a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>'
        f"{cores}</a:clrScheme>"
        '<a:fontScheme name="Myra">'
        f"<a:majorFont>{fonte}</a:majorFont>"
        f"<a:minorFont>{fonte}</a:minorFont></a:fontScheme>"
        '<a:fmtScheme name="Myra">'
        f"<a:fillStyleLst>{preenchimentos}</a:fillStyleLst>"
        f"<a:lnStyleLst>{linhas}</a:lnStyleLst>"
        f"<a:effectStyleLst>{efeitos}</a:effectStyleLst>"
        f"<a:bgFillStyleLst>{preenchimentos}</a:bgFillStyleLst>"
        "</a:fmtScheme></a:themeElements></a:theme>")


def _pptx_placeholders_mestre() -> list:
    pol = 914_400
    return [
        _pptx_forma(2, "Título", int(0.6 * pol), int(0.35 * pol),
                    int(12.13 * pol), int(1.05 * pol),
                    [_a_paragrafo("", 36, negrito=True)],
                    placeholder=("title", None)),
        _pptx_forma(3, "Conteúdo", int(0.6 * pol), int(1.65 * pol),
                    int(12.13 * pol), int(5.35 * pol),
                    [_a_paragrafo("", 24)], placeholder=("body", 1)),
    ]


def _pptx_bytes(titulo: str, subtitulo: str, blocos: list[dict]) -> bytes:
    total = len(blocos) + 1                     # capa + slides
    ids_slides = "".join(
        f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>'
        for i in range(1, total + 1))
    apresentacao = _xml_doc(
        f'<p:presentation xmlns:a="{_NS_A}" xmlns:r="{_NS_R}" '
        f'xmlns:p="{_NS_P}">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" '
        'r:id="rId1"/></p:sldMasterIdLst>'
        f"<p:sldIdLst>{ids_slides}</p:sldIdLst>"
        f'<p:sldSz cx="{_SLIDE_CX}" cy="{_SLIDE_CY}" '
        'type="screen16x9"/>'
        '<p:notesSz cx="6858000" cy="9144000"/>'
        "<p:defaultTextStyle>"
        '<a:lvl1pPr marL="0" algn="l"><a:defRPr sz="1800">'
        '<a:solidFill><a:srgbClr val="000000"/></a:solidFill>'
        '<a:latin typeface="Calibri"/></a:defRPr></a:lvl1pPr>'
        "</p:defaultTextStyle></p:presentation>")
    estilo_texto = (
        '<a:lvl1pPr marL="0" algn="l"><a:defRPr sz="{sz}"{b}>'
        '<a:solidFill><a:srgbClr val="000000"/></a:solidFill>'
        '<a:latin typeface="Calibri"/></a:defRPr></a:lvl1pPr>')
    mestre = _xml_doc(
        f'<p:sldMaster xmlns:a="{_NS_A}" xmlns:r="{_NS_R}" '
        f'xmlns:p="{_NS_P}">'
        f'<p:cSld>{_pptx_fundo()}'
        f'{_pptx_sp_tree(_pptx_placeholders_mestre())}</p:cSld>'
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" '
        'accent1="accent1" accent2="accent2" accent3="accent3" '
        'accent4="accent4" accent5="accent5" accent6="accent6" '
        'hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" '
        'r:id="rId1"/></p:sldLayoutIdLst>'
        "<p:txStyles>"
        f"<p:titleStyle>{estilo_texto.format(sz=3600, b=' b=\"1\"')}"
        "</p:titleStyle>"
        f"<p:bodyStyle>{estilo_texto.format(sz=2400, b='')}"
        "</p:bodyStyle>"
        f"<p:otherStyle>{estilo_texto.format(sz=1800, b='')}"
        "</p:otherStyle></p:txStyles></p:sldMaster>")
    layout = _xml_doc(
        f'<p:sldLayout xmlns:a="{_NS_A}" xmlns:r="{_NS_R}" '
        f'xmlns:p="{_NS_P}" type="tx" preserve="1">'
        '<p:cSld name="Título e conteúdo">'
        f'{_pptx_sp_tree(_pptx_placeholders_mestre())}</p:cSld>'
        "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>"
        "</p:sldLayout>")
    partes = [
        ("ppt/presentation.xml", apresentacao),
        ("ppt/_rels/presentation.xml.rels", _rels_xml(
            [("rId1", "slideMaster", "slideMasters/slideMaster1.xml")]
            + [(f"rId{i + 1}", "slide", f"slides/slide{i}.xml")
               for i in range(1, total + 1)])),
        ("ppt/slideMasters/slideMaster1.xml", mestre),
        ("ppt/slideMasters/_rels/slideMaster1.xml.rels", _rels_xml(
            [("rId1", "slideLayout",
              "../slideLayouts/slideLayout1.xml"),
             ("rId2", "theme", "../theme/theme1.xml")])),
        ("ppt/slideLayouts/slideLayout1.xml", layout),
        ("ppt/slideLayouts/_rels/slideLayout1.xml.rels", _rels_xml(
            [("rId1", "slideMaster",
              "../slideMasters/slideMaster1.xml")])),
        ("ppt/theme/theme1.xml", _pptx_tema_xml()),
    ]
    slides_xml = [_pptx_slide_xml(None, titulo, subtitulo)] + [
        _pptx_slide_xml(bloco, titulo, subtitulo) for bloco in blocos]
    for i, slide in enumerate(slides_xml, 1):
        partes.append((f"ppt/slides/slide{i}.xml", slide))
        partes.append((f"ppt/slides/_rels/slide{i}.xml.rels",
                       _rels_xml([("rId1", "slideLayout",
                                   "../slideLayouts/"
                                   "slideLayout1.xml")])))
    overrides = [
        ("ppt/slideMasters/slideMaster1.xml",
         _CT_P + "slideMaster+xml"),
        ("ppt/slideLayouts/slideLayout1.xml",
         _CT_P + "slideLayout+xml"),
        ("ppt/theme/theme1.xml",
         "application/vnd.openxmlformats-officedocument.theme+xml"),
    ] + [(f"ppt/slides/slide{i}.xml", _CT_P + "slide+xml")
         for i in range(1, total + 1)]
    return _pacote_ooxml("apresentacao", titulo,
                         "ppt/presentation.xml", _CT_PPTX, overrides,
                         [], partes)


def gerar_apresentacao_pptx(workspace, nome, titulo, slides, *,
                            subtitulo=None,
                            sobrescrever=False) -> dict:
    """Apresentação ``.pptx`` real (PowerPoint/LibreOffice, 16:9) +
    preview HTML navegável — mesmos argumentos de
    ``gerar_apresentacao``. Capa + um slide por item, preto/branco,
    itens com marcadores. Sem gráficos/notas/animações; slide com
    ``tabela``/``imagem`` é recusado explicitamente (o HTML de
    ``gerar_apresentacao`` e o documento DOCX/PDF suportam) — nunca
    ignorado em silêncio."""
    titulo_norm = _texto(titulo, "titulo", MAX_TITULO, obrigatorio=True,
                         linha_unica=True)
    subtitulo_norm = _texto(subtitulo, "subtitulo", MAX_TITULO)
    blocos = _normalizar_blocos(slides, "slides", MAX_SLIDES, workspace)
    if _tem_rico(blocos):
        raise DocumentoErro(
            "apresentação .pptx ainda não suporta tabela/imagem nos "
            "slides; nada foi gerado. Use gerar_apresentacao (HTML, "
            "com tabela/imagem) ou remova tabela/imagem dos slides "
            "para gerar o .pptx.")
    conteudo = _pptx_bytes(titulo_norm, subtitulo_norm, blocos)
    return _gravar_binario_com_preview(
        workspace, nome, "pptx", conteudo, sobrescrever,
        lambda: gerar_apresentacao(workspace, nome, titulo, slides,
                                   subtitulo=subtitulo,
                                   sobrescrever=sobrescrever))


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
                or caminho.suffix.lower() not in
                (".html", ".csv", ".md") + EXTENSOES_BINARIAS
                or not _eh_da_myra(caminho)):
            continue
        dados = caminho.read_bytes()
        sufixo = caminho.suffix.lower()
        tipo = "planilha" if sufixo == ".csv" else None
        if sufixo in EXTENSOES_BINARIAS:
            tipo = _tipo_marcador_binario(caminho) or {
                ".pptx": "apresentacao", ".xlsx": "planilha",
                ".docx": "documento", ".pdf": "documento"}[sufixo]
        else:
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
            "apresentacao": "HTML navegável (slides, teclado, "
                            "impressão; tabela/imagem nos slides)",
            "planilha": "CSV + HTML (tabela para preview)",
            "documento": "HTML com índice e/ou Markdown "
                         "(tabela/imagem nas seções)",
        },
        "binarios": {
            "apresentacao": ".pptx (16:9) + preview HTML "
                            "[gerar_apresentacao_pptx; recusa "
                            "tabela/imagem nos slides]",
            "planilha": ".xlsx + CSV + preview HTML "
                        "[gerar_planilha_xlsx]",
            "documento": ".docx ou .pdf (A4 paginado) + HTML + "
                         "Markdown, com tabela/imagem "
                         "[gerar_documento_docx/gerar_documento_pdf]",
        },
        "nao_gera": ["gráficos", "animações", "macros",
                     "tabela/imagem em .pptx"],
        "limites": {
            "titulo_caracteres": MAX_TITULO,
            "slides": MAX_SLIDES,
            "secoes": MAX_SECOES,
            "colunas": MAX_COLUNAS,
            "linhas": MAX_LINHAS,
            "tabela_colunas": MAX_TABELA_COLUNAS,
            "tabela_linhas_por_bloco": MAX_TABELA_LINHAS,
            "imagem_bytes": MAX_IMAGEM_BYTES,
            "imagens_bytes_total": MAX_IMAGENS_BYTES_TOTAL,
            "bytes_por_arquivo": MAX_BYTES,
        },
    }
