# -*- coding: utf-8 -*-
"""Documentos locais (tasks/local_documents.py): geração real em disco,
escape XSS, confinamento ao workspace, preview seguro e limites.
Sem rede, só stdlib — os arquivos gerados são lidos de volta e conferidos
(hash, CSV parseado, HTML sem referências externas)."""
import csv
import hashlib
import io
import os

import pytest

from tasks import local_documents as docs

XSS = '<script>alert("xss")</script><img src=x onerror=alert(1)>'


@pytest.fixture()
def ws(tmp_path):
    return tmp_path / "workspace"


def _ler(ws, resultado, indice=0):
    caminho = ws / resultado["arquivos"][indice]["caminho"]
    assert caminho.is_file()
    dados = caminho.read_bytes()
    # Evidência bate com o que está em disco.
    assert resultado["arquivos"][indice]["bytes"] == len(dados)
    assert resultado["arquivos"][indice]["sha256"] == \
        hashlib.sha256(dados).hexdigest()
    return dados.decode("utf-8-sig")


# ----------------------------------------------------------- apresentação
def test_apresentacao_gera_slides_navegaveis(ws):
    r = docs.gerar_apresentacao(
        ws, "vendas-2026", "Vendas 2026",
        [{"titulo": "Resumo", "itens": ["Cresceu 10%", "Meta batida"]},
         {"titulo": "Próximos passos", "texto": "Contratar 2 pessoas."}],
        subtitulo="Reunião de janeiro")
    assert r["ok"] and r["tipo"] == "apresentacao" and r["slides"] == 3
    assert r["preview_arquivo"] == "vendas-2026.html"
    html = _ler(ws, r)
    assert html.count('class="slide"') == 3  # capa + 2
    assert "Vendas 2026" in html and "Reunião de janeiro" in html
    assert "Cresceu 10%" in html and "Contratar 2 pessoas." in html
    # Navegação real: botões, teclado, contador, progresso, impressão.
    for trecho in ('id="anterior"', 'id="proximo"', 'id="contador"',
                   "ArrowRight", "ArrowLeft", "@media print",
                   'name="viewport"'):
        assert trecho in html
    # Preto/branco, sem cor de marca nem recurso externo.
    assert "#fff" in html and "#000" in html
    assert "http://" not in html and "https://" not in html
    assert 'src="' not in html and "<link" not in html


def test_apresentacao_escapa_xss(ws):
    r = docs.gerar_apresentacao(
        ws, "xss", XSS, [{"titulo": XSS, "itens": [XSS], "texto": XSS}],
        subtitulo=XSS)
    html = _ler(ws, r)
    assert "<script>alert" not in html
    assert "onerror=alert(1)>" not in html.replace("&gt;", ">") or \
        "&lt;img" in html
    assert "&lt;script&gt;" in html
    # O único <script> é o de navegação gerado pela Myra.
    assert html.count("<script>") == 1
    assert "Content-Security-Policy" in html
    assert "default-src 'none'" in html


# --------------------------------------------------------------- planilha
def test_planilha_gera_csv_e_html_da_mesma_tabela(ws):
    r = docs.gerar_planilha(
        ws, "estoque", "Estoque",
        ["Produto", "Quantidade", "Preço"],
        [["Teclado", 3, 199.9], ["Mouse; sem fio", 0, -5], ["Monitor", None, 899]])
    assert r["tipo"] == "planilha" and r["linhas"] == 3 and r["colunas"] == 3
    assert [a["nome"] for a in r["arquivos"]] == ["estoque.csv", "estoque.html"]
    assert r["preview_arquivo"] == "estoque.html"

    csv_texto = _ler(ws, r, 0)
    linhas = list(csv.reader(io.StringIO(csv_texto), delimiter=";"))
    assert linhas[0] == ["Produto", "Quantidade", "Preço"]
    assert linhas[1] == ["Teclado", "3", "199.9"]
    assert linhas[2] == ["Mouse; sem fio", "0", "-5"]  # número negativo intacto
    assert linhas[3] == ["Monitor", "", "899"]

    html = _ler(ws, r, 1)
    assert "<table>" in html and "<th>Produto</th>" in html
    assert "Teclado" in html and "Mouse; sem fio" in html
    assert "3 linha(s)" in html and "@media print" in html
    assert "http://" not in html and "https://" not in html


