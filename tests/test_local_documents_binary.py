# -*- coding: utf-8 -*-
"""Binários Office reais (tasks/local_documents.py): .pptx/.xlsx/.docx
OOXML gerados só com a stdlib (ZIP+XML), sempre com preview HTML.

Valida a estrutura do pacote (ZIP, XML de todas as partes, content
types, rels apontando para partes existentes, marcador), o conteúdo
(texto/células/slides), a leitura de volta com tasks.file_reader, o
escape, os limites e a colisão/sobrescrita — sem dependência externa.
"""
import hashlib
import posixpath
import zipfile
from xml.etree import ElementTree as ET

import pytest

from tasks import file_reader
from tasks import local_documents as docs

XSS = '<script>alert("xss")</script><img src=x onerror=alert(1)>'
NS = {
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/"
         "relationships",
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "xl": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
}


@pytest.fixture()
def ws(tmp_path):
    return tmp_path / "workspace"


def _arquivo(ws, resultado, nome):
    entrada = next(a for a in resultado["arquivos"] if a["nome"] == nome)
    caminho = ws / entrada["caminho"]
    assert caminho.is_file()
    dados = caminho.read_bytes()
    assert entrada["bytes"] == len(dados)
    assert entrada["sha256"] == hashlib.sha256(dados).hexdigest()
    return caminho


def _pacote(caminho):
    """Abre o OOXML e valida ZIP + XML + content types + rels."""
    with zipfile.ZipFile(caminho) as zf:
        assert zf.testzip() is None
        partes = {nome: zf.read(nome) for nome in zf.namelist()}
    assert "[Content_Types].xml" in partes
    assert "_rels/.rels" in partes
    # Todo XML do pacote é bem-formado.
    raizes = {nome: ET.fromstring(dados) for nome, dados in partes.items()
              if nome.endswith((".xml", ".rels"))}
    # Content types: defaults rels/xml + override de cada parte real.
    tipos = raizes["[Content_Types].xml"]
    defaults = {d.get("Extension") for d in tipos.findall("ct:Default", NS)}
    assert {"rels", "xml"} <= defaults
    overrides = {o.get("PartName").lstrip("/"): o.get("ContentType")
                 for o in tipos.findall("ct:Override", NS)}
    for nome in partes:
        if nome != "[Content_Types].xml" and not nome.endswith(".rels"):
            assert nome in overrides, f"sem content type: {nome}"
    # Rels: ids únicos por arquivo e alvos internos existentes.
    for nome, raiz in raizes.items():
        if not nome.endswith(".rels"):
            continue
        base = posixpath.dirname(posixpath.dirname(nome))
        ids = [rel.get("Id") for rel in raiz.findall("rel:Relationship", NS)]
        assert len(ids) == len(set(ids)), f"ids duplicados em {nome}"
        for rel in raiz.findall("rel:Relationship", NS):
            if rel.get("TargetMode") == "External":
                continue
            alvo = posixpath.normpath(
                posixpath.join(base, rel.get("Target")))
            assert alvo in partes, f"{nome}: alvo inexistente {alvo}"
    return partes, raizes, overrides


def _textos(raiz, tag):
    return [n.text for n in raiz.iter(f"{{{NS[tag.split(':')[0]]}}}"
                                     f"{tag.split(':')[1]}")]


def _preview_ok(ws, resultado, trecho):
    html = docs.preview_html(ws, resultado["preview_arquivo"])
    assert html is not None and trecho in html
    assert resultado["preview_arquivo"].endswith(".html")


