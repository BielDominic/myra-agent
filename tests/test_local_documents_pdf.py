# -*- coding: utf-8 -*-
"""PDF binário local + documentos ricos (tasks/local_documents.py).

PDF A4 só com stdlib (header/xref/EOF conferidos, texto extraído dos
streams sem compressão, tabela paginada, JPEG via DCTDecode, PNG
decodificado via zlib/filtros) e blocos com ``tabela``/``imagem``
renderizados em HTML/Markdown/DOCX/PDF — com confinamento da imagem
ao workspace (sem symlink/escape) e recusa explícita no PPTX.
"""
import base64
import binascii
import hashlib
import os
import re
import struct
import zipfile
import zlib
from xml.etree import ElementTree as ET

import pytest

from tasks import local_documents as docs

XSS = '<script>alert("xss")</script>'
NS = {
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/"
         "relationships",
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
}


@pytest.fixture()
def ws(tmp_path):
    return tmp_path / "workspace"


# ------------------------------------------------------------ fixtures
def _chunk(tipo: bytes, dados: bytes) -> bytes:
    return (struct.pack(">I", len(dados)) + tipo + dados
            + struct.pack(">I", binascii.crc32(tipo + dados) & 0xFFFFFFFF))


def _png(largura, altura, cor, linhas, *, profundidade=8, entrelace=0,
         extras=()):
    """PNG mínimo válido: ``linhas`` = bytes crus por linha (sem filtro)."""
    ihdr = struct.pack(">IIBBBBB", largura, altura, profundidade, cor,
                       0, 0, entrelace)
    bruto = b"".join(b"\x00" + linha for linha in linhas)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + b"".join(_chunk(t, d) for t, d in extras)
            + _chunk(b"IDAT", zlib.compress(bruto))
            + _chunk(b"IEND", b""))


def _png_scanlines(largura, altura, cor, bruto_com_filtros):
    ihdr = struct.pack(">IIBBBBB", largura, altura, 8, cor, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(bruto_com_filtros))
            + _chunk(b"IEND", b""))


def _jpeg_2x2() -> bytes:
    """JPEG JFIF real 2x2 (fixture gerada uma vez, embutida em base64)."""
    return base64.b64decode(
        "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAMCAgMCAgMDAwMEAwMEBQgFBQQEBQoH"
        "BwYIDAoMDAsKCwsNDhIQDQ4RDgsLEBYQERMUFRUVDA8XGBYUGBIUFRT/2wBDAQME"
        "BAUEBQkFBQkUDQsNFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQU"
        "FBQUFBQUFBQUFBQUFBT/wAARCAACAAIDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEA"
        "AAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIh"
        "MUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6"
        "Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZ"
        "mqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx"
        "8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREA"
        "AgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAV"
        "YnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hp"
        "anN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPE"
        "xcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwD5"
        "0ooor8MP9Uz/2Q==")


def _gravar_imagem(ws, rel, dados):
    caminho = ws / rel
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(dados)
    return caminho


def _png_rgba(ws, rel="imagens/foto.png"):
    dados = _png(2, 2, 6, [bytes([255, 0, 0, 255, 0, 255, 0, 128]),
                            bytes([0, 0, 255, 255, 10, 20, 30, 0])])
    _gravar_imagem(ws, rel, dados)
    return dados


def _arquivo(ws, resultado, nome):
    entrada = next(a for a in resultado["arquivos"] if a["nome"] == nome)
    caminho = ws / entrada["caminho"]
    dados = caminho.read_bytes()
    assert entrada["bytes"] == len(dados)
    assert entrada["sha256"] == hashlib.sha256(dados).hexdigest()
    return caminho, dados


# --------------------------------------------------------- leitura PDF
def _validar_pdf(pdf: bytes) -> int:
    """Header, EOF, startxref e offsets do xref apontando p/ objetos."""
    assert pdf.startswith(b"%PDF-1.4\n")
    assert pdf.rstrip().endswith(b"%%EOF")
    m = re.search(rb"startxref\n(\d+)\n%%EOF", pdf)
    assert m, "sem startxref"
    inicio = int(m.group(1))
    assert pdf[inicio:inicio + 4] == b"xref"
    linhas = pdf[inicio:].split(b"\n")
    assert linhas[1].split()[0] == b"0"
    total = int(linhas[1].split()[1])
    assert linhas[2] == b"0000000000 65535 f "
    for numero in range(1, total):
        offset = int(linhas[2 + numero][:10])
        assert pdf[offset:offset + len(f"{numero} 0 obj")] == \
            f"{numero} 0 obj".encode(), f"offset errado do objeto {numero}"
    assert f"/Size {total}".encode() in pdf
    assert b"/Root 1 0 R" in pdf and b"/Info 5 0 R" in pdf
    assert b"myra-documento:tipo=documento" in pdf[:65_536]
    return total


