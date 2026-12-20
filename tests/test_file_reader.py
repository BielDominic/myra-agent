# -*- coding: utf-8 -*-
"""Leitura real de arquivos: PDF/DOCX/PPTX/XLSX/CSV/texto/imagem/áudio,
resumo, perguntas com fontes, limites e degradação honesta."""
import base64
import io
import json
import os
import tempfile
import unittest
import wave
import zipfile
import zlib
from pathlib import Path
from unittest import mock

from tasks import file_reader as fr
from tasks import identity, new_features


def make_pdf(pages_text):
    """PDF mínimo válido, uma página por texto, stream FlateDecode."""
    objects = []
    kids = []
    page_ids = []
    next_id = 3
    contents = []
    for text in pages_text:
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
        compressed = zlib.compress(stream)
        contents.append((next_id, compressed))
        page_ids.append(next_id + 1)
        kids.append(f"{next_id + 1} 0 R")
        next_id += 2
    font_id = next_id
    out = [b"%PDF-1.4\n"]
    offsets = {}

    def add(num, body):
        offsets[num] = sum(len(chunk) for chunk in out)
        out.append(f"{num} 0 obj\n".encode() + body + b"\nendobj\n")

    add(1, b"<< /Type /Catalog /Pages 2 0 R >>")
    add(2, f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode())
    for (content_id, compressed), page_id in zip(contents, page_ids):
        add(content_id, b"<< /Length " + str(len(compressed)).encode() +
            b" /Filter /FlateDecode >>\nstream\n" + compressed + b"\nendstream")
        add(page_id, f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                     f"/Contents {content_id} 0 R "
                     f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>".encode())
    add(font_id, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    xref_pos = sum(len(chunk) for chunk in out)
    total = font_id + 1
    xref = [f"xref\n0 {total}\n".encode(), b"0000000000 65535 f \n"]
    for num in range(1, total):
        xref.append(f"{offsets[num]:010d} 00000 n \n".encode())
    out.extend(xref)
    out.append(f"trailer\n<< /Size {total} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
    return b"".join(out)


def make_docx(path):
    document = """<?xml version="1.0"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:body>
<w:p><w:r><w:t>Contrato de aluguel em Dublin</w:t></w:r></w:p>
<w:p><w:r><w:t>O prazo do contrato é de doze meses.</w:t></w:r></w:p>
<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Item</w:t></w:r></w:p></w:tc>
<w:tc><w:p><w:r><w:t>Valor</w:t></w:r></w:p></w:tc></w:tr>
<w:tr><w:tc><w:p><w:r><w:t>Aluguel</w:t></w:r></w:p></w:tc>
<w:tc><w:p><w:r><w:t>1500</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
</w:body></w:document>"""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", document)


def make_pptx(path):
    slide = """<?xml version="1.0"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
 xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
<p:cSld><p:spTree><p:sp><p:txBody>
<a:p><a:r><a:t>Resultados do trimestre</a:t></a:r></a:p>
<a:p><a:r><a:t>Receita cresceu vinte por cento.</a:t></a:r></a:p>
</p:txBody></p:sp></p:spTree></p:cSld></p:sld>"""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ppt/slides/slide1.xml", slide)


def make_xlsx(path):
    shared = """<?xml version="1.0"?>
<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<si><t>Produto</t></si><si><t>Preço</t></si><si><t>Café</t></si></sst>"""
    sheet = """<?xml version="1.0"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<sheetData>
<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>
<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>9.5</v></c></row>
</sheetData></worksheet>"""
    workbook = """<?xml version="1.0"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<sheets><sheet name="Vendas" sheetId="1"/></sheets></workbook>"""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("xl/sharedStrings.xml", shared)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/worksheets/sheet1.xml", sheet)


class FileReaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, name, data):
        path = self.root / name
        if isinstance(data, bytes):
            path.write_bytes(data)
        else:
            path.write_text(data, encoding="utf-8")
        return path

    def test_pdf_texto_por_pagina_e_tabela_provavel(self):
        path = self.write("doc.pdf", make_pdf([
            "Contrato de aluguel em Dublin com prazo de doze meses.",
            "Item    Valor\nAluguel    1500\nDeposito    1500"]))
        result = fr.read_file(path)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["metadados"]["paginas"], 2)
        self.assertIn("doze meses", result["texto"])
        self.assertEqual([s["fonte"] for s in result["segmentos"]], ["p. 1", "p. 2"])
        answer = fr.ask(result["segmentos"], "qual o prazo do contrato?")
        self.assertEqual(answer["fontes"], ["p. 1"])
        self.assertIn("[p. 1]", answer["resposta"])

    def test_pdf_escaneado_sem_ocr_avisa_como_instalar(self):
        path = self.write("scan.pdf", make_pdf([""]))
        with mock.patch.object(fr, "_ocr_pdf_pages", return_value=None):
            result = fr.read_file(path)
        self.assertEqual(result["status"], "sem_texto")
        self.assertTrue(any("rapidocr" in a for a in result["avisos"]))

    def test_docx_paragrafos_e_tabela(self):
        path = self.root / "contrato.docx"
        make_docx(path)
        result = fr.read_file(path)
        self.assertIn("doze meses", result["texto"])
        self.assertEqual(result["tabelas"][0]["linhas"][1], ["Aluguel", "1500"])

    def test_pptx_slide(self):
        path = self.root / "deck.pptx"
        make_pptx(path)
        result = fr.read_file(path)
        self.assertEqual(result["segmentos"][0]["fonte"], "slide 1")
        self.assertIn("vinte por cento", result["texto"])

    def test_xlsx_planilha_nomeada(self):
        path = self.root / "vendas.xlsx"
        make_xlsx(path)
        result = fr.read_file(path)
        self.assertIn("Café | 9.5", result["texto"])
        self.assertTrue(result["segmentos"][0]["fonte"].startswith("Vendas"))

    def test_csv_json_codigo_e_cp1252(self):
        csv_path = self.write("dados.csv", "nome;valor\ncafé;10\nchá;5\n")
        result = fr.read_file(csv_path)
        self.assertEqual(result["metadados"]["linhas"], 3)
        self.assertIn("café | 10", result["texto"])

        json_path = self.write("cfg.json", '{"cidade": "Dublin", "ativo": true}')
        result = fr.read_file(json_path)
        self.assertTrue(result["metadados"]["json_valido"])
        self.assertIn("Dublin", result["texto"])

        code_path = self.write("app.py", "def ola():\n    return 'olá'\n")
        self.assertIn("def ola", fr.read_file(code_path)["texto"])

        legacy = self.write("legado.txt", "locação em São Paulo".encode("cp1252"))
        result = fr.read_file(legacy)
        self.assertIn("São Paulo", result["texto"])
        self.assertEqual(result["metadados"]["codificacao"], "cp1252")

    def test_imagem_ocr_e_degradacao_honesta(self):
        from PIL import Image
        path = self.root / "foto.png"
        Image.new("RGB", (40, 20), "white").save(path)
        with mock.patch.object(fr, "_ocr_image", return_value="Texto da placa"):
            with mock.patch.dict(os.environ, {"MYRA_VISION_MODEL": ""}):
                result = fr.read_file(path)
        self.assertIn("Texto da placa", result["texto"])
        self.assertEqual((result["metadados"]["largura"],
                          result["metadados"]["altura"]), (40, 20))
        self.assertTrue(any("MYRA_VISION_MODEL" in a for a in result["avisos"]))
        with mock.patch.object(fr, "_ocr_image", return_value=None):
            with mock.patch.dict(os.environ, {"MYRA_VISION_MODEL": ""}):
                result = fr.read_file(path)
        self.assertEqual(result["status"], "sem_texto")
        self.assertTrue(any("OCR local indisponível" in a for a in result["avisos"]))

    def test_audio_transcricao_e_degradacao_honesta(self):
        path = self.root / "nota.wav"
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(8000)
            wav.writeframes(b"\x00\x00" * 8000)
        with mock.patch.object(fr, "_transcribe_audio",
                               return_value=("lembrar de pagar o aluguel", "mock local")):
            result = fr.read_file(path)
        self.assertIn("pagar o aluguel", result["texto"])
        self.assertEqual(result["metadados"]["duracao_s"], 1.0)
        with mock.patch.object(fr, "_transcribe_audio",
                               return_value=(None, "nenhum transcritor local instalado")):
            result = fr.read_file(path)
        self.assertEqual(result["status"], "sem_texto")
        self.assertTrue(any("requirements-audio" in a for a in result["avisos"]))

    def test_limites_erros_e_paginacao(self):
        big = self.write("grande.txt", "a" * 5000)
        result = fr.read_file(big, offset=4000, limit_chars=500)
        self.assertEqual(len(result["texto"]), 500)
        self.assertTrue(result["truncado"])
        self.assertEqual(result["proximo_offset"], 4500)
        with self.assertRaises(fr.FileReadError):
            fr.read_file(self.root / "nao-existe.pdf")
        exe = self.write("programa.exe", b"MZ")
        with self.assertRaises(fr.FileReadError):
            fr.read_file(exe)
        broken = self.write("quebrado.docx", b"isto nao e zip")
        with self.assertRaises(fr.FileReadError):
            fr.read_file(broken)
        with mock.patch.object(fr, "MAX_BYTES", 10):
            with self.assertRaises(fr.FileReadError):
                fr.read_file(big)

    def test_resumo_e_pergunta_sem_evidencia_e_com_llm(self):
        text = ("O contrato de aluguel em Dublin dura doze meses. "
                "O valor mensal do aluguel é mil e quinhentos euros. "
                "O depósito do contrato equivale a um mês de aluguel. "
                "As chaves são entregues na assinatura do contrato.")
        self.assertIn("contrato", fr.summarize(text).lower())
        segments = fr._segments_from_text(text)
        answer = fr.ask(segments, "qual a cor do carro?")
        self.assertEqual(answer["status"], "sem_evidencia")
        answer = fr.ask(segments, "quanto é o aluguel mensal?",
                        llm=lambda prompt: "1500 euros [trecho 1].")
        self.assertIn("modelo local", answer["metodo"])

    def test_knowledge_search_cobre_pdf_e_docx(self):
        self.write("contrato.pdf", make_pdf(["Locação residencial em Dublin."]))
        make_docx(self.root / "acordo.docx")
        results = new_features.knowledge_search("locacao dublin", self.root)
        self.assertEqual(results[0]["fonte"], "contrato.pdf")
        self.assertEqual(results[0]["segmento"], "p. 1")
        results = new_features.knowledge_search("prazo doze meses", self.root)
        self.assertEqual(results[0]["fonte"], "acordo.docx")

    def test_capacidade_registrada_e_boas_vindas(self):
        ids = [c["id"] for c in identity.CAPABILITY_REGISTRY]
        self.assertIn("file-reading", ids)
        for lang in ("pt-BR", "en"):
            welcome = identity.welcome_markdown(lang)
            self.assertIn("file-reading", welcome)


class FileRoutesTests(unittest.TestCase):
    """Rotas /files/* e /read_file multi-formato via TestClient isolado."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls._env_antigo = {k: os.environ.get(k) for k in
                           ("MYRA_WORKSPACE", "MYRA_DATA_DIR", "MYRA_AUTH_MODE")}
        os.environ["MYRA_WORKSPACE"] = cls.tmp.name
        os.environ["MYRA_DATA_DIR"] = str(Path(cls.tmp.name) / "data")
        os.environ["MYRA_AUTH_MODE"] = "off"
        import agent
        cls.agent = agent
        cls._workspace_antigo = agent.WORKSPACE_DIR
        agent.WORKSPACE_DIR = cls.tmp.name
        from fastapi.testclient import TestClient
        cls.client = TestClient(agent.app)

    @classmethod
    def tearDownClass(cls):
        cls.agent.WORKSPACE_DIR = cls._workspace_antigo
        for key, value in cls._env_antigo.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        cls.tmp.cleanup()

    def test_upload_read_ask_formats(self):
        pdf = make_pdf(["Contrato de aluguel em Dublin, prazo de doze meses."])
        resp = self.client.post("/files/upload", json={
            "filename": "../contrato.pdf",
            "content_base64": base64.b64encode(pdf).decode()})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["caminho"], "uploads/contrato.pdf")
        self.assertIn("doze meses", data["texto"])
        self.assertTrue(data["resumo"])

        resp = self.client.post("/files/ask", json={
            "caminho": "uploads/contrato.pdf",
            "question": "qual o prazo do contrato?", "use_llm": False})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["fontes"], ["p. 1"])

        resp = self.client.post("/read_file", json={"caminho": "uploads/contrato.pdf"})
        self.assertIn("doze meses", resp.json()["result"])

        resp = self.client.get("/files/formats")
        self.assertIn("pdf", resp.json()["documentos"])

        resp = self.client.post("/files/read", json={"caminho": "../fora.txt"})
        self.assertEqual(resp.status_code, 403)
        resp = self.client.post("/files/upload", json={
            "filename": "x.pdf", "content_base64": "!!!invalido!!!"})
        self.assertEqual(resp.status_code, 422)


if __name__ == "__main__":
    unittest.main()