def test_planilha_neutraliza_formula_e_escapa_html(ws):
    r = docs.gerar_planilha(
        ws, "perigosa", XSS, ["Nome", "Valor"],
        [["=SOMA(A1:A9)", "+2+2"], ["@import", XSS]])
    csv_texto = _ler(ws, r, 0)
    assert "'=SOMA(A1:A9)" in csv_texto and "'+2+2" in csv_texto
    assert "'@import" in csv_texto
    html = _ler(ws, r, 1)
    assert "<script>alert" not in html and "&lt;script&gt;" in html


def test_planilha_valida_forma(ws):
    with pytest.raises(docs.DocumentoErro, match="células"):
        docs.gerar_planilha(ws, "x", "X", ["A", "B"], [["só uma"]])
    with pytest.raises(docs.DocumentoErro, match="coluna"):
        docs.gerar_planilha(ws, "x", "X", [], [])
    with pytest.raises(docs.DocumentoErro, match="célula"):
        docs.gerar_planilha(ws, "x", "X", ["A"], [[{"aninhado": 1}]])
    with pytest.raises(docs.DocumentoErro, match="delimitador"):
        docs.gerar_planilha(ws, "x", "X", ["A"], [], delimitador="|")
    assert not (ws / "documentos").exists() or \
        list((ws / "documentos").iterdir()) == []


# -------------------------------------------------------------- documento
def test_documento_html_e_markdown(ws):
    r = docs.gerar_documento(
        ws, "relatorio", "Relatório mensal",
        [{"titulo": "Introdução", "paragrafos": ["Texto inicial."]},
         {"titulo": "Tarefas", "itens": ["Revisar", "Publicar"]}])
    assert r["tipo"] == "documento" and r["secoes"] == 2
    assert [a["nome"] for a in r["arquivos"]] == \
        ["relatorio.html", "relatorio.md"]
    html = _ler(ws, r, 0)
    assert "<h1>Relatório mensal</h1>" in html
    assert 'href="#secao-1"' in html and 'id="secao-2"' in html  # índice
    assert "<li>Revisar</li>" in html
    md = _ler(ws, r, 1)
    assert "# Relatório mensal" in md and "## Introdução" in md
    assert "Texto inicial." in md and "- Publicar" in md


def test_documento_formatos_e_xss(ws):
    r = docs.gerar_documento(ws, "so-md", "Só MD",
                             [{"titulo": "A", "paragrafos": ["oi"]}],
                             formato="md")
    assert [a["nome"] for a in r["arquivos"]] == ["so-md.md"]
    assert r["preview_arquivo"] is None
    r = docs.gerar_documento(ws, "xss-doc", XSS,
                             [{"titulo": XSS, "paragrafos": [XSS]}],
                             formato="html")
    html = _ler(ws, r)
    assert "<script>alert" not in html and "&lt;script&gt;" in html
    with pytest.raises(docs.DocumentoErro, match="formato"):
        docs.gerar_documento(ws, "x", "X", [{"titulo": "A"}], formato="pdf")


# ---------------------------------------------- confinamento e sobrescrita
@pytest.mark.parametrize("nome", ["../fora", "..\\fora", "a/b", "/absoluto",
                                  "", "   ", "...", "///"])
def test_nome_com_caminho_e_recusado(ws, nome):
    with pytest.raises(docs.DocumentoErro):
        docs.gerar_documento(ws, nome, "T", [{"titulo": "A"}],
                             formato="html")


def test_nome_vira_slug_dentro_da_pasta(ws):
    r = docs.gerar_documento(ws, "Relatório de Vendas!.html", "T",
                             [{"titulo": "A"}], formato="html")
    assert r["arquivos"][0]["caminho"] == \
        "documentos/relatorio-de-vendas.html"
    assert (ws / "documentos" / "relatorio-de-vendas.html").is_file()