def _texto_dos_streams(pdf: bytes) -> str:
    """Texto dos operadores Tj dos streams de conteúdo (WinAnsi)."""
    textos = []
    for m in re.finditer(rb"\((?:\\.|[^\\()])*\) Tj", pdf, re.DOTALL):
        bruto = m.group(0)[1:-4]           # sem parênteses nem " Tj"
        bruto = re.sub(rb"\\([0-7]{3})",
                       lambda g: bytes([int(g.group(1), 8)]), bruto)
        bruto = bruto.replace(b"\\(", b"(").replace(b"\\)", b")") \
                     .replace(b"\\\\", b"\\")
        textos.append(bruto.decode("cp1252"))
    return "\n".join(textos)


def _stream_do_filtro(pdf: bytes, filtro: bytes) -> bytes:
    m = re.search(rb"/Filter /" + filtro + rb" /Length (\d+) >>\nstream\n",
                  pdf)
    assert m, f"sem stream {filtro.decode()}"
    inicio = m.end()
    return pdf[inicio:inicio + int(m.group(1))]


# ------------------------------------------------------------------ PDF
def test_pdf_estrutura_texto_acentos_e_preview(ws):
    r = docs.gerar_documento_pdf(
        ws, "Relatório Final.pdf", "Relatório Mensal",
        [{"titulo": "Introdução",
          "paragrafos": ["Texto com acentuação: coração, página, "
                         "relatório.",
                         "Emoji 😀 e CJK 漢字 fora do WinAnsi."],
          "itens": ["Primeiro (item)", "Segundo \\ item"]}])
    assert r["ok"] and r["tipo"] == "documento"
    assert r["formato"] == "pdf+html" and r["paginas"] == 1
    assert [a["nome"] for a in r["arquivos"]] == \
        ["relatorio-final.html", "relatorio-final.md",
         "relatorio-final.pdf"]
    assert r["preview_arquivo"] == "relatorio-final.html"
    html = docs.preview_html(ws, r["preview_arquivo"])
    assert html is not None and "Relatório Mensal" in html

    _, pdf = _arquivo(ws, r, "relatorio-final.pdf")
    _validar_pdf(pdf)
    assert b"/MediaBox [0 0 595.28 841.89]" in pdf     # A4
    assert b"/BaseFont /Helvetica" in pdf
    assert b"/WinAnsiEncoding" in pdf
    texto = _texto_dos_streams(pdf)
    for trecho in ("Relatório Mensal", "Introdução",
                   "coração, página, relatório.",
                   "Primeiro (item)", "Segundo \\ item",
                   "Emoji ? e CJK ?? fora do WinAnsi.",
                   "Página 1 de 1"):
        assert trecho in texto, trecho
    # Escape de literal PDF presente no stream cru.
    assert rb"Primeiro \(item\)" in pdf

    itens = {i["nome"]: i["tipo"] for i in docs.listar_documentos(ws)}
    assert itens["relatorio-final.pdf"] == "documento"
    cap = docs.capacidades()
    assert not any("PDF" in item for item in cap["nao_gera"])
    assert ".pdf" in cap["binarios"]["documento"]


def test_pdf_paginacao_tabela_com_cabecalho_repetido(ws):
    linhas = [[f"Produto número {i}", i, "R$ 10,00"] for i in range(80)]
    r = docs.gerar_documento_pdf(
        ws, "estoque", "Estoque",
        [{"titulo": "Itens",
          "tabela": {"colunas": ["Produto", "Quantidade", "Preço"],
                     "linhas": linhas}}])
    assert r["paginas"] >= 2
    _, pdf = _arquivo(ws, r, "estoque.pdf")
    _validar_pdf(pdf)
    texto = _texto_dos_streams(pdf)
    assert "Produto número 0" in texto
    assert "Produto número 79" in texto
    # Cabeçalho repetido ao quebrar a tabela entre páginas.
    assert texto.count("Quantidade") >= 2
    assert f"Página 2 de {r['paginas']}" in texto
    # Grade da tabela: retângulos/linhas nos streams.
    assert b" re " in pdf and b" l S" in pdf