# ------------------------------------------------------------------ PPTX
def test_pptx_estrutura_slides_e_preview(ws):
    r = docs.gerar_apresentacao_pptx(
        ws, "vendas-2026", "Vendas 2026",
        [{"titulo": "Resumo", "texto": "Intro.",
          "itens": ["Cresceu 10%", "Meta batida"]},
         {"titulo": "Próximos passos",
          "paragrafos": ["Contratar 2 pessoas."]}],
        subtitulo="Reunião de janeiro")
    assert r["ok"] and r["tipo"] == "apresentacao"
    assert r["formato"] == "pptx+html" and r["slides"] == 3
    assert [a["nome"] for a in r["arquivos"]] == \
        ["vendas-2026.html", "vendas-2026.pptx"]
    _preview_ok(ws, r, "Vendas 2026")

    caminho = _arquivo(ws, r, "vendas-2026.pptx")
    partes, raizes, overrides = _pacote(caminho)
    assert overrides["ppt/presentation.xml"].endswith(
        "presentationml.presentation.main+xml")
    for parte in ("ppt/slideMasters/slideMaster1.xml",
                  "ppt/slideLayouts/slideLayout1.xml",
                  "ppt/theme/theme1.xml", "docProps/core.xml"):
        assert parte in partes
    slides = sorted(n for n in partes
                    if n.startswith("ppt/slides/slide")
                    and n.endswith(".xml"))
    assert slides == [f"ppt/slides/slide{i}.xml" for i in (1, 2, 3)]
    # Capa + conteúdo, texto na ordem, bullets reais.
    assert _textos(raizes[slides[0]], "a:t") == \
        ["Vendas 2026", "Reunião de janeiro"]
    assert _textos(raizes[slides[1]], "a:t") == \
        ["Resumo", "Intro.", "Cresceu 10%", "Meta batida"]
    assert raizes[slides[1]].findall(".//a:buChar", NS)
    pres = raizes["ppt/presentation.xml"]
    tamanho = pres.find("p:sldSz", NS)
    assert (tamanho.get("cx"), tamanho.get("cy")) == \
        ("12192000", "6858000")                     # 16:9
    assert len(pres.findall(".//p:sldId", NS)) == 3
    # Marcador da Myra nas propriedades do documento.
    assert b"myra-documento:tipo=apresentacao" in partes["docProps/core.xml"]
    # Leitura de volta com o leitor da própria Myra.
    lido = file_reader.read_file(caminho)
    assert lido["status"] == "ok" and lido["metadados"]["slides"] == 3
    assert "Cresceu 10%" in lido["texto"]
    assert "Contratar 2 pessoas." in lido["texto"]


def test_pptx_escapa_texto_e_remove_controles(ws):
    r = docs.gerar_apresentacao_pptx(
        ws, "xss", XSS, [{"titulo": XSS, "itens": [XSS, "a\x01b"]}])
    caminho = _arquivo(ws, r, "xss.pptx")
    partes, raizes, _ = _pacote(caminho)   # XML continua bem-formado
    bruto = partes["ppt/slides/slide2.xml"]
    assert b"<script>alert" not in bruto and b"&lt;script&gt;" in bruto
    assert XSS in _textos(raizes["ppt/slides/slide2.xml"], "a:t")
    assert "ab" in _textos(raizes["ppt/slides/slide2.xml"], "a:t")


# ------------------------------------------------------------------ XLSX
def test_xlsx_estrutura_celulas_e_preview(ws):
    r = docs.gerar_planilha_xlsx(
        ws, "estoque", "Estoque 2026",
        ["Produto", "Quantidade", "Preço"],
        [["Teclado", 3, 199.9], ["Mouse", 0, -5], ["Monitor", None, 899]])
    assert r["tipo"] == "planilha" and r["formato"] == "xlsx+html"
    assert r["linhas"] == 3 and r["colunas"] == 3
    assert r["aba"] == "Estoque 2026"
    assert [a["nome"] for a in r["arquivos"]] == \
        ["estoque.csv", "estoque.html", "estoque.xlsx"]
    _preview_ok(ws, r, "Teclado")

    caminho = _arquivo(ws, r, "estoque.xlsx")
    partes, raizes, overrides = _pacote(caminho)
    assert overrides["xl/workbook.xml"].endswith(
        "spreadsheetml.sheet.main+xml")
    assert b"myra-documento:tipo=planilha" in partes["docProps/core.xml"]

    folha = raizes["xl/worksheets/sheet1.xml"]
    celulas = {c.get("r"): c for c in folha.findall(".//xl:c", NS)}
    # Cabeçalho e texto: inlineStr; número: célula numérica sem t.
    assert celulas["A1"].get("t") == "inlineStr"
    assert _textos(celulas["A1"], "xl:t") == ["Produto"]
    assert celulas["B2"].get("t") is None
    assert celulas["B2"].find("xl:v", NS).text == "3"
    assert celulas["C2"].find("xl:v", NS).text == "199.9"
    assert celulas["C3"].find("xl:v", NS).text == "-5"
    assert "B4" not in celulas                    # vazio omitido
    assert celulas["A1"].get("s") == "1"          # estilo do cabeçalho
    assert folha.find(".//xl:pane", NS).get("state") == "frozen"
    assert folha.find("xl:autoFilter", NS).get("ref") == "A1:C4"
    aba = raizes["xl/workbook.xml"].find(".//xl:sheet", NS)
    assert aba.get("name") == "Estoque 2026"

    lido = file_reader.read_file(caminho)
    assert lido["status"] == "ok"
    assert lido["tabelas"][0]["linhas"] == [
        ["Produto", "Quantidade", "Preço"],
        ["Teclado", "3", "199.9"],
        ["Mouse", "0", "-5"],
        ["Monitor", "", "899"]]