def test_nao_sobrescreve_sem_flag_nem_arquivo_alheio(ws):
    docs.gerar_documento(ws, "doc", "Um", [{"titulo": "A"}], formato="html")
    with pytest.raises(docs.DocumentoErro, match="sobrescrever=True"):
        docs.gerar_documento(ws, "doc", "Dois", [{"titulo": "B"}],
                             formato="html")
    # Com a flag, regenera o próprio documento.
    r = docs.gerar_documento(ws, "doc", "Dois", [{"titulo": "B"}],
                             formato="html", sobrescrever=True)
    assert "Dois" in _ler(ws, r)

    # Arquivo alheio (sem marcador): nem com a flag.
    alheio = ws / "documentos" / "alheio.html"
    alheio.write_text("<html>meu arquivo</html>", encoding="utf-8")
    with pytest.raises(docs.DocumentoErro, match="alheio"):
        docs.gerar_documento(ws, "alheio", "T", [{"titulo": "A"}],
                             formato="html", sobrescrever=True)
    assert alheio.read_text(encoding="utf-8") == "<html>meu arquivo</html>"

    # CSV alheio sozinho também bloqueia a planilha inteira.
    (ws / "documentos" / "plan.csv").write_text("a;b\n1;2\n",
                                                encoding="utf-8")
    with pytest.raises(docs.DocumentoErro, match="alheio"):
        docs.gerar_planilha(ws, "plan", "P", ["A"], [[1]],
                            sobrescrever=True)
    assert not (ws / "documentos" / "plan.html").exists()


@pytest.mark.skipif(os.name == "nt", reason="symlink exige privilégio no Windows")
def test_symlink_nao_escapa_do_workspace(ws, tmp_path):
    fora = tmp_path / "fora"
    fora.mkdir()
    ws.mkdir(parents=True)
    (ws / "documentos").symlink_to(fora, target_is_directory=True)
    with pytest.raises(docs.DocumentoErro, match="symlink"):
        docs.gerar_documento(ws, "doc", "T", [{"titulo": "A"}],
                             formato="html")
    assert list(fora.iterdir()) == []


# ----------------------------------------------------------------- preview
def test_preview_so_serve_documento_da_myra(ws):
    r = docs.gerar_apresentacao(ws, "deck", "Deck", [{"titulo": "Um"}])
    html = docs.preview_html(ws, r["preview_arquivo"])
    assert html is not None and "Deck" in html

    (ws / "documentos" / "alheio.html").write_text(
        "<script>alert(1)</script>", encoding="utf-8")
    assert docs.preview_html(ws, "alheio.html") is None
    assert docs.preview_html(ws, "../deck.html") is None
    assert docs.preview_html(ws, "documentos/deck.html") is None
    assert docs.preview_html(ws, "inexistente.html") is None
    assert docs.preview_html(ws, "deck.csv") is None
    assert docs.preview_html(ws, None) is None


def test_listar_e_capacidades(ws):
    docs.gerar_apresentacao(ws, "deck", "Deck", [{"titulo": "Um"}])
    docs.gerar_planilha(ws, "plan", "Plan", ["A"], [[1]])
    (ws / "documentos" / "alheio.html").write_text("x", encoding="utf-8")
    itens = docs.listar_documentos(ws)
    assert {i["nome"] for i in itens} == {"deck.html", "plan.csv",
                                          "plan.html"}
    assert {i["tipo"] for i in itens} == {"apresentacao", "planilha"}
    assert all(len(i["sha256"]) == 64 and i["bytes"] > 0 for i in itens)

    cap = docs.capacidades()
    assert cap["rede"] is False and "PDF binário" not in cap["nao_gera"]
    assert set(cap["binarios"]) == {"apresentacao", "planilha", "documento"}
    assert set(cap["formatos"]) == {"apresentacao", "planilha", "documento"}


# ------------------------------------------------------------------ limites
def test_limites_de_tamanho(ws):
    with pytest.raises(docs.DocumentoErro, match="titulo"):
        docs.gerar_documento(ws, "x", "t" * (docs.MAX_TITULO + 1),
                             [{"titulo": "A"}])
    with pytest.raises(docs.DocumentoErro, match="slides"):
        docs.gerar_apresentacao(
            ws, "x", "T", [{"titulo": "S"}] * (docs.MAX_SLIDES + 1))
    with pytest.raises(docs.DocumentoErro, match="linhas"):
        docs.gerar_planilha(ws, "x", "T", ["A"],
                            [[1]] * (docs.MAX_LINHAS + 1))
    with pytest.raises(docs.DocumentoErro, match="ao menos um"):
        docs.gerar_apresentacao(ws, "x", "T", [])
    with pytest.raises(docs.DocumentoErro, match="obrigatório"):
        docs.gerar_documento(ws, "x", "  ", [{"titulo": "A"}])