def test_pdf_imagem_jpeg_dctdecode_e_png_flate(ws):
    _png_rgba(ws)
    jpeg = _jpeg_2x2()
    _gravar_imagem(ws, "imagens/foto.jpg", jpeg)
    r = docs.gerar_documento_pdf(
        ws, "fotos", "Fotos",
        [{"titulo": "PNG",
          "imagem": {"arquivo": "imagens/foto.png",
                     "legenda": "Foto PNG"}},
         {"titulo": "JPEG",
          "imagem": {"arquivo": "imagens/foto.jpg",
                     "legenda": "Foto JPEG"}}])
    _, pdf = _arquivo(ws, r, "fotos.pdf")
    _validar_pdf(pdf)
    assert pdf.count(b"/Subtype /Image") == 2
    assert b"/Width 2 /Height 2" in pdf
    # JPEG embutido byte a byte (DCTDecode direto).
    assert _stream_do_filtro(pdf, b"DCTDecode") == jpeg
    # PNG RGBA decodificado e composto sobre branco:
    # (255,0,0,255)->vermelho; (0,255,0,128)->(127,255,127);
    # (0,0,255,255)->azul; (10,20,30,0)->branco.
    pixels = zlib.decompress(_stream_do_filtro(pdf, b"FlateDecode"))
    assert pixels == bytes([255, 0, 0, 127, 255, 127,
                            0, 0, 255, 255, 255, 255])
    texto = _texto_dos_streams(pdf)
    assert "Foto PNG" in texto and "Foto JPEG" in texto
    assert b"/Im1 Do" in pdf and b"/Im2 Do" in pdf


def _filtrar_linha(linha, anterior, bpp, filtro):
    saida = bytearray()
    for i, valor in enumerate(linha):
        a = linha[i - bpp] if i >= bpp else 0
        b = anterior[i] if anterior else 0
        c = anterior[i - bpp] if anterior and i >= bpp else 0
        if filtro == 0:
            pred = 0
        elif filtro == 1:
            pred = a
        elif filtro == 2:
            pred = b
        elif filtro == 3:
            pred = (a + b) // 2
        else:
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
        saida.append((valor - pred) & 0xFF)
    return bytes([filtro]) + bytes(saida)


def test_pdf_png_todos_os_filtros_e_cinza(ws):
    linhas = [bytes([10, 20, 30, 40, 50, 60, 70, 80, 90]),
              bytes([15, 25, 35, 90, 80, 70, 60, 50, 40]),
              bytes([200, 10, 10, 10, 200, 10, 10, 10, 200]),
              bytes([1, 2, 3, 4, 5, 6, 7, 8, 9]),
              bytes([255, 254, 253, 252, 251, 250, 249, 248, 247])]
    bruto = b""
    anterior = None
    for filtro, linha in enumerate(linhas):     # filtros 0,1,2,3,4
        bruto += _filtrar_linha(linha, anterior, 3, filtro)
        anterior = linha
    _gravar_imagem(ws, "rgb.png", _png_scanlines(3, 5, 2, bruto))
    _gravar_imagem(ws, "cinza.png",
                   _png(3, 1, 0, [bytes([0, 128, 255])]))
    r = docs.gerar_documento_pdf(
        ws, "filtros", "Filtros",
        [{"titulo": "RGB", "imagem": {"arquivo": "rgb.png"}},
         {"titulo": "Cinza", "imagem": {"arquivo": "cinza.png"}}])
    _, pdf = _arquivo(ws, r, "filtros.pdf")
    _validar_pdf(pdf)
    assert b"/DeviceRGB" in pdf and b"/DeviceGray" in pdf
    # Os dois streams Flate: RGB reconstruído e cinza direto.
    achados = []
    for m in re.finditer(rb"/Filter /FlateDecode /Length (\d+) >>\nstream\n",
                         pdf):
        inicio = m.end()
        achados.append(zlib.decompress(
            pdf[inicio:inicio + int(m.group(1))]))
    assert b"".join(linhas) in achados
    assert bytes([0, 128, 255]) in achados