def test_xlsx_texto_nunca_vira_formula_e_aba_sanitizada(ws):
    titulo = "Vendas/2026: [geral] *muito* longa mesmo aqui?"
    r = docs.gerar_planilha_xlsx(
        ws, "perigosa", titulo, ["Nome", "Valor"],
        [["=SOMA(A1:A9)", "+2+2"], [XSS, True]])
    caminho = _arquivo(ws, r, "perigosa.xlsx")
    partes, raizes, _ = _pacote(caminho)
    folha = raizes["xl/worksheets/sheet1.xml"]
    assert folha.findall(".//xl:f", NS) == []     # nenhuma fórmula
    textos = _textos(folha, "xl:t")
    assert "=SOMA(A1:A9)" in textos and "+2+2" in textos
    assert XSS in textos and "sim" in textos      # bool vira sim/não
    assert b"<script>alert" not in partes["xl/worksheets/sheet1.xml"]
    aba = raizes["xl/workbook.xml"].find(".//xl:sheet", NS).get("name")
    assert len(aba) <= 31
    assert not set(aba) & set("[]:*?/\\")
    assert r["aba"] == aba


def test_xlsx_recusa_numero_nao_finito_sem_gravar(ws):
    for valor in (float("inf"), float("-inf"), float("nan"),
                  10 ** 400):
        with pytest.raises(docs.DocumentoErro, match="finito"):
            docs.gerar_planilha_xlsx(ws, "x", "X", ["A"], [[valor]])
    assert not (ws / "documentos").exists() or \
        list((ws / "documentos").iterdir()) == []


# ------------------------------------------------------------------ DOCX
def test_docx_estrutura_estilos_e_preview(ws):
    r = docs.gerar_documento_docx(
        ws, "relatorio", "Relatório mensal",
        [{"titulo": "Introdução",
          "paragrafos": ["Texto inicial.", "Linha 1\nLinha 2"]},
         {"titulo": "Tarefas", "itens": ["Revisar", "Publicar"]}])
    assert r["tipo"] == "documento" and r["formato"] == "docx+html"
    assert r["secoes"] == 2
    assert [a["nome"] for a in r["arquivos"]] == \
        ["relatorio.html", "relatorio.md", "relatorio.docx"]
    _preview_ok(ws, r, "Relatório mensal")

    caminho = _arquivo(ws, r, "relatorio.docx")
    partes, raizes, overrides = _pacote(caminho)
    assert overrides["word/document.xml"].endswith(
        "wordprocessingml.document.main+xml")
    assert "word/styles.xml" in partes and "word/numbering.xml" in partes
    assert b"myra-documento:tipo=documento" in partes["docProps/core.xml"]

    paragrafos = []
    for p in raizes["word/document.xml"].findall(".//w:body/w:p", NS):
        estilo = p.find("w:pPr/w:pStyle", NS)
        paragrafos.append((
            estilo.get(f"{{{NS['w']}}}val") if estilo is not None else None,
            "".join(_textos(p, "w:t"))))
    assert paragrafos == [
        ("Title", "Relatório mensal"),
        ("Heading1", "Introdução"),
        (None, "Texto inicial."),
        (None, "Linha 1"),
        (None, "Linha 2"),
        ("Heading1", "Tarefas"),
        ("ListBullet", "Revisar"),
        ("ListBullet", "Publicar"),
    ]
    # Bullet de verdade: numeração definida e ligada ao estilo.
    assert raizes["word/numbering.xml"].find(
        ".//w:numFmt", NS).get(f"{{{NS['w']}}}val") == "bullet"
    lido = file_reader.read_file(caminho)
    assert lido["status"] == "ok"
    for trecho in ("Relatório mensal", "Texto inicial.", "Publicar"):
        assert trecho in lido["texto"]


def test_docx_escapa_texto(ws):
    r = docs.gerar_documento_docx(
        ws, "xss-doc", XSS, [{"titulo": XSS, "paragrafos": [XSS]}])
    caminho = _arquivo(ws, r, "xss-doc.docx")
    partes, raizes, _ = _pacote(caminho)
    assert b"<script>alert" not in partes["word/document.xml"]
    assert XSS in _textos(raizes["word/document.xml"], "w:t")