def test_pdf_png_paleta_e_entrelacado_recusados_sem_gravar(ws):
    paleta = _png(1, 1, 3, [b"\x00"],
                  extras=[(b"PLTE", bytes([255, 0, 0]))])
    _gravar_imagem(ws, "paleta.png", paleta)
    with pytest.raises(docs.DocumentoErro, match="paleta"):
        docs.gerar_documento_pdf(
            ws, "x", "X",
            [{"titulo": "A", "imagem": {"arquivo": "paleta.png"}}])
    # O mesmo PNG é aceito no HTML/Markdown (só o PDF recusa).
    r = docs.gerar_documento(
        ws, "paleta", "Paleta",
        [{"titulo": "A", "imagem": {"arquivo": "paleta.png"}}])
    assert "data:image/png;base64," in \
        docs.preview_html(ws, r["preview_arquivo"])

    entrelacado = _png(1, 1, 2, [bytes([1, 2, 3])], entrelace=1)
    _gravar_imagem(ws, "entrelacado.png", entrelacado)
    with pytest.raises(docs.DocumentoErro, match="entrelaçado"):
        docs.gerar_documento_pdf(
            ws, "y", "Y",
            [{"titulo": "A", "imagem": {"arquivo": "entrelacado.png"}}])
    assert not (ws / "documentos" / "x.pdf").exists()
    assert not (ws / "documentos" / "y.pdf").exists()


def test_pdf_sobrescrever_alheio_recusado_e_flag(ws):
    pasta = ws / "documentos"
    pasta.mkdir(parents=True)
    (pasta / "doc.pdf").write_bytes(b"%PDF-1.7 arquivo de outra pessoa")
    with pytest.raises(docs.DocumentoErro, match="alheio"):
        docs.gerar_documento_pdf(ws, "doc", "Doc", [{"titulo": "A"}],
                                 sobrescrever=True)
    assert (pasta / "doc.pdf").read_bytes() == \
        b"%PDF-1.7 arquivo de outra pessoa"
    assert not (pasta / "doc.html").exists()    # nada pela metade

    docs.gerar_documento_pdf(ws, "meu", "Um", [{"titulo": "A"}])
    with pytest.raises(docs.DocumentoErro, match="sobrescrever=True"):
        docs.gerar_documento_pdf(ws, "meu", "Dois", [{"titulo": "B"}])
    r = docs.gerar_documento_pdf(ws, "meu", "Dois", [{"titulo": "B"}],
                                 sobrescrever=True)
    _, pdf = _arquivo(ws, r, "meu.pdf")
    assert "Dois" in _texto_dos_streams(pdf)
    # Marcador do PDF protege mesmo sem o preview em disco.
    (pasta / "meu.html").unlink()
    (pasta / "meu.md").unlink()
    with pytest.raises(docs.DocumentoErro, match="sobrescrever=True"):
        docs.gerar_documento_pdf(ws, "meu", "Três", [{"titulo": "C"}])


# ------------------------------------------- imagem: confinamento etc.
def test_imagem_fora_do_workspace_e_symlink_recusados(ws, tmp_path):
    _png_rgba(ws)
    fora = tmp_path / "fora.png"
    fora.write_bytes(_png(1, 1, 2, [bytes([1, 2, 3])]))
    for arquivo in ("../fora.png", "imagens/../../fora.png",
                    "/etc/passwd", "C:\\fora.png", "./imagens/foto.png",
                    "imagens//foto.png"):
        with pytest.raises(docs.DocumentoErro):
            docs.gerar_documento(
                ws, "x", "X",
                [{"titulo": "A", "imagem": {"arquivo": arquivo}}])
    with pytest.raises(docs.DocumentoErro, match="não encontrado"):
        docs.gerar_documento(
            ws, "x", "X",
            [{"titulo": "A", "imagem": {"arquivo": "sumiu.png"}}])
    if os.name != "nt":
        (ws / "atalho.png").symlink_to(fora)
        with pytest.raises(docs.DocumentoErro, match="symlink"):
            docs.gerar_documento(
                ws, "x", "X",
                [{"titulo": "A", "imagem": {"arquivo": "atalho.png"}}])
        (ws / "pasta-atalho").symlink_to(tmp_path,
                                         target_is_directory=True)
        with pytest.raises(docs.DocumentoErro, match="symlink"):
            docs.gerar_documento(
                ws, "x", "X",
                [{"titulo": "A",
                  "imagem": {"arquivo": "pasta-atalho/fora.png"}}])


def test_imagem_assinatura_e_limites(ws):
    _gravar_imagem(ws, "falso.png", b"GIF89a" + b"\x00" * 50)
    with pytest.raises(docs.DocumentoErro, match="PNG ou JPEG"):
        docs.gerar_documento(
            ws, "x", "X",
            [{"titulo": "A", "imagem": {"arquivo": "falso.png"}}])
    corrompido = bytearray(_png(1, 1, 2, [bytes([1, 2, 3])]))
    corrompido[-20] ^= 0xFF                     # quebra CRC/dados
    _gravar_imagem(ws, "corrompido.png", bytes(corrompido))
    with pytest.raises(docs.DocumentoErro, match="PNG"):
        docs.gerar_documento(
            ws, "x", "X",
            [{"titulo": "A", "imagem": {"arquivo": "corrompido.png"}}])
    gigante = _png(docs.MAX_IMAGEM_DIMENSAO + 1, 1, 2, [b"\x00" * 3])
    _gravar_imagem(ws, "gigante.png", gigante)
    with pytest.raises(docs.DocumentoErro, match="dimensões"):
        docs.gerar_documento(
            ws, "x", "X",
            [{"titulo": "A", "imagem": {"arquivo": "gigante.png"}}])
    _gravar_imagem(ws, "pesada.png",
                   b"\x00" * (docs.MAX_IMAGEM_BYTES + 1))
    with pytest.raises(docs.DocumentoErro, match="limite"):
        docs.gerar_documento(
            ws, "x", "X",
            [{"titulo": "A", "imagem": {"arquivo": "pesada.png"}}])


def test_tabela_limites_e_forma(ws):
    with pytest.raises(docs.DocumentoErro, match="colunas"):
        docs.gerar_documento(
            ws, "x", "X",
            [{"titulo": "A",
              "tabela": {"colunas": ["C"] * (docs.MAX_TABELA_COLUNAS + 1),
                         "linhas": []}}])
    with pytest.raises(docs.DocumentoErro, match="células"):
        docs.gerar_documento(
            ws, "x", "X",
            [{"titulo": "A",
              "tabela": {"colunas": ["A", "B"], "linhas": [["só uma"]]}}])
    with pytest.raises(docs.DocumentoErro, match="linhas"):
        docs.gerar_documento(
            ws, "x", "X",
            [{"titulo": "A",
              "tabela": {"colunas": ["A"],
                         "linhas": [[1]] * (docs.MAX_TABELA_LINHAS + 1)}}])
    with pytest.raises(docs.DocumentoErro, match="tabela"):
        docs.gerar_documento(ws, "x", "X",
                             [{"titulo": "A", "tabela": [["A"]]}])
    with pytest.raises(docs.DocumentoErro, match="colunas"):
        docs.gerar_documento(
            ws, "x", "X",
            [{"titulo": "A",
              "tabela": {"colunas": ["C" * 81], "linhas": []}}])


# ------------------------------------- tabela/imagem nos outros formatos
def _secoes_ricas(ws):
    _png_rgba(ws)
    return [{"titulo": "Dados", "paragrafos": ["Intro."],
             "tabela": {"colunas": ["Produto", "Qtd"],
                        "linhas": [["Mouse | sem fio", 3], [XSS, 0]]},
             "imagem": {"arquivo": "imagens/foto.png",
                        "legenda": "Foto <b>legenda</b>"}}]


def test_tabela_imagem_html_markdown_e_apresentacao(ws):
    secoes = _secoes_ricas(ws)
    r = docs.gerar_documento(ws, "rico", "Rico", secoes)
    html = docs.preview_html(ws, r["preview_arquivo"])
    assert '<table class="tabela-documento">' in html
    assert "<th>Produto</th>" in html and "<td>3</td>" in html
    assert "<script>alert" not in html and "&lt;script&gt;" in html
    assert "data:image/png;base64," in html
    assert 'width="2" height="2"' in html
    assert "Foto &lt;b&gt;legenda&lt;/b&gt;" in html
    assert "http://" not in html and "https://" not in html

    md = (ws / "documentos" / "rico.md").read_text(encoding="utf-8")
    assert "| Produto | Qtd |" in md
    assert "| --- | --- |" in md
    assert r"| Mouse \| sem fio | 3 |" in md
    assert "![Foto <b>legenda</b>](<../imagens/foto.png>)" in md

    r = docs.gerar_apresentacao(ws, "deck", "Deck", secoes)
    html = docs.preview_html(ws, r["preview_arquivo"])
    assert '<table class="tabela-documento">' in html
    assert "data:image/png;base64," in html