# ---------------------------------------------- colisão e sobrescrita
def test_binario_alheio_bloqueia_sem_gerar_preview(ws):
    pasta = ws / "documentos"
    pasta.mkdir(parents=True)
    (pasta / "deck.pptx").write_bytes(b"arquivo de outra pessoa")
    with pytest.raises(docs.DocumentoErro, match="alheio"):
        docs.gerar_apresentacao_pptx(ws, "deck", "Deck",
                                     [{"titulo": "Um"}],
                                     sobrescrever=True)
    assert (pasta / "deck.pptx").read_bytes() == b"arquivo de outra pessoa"
    assert not (pasta / "deck.html").exists()     # nada pela metade


def test_preview_alheio_bloqueia_sem_gerar_binario(ws):
    pasta = ws / "documentos"
    pasta.mkdir(parents=True)
    (pasta / "rel.html").write_text("<html>meu</html>", encoding="utf-8")
    with pytest.raises(docs.DocumentoErro, match="alheio"):
        docs.gerar_documento_docx(ws, "rel", "Rel", [{"titulo": "A"}],
                                  sobrescrever=True)
    assert not (pasta / "rel.docx").exists()
    assert not (pasta / "rel.md").exists()


def test_sobrescrever_exige_flag_e_regenera_binario(ws):
    docs.gerar_planilha_xlsx(ws, "plan", "Um", ["A"], [[1]])
    with pytest.raises(docs.DocumentoErro, match="sobrescrever=True"):
        docs.gerar_planilha_xlsx(ws, "plan", "Dois", ["A"], [[2]])
    r = docs.gerar_planilha_xlsx(ws, "plan", "Dois", ["A"], [[2]],
                                 sobrescrever=True)
    lido = file_reader.read_file(_arquivo(ws, r, "plan.xlsx"))
    assert lido["tabelas"][0]["linhas"] == [["A"], ["2"]]
    # Mesmo sem o preview em disco, o marcador do binário protege.
    (ws / "documentos" / "plan.html").unlink()
    (ws / "documentos" / "plan.csv").unlink()
    with pytest.raises(docs.DocumentoErro, match="sobrescrever=True"):
        docs.gerar_planilha_xlsx(ws, "plan", "Três", ["A"], [[3]])


def test_nome_binario_vira_slug_e_caminho_e_recusado(ws):
    r = docs.gerar_documento_docx(ws, "Relatório Final.docx", "T",
                                  [{"titulo": "A"}])
    assert r["arquivos"][-1]["caminho"] == \
        "documentos/relatorio-final.docx"
    for nome in ("../fora.pptx", "a/b.xlsx", "/absoluto.docx"):
        with pytest.raises(docs.DocumentoErro):
            docs.gerar_apresentacao_pptx(ws, nome, "T", [{"titulo": "A"}])


# ------------------------------------------------------- listagem/limites
def test_listar_e_capacidades_incluem_binarios(ws):
    docs.gerar_apresentacao_pptx(ws, "deck", "Deck", [{"titulo": "Um"}])
    docs.gerar_planilha_xlsx(ws, "plan", "Plan", ["A"], [[1]])
    docs.gerar_documento_docx(ws, "doc", "Doc", [{"titulo": "A"}])
    (ws / "documentos" / "alheio.docx").write_bytes(b"nao e da myra")
    itens = {i["nome"]: i["tipo"] for i in docs.listar_documentos(ws)}
    assert itens == {
        "deck.html": "apresentacao", "deck.pptx": "apresentacao",
        "plan.csv": "planilha", "plan.html": "planilha",
        "plan.xlsx": "planilha",
        "doc.html": "documento", "doc.md": "documento",
        "doc.docx": "documento",
    }
    cap = docs.capacidades()
    assert set(cap["binarios"]) == {"apresentacao", "planilha", "documento"}
    assert "PDF binário" not in cap["nao_gera"]
    assert cap["rede"] is False


def test_limites_valem_para_binarios(ws):
    with pytest.raises(docs.DocumentoErro, match="slides"):
        docs.gerar_apresentacao_pptx(
            ws, "x", "T", [{"titulo": "S"}] * (docs.MAX_SLIDES + 1))
    with pytest.raises(docs.DocumentoErro, match="linhas"):
        docs.gerar_planilha_xlsx(ws, "x", "T", ["A"],
                                 [[1]] * (docs.MAX_LINHAS + 1))
    with pytest.raises(docs.DocumentoErro, match="secoes"):
        docs.gerar_documento_docx(
            ws, "x", "T", [{"titulo": "S"}] * (docs.MAX_SECOES + 1))
    with pytest.raises(docs.DocumentoErro, match="ao menos um"):
        docs.gerar_apresentacao_pptx(ws, "x", "T", [])
    assert not (ws / "documentos").exists() or \
        list((ws / "documentos").iterdir()) == []