def test_docx_tabela_e_imagem_xml_valido(ws):
    png = _png_rgba(ws)
    jpeg = _jpeg_2x2()
    _gravar_imagem(ws, "imagens/foto.jpg", jpeg)
    secoes = _secoes_ricas(ws) + [
        {"titulo": "JPEG",
         "imagem": {"arquivo": "imagens/foto.jpg", "legenda": "Foto JPEG"}}]
    r = docs.gerar_documento_docx(ws, "rico", "Rico", secoes)
    caminho, _ = _arquivo(ws, r, "rico.docx")
    with zipfile.ZipFile(caminho) as zf:
        assert zf.testzip() is None
        partes = {nome: zf.read(nome) for nome in zf.namelist()}
    for nome, dados in partes.items():
        if nome.endswith((".xml", ".rels")):
            ET.fromstring(dados)                # XML bem-formado
    documento = ET.fromstring(partes["word/document.xml"])

    tabelas = documento.findall(".//w:tbl", NS)
    assert len(tabelas) == 1
    linhas = [["".join(t.text or "" for t in celula.findall(".//w:t", NS))
               for celula in linha.findall("w:tc", NS)]
              for linha in tabelas[0].findall("w:tr", NS)]
    assert linhas == [["Produto", "Qtd"],
                      ["Mouse | sem fio", "3"],
                      [XSS, "0"]]
    assert tabelas[0].find(".//w:tblHeader", NS) is not None
    assert b"<script>alert" not in partes["word/document.xml"]

    # Imagens: blip -> rel -> parte media, com content type certo.
    rels = ET.fromstring(partes["word/_rels/document.xml.rels"])
    alvos = {rel.get("Id"): rel.get("Target")
             for rel in rels.findall("rel:Relationship", NS)}
    tipos = ET.fromstring(partes["[Content_Types].xml"])
    overrides = {o.get("PartName").lstrip("/"): o.get("ContentType")
                 for o in tipos.findall("ct:Override", NS)}
    blips = documento.findall(".//a:blip", NS)
    assert len(blips) == 2
    midias = []
    for blip in blips:
        rid = blip.get(f"{{{NS['r']}}}embed")
        parte = "word/" + alvos[rid]
        midias.append((parte, partes[parte], overrides[parte]))
    assert midias == [("word/media/image1.png", png, "image/png"),
                      ("word/media/image2.jpg", jpeg, "image/jpeg")]
    textos = [t.text for t in documento.findall(".//w:t", NS)]
    assert "Foto <b>legenda</b>" in textos and "Foto JPEG" in textos


def test_pptx_recusa_tabela_imagem_explicitamente(ws):
    secoes = _secoes_ricas(ws)
    with pytest.raises(docs.DocumentoErro, match="pptx.*tabela/imagem"):
        docs.gerar_apresentacao_pptx(ws, "deck", "Deck", secoes)
    assert not (ws / "documentos" / "deck.pptx").exists()
    assert not (ws / "documentos" / "deck.html").exists()
    # Sem rico, o PPTX continua gerando normalmente.
    r = docs.gerar_apresentacao_pptx(ws, "deck", "Deck",
                                     [{"titulo": "Um", "itens": ["a"]}])
    assert r["arquivos"][-1]["nome"] == "deck.pptx"


def test_sem_rico_bloco_e_html_sem_mudanca(ws):
    blocos = docs._normalizar_blocos(
        [{"titulo": "A", "paragrafos": ["oi"], "itens": ["x"]}],
        "secoes", docs.MAX_SECOES, ws)
    assert blocos == [{"titulo": "A", "paragrafos": ["oi"],
                       "itens": ["x"]}]
    r = docs.gerar_documento(ws, "simples", "Simples",
                             [{"titulo": "A", "paragrafos": ["oi"]}])
    html = docs.preview_html(ws, r["preview_arquivo"])
    assert "tabela-documento" not in html
    assert "data:image" not in html
    md = (ws / "documentos" / "simples.md").read_text(encoding="utf-8")
    assert "|" not in md and "![" not in md
