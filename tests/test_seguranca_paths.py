# -*- coding: utf-8 -*-
"""Testes severos de contenção de caminhos no workspace (agent.py).

Cobre o bug real encontrado em 2026-10-15: o guard usava
``abspath(destino).startswith(abspath(WORKSPACE_DIR))``, que aceitava prefixos
irmãos — ``../workspace_evil/x`` passava a verificação e permitia ler, escrever,
mover e APAGAR ficheiros fora do workspace. A correção usa
``agent.caminho_no_workspace`` (os.path.commonpath).

Todos os testes correm num WORKSPACE_DIR temporário e sem rede.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import helpers


class PathGuardUnitTestCase(unittest.TestCase):
    """Testes unitários directos do helper de contenção."""

    @classmethod
    def setUpClass(cls):
        cls.agent = helpers.importar_agent()

    def setUp(self):
        self._ctx = helpers.workspace_temporario(self.agent)
        self.ws = self._ctx.__enter__()
        self.addCleanup(lambda: self._ctx.__exit__(None, None, None))

    def test_caminho_dentro_do_workspace(self):
        # Windows: tempfile.mkdtemp() pode devolver 8.3 (ADMINI~1) numa chamada
        # e nome longo (Administrator) noutra. Normalizar ambos antes de comparar.
        destino = Path(self.agent.caminho_no_workspace("sub/a.txt")).resolve()
        ws_resolvido = Path(self.ws).resolve()
        self.assertEqual(destino.parent.parent, ws_resolvido)
        self.assertEqual(destino.name, "a.txt")
        self.assertEqual(destino.parent.name, "sub")

    def test_caminho_vazio_resolve_para_raiz(self):
        # Normalizar ambos: Windows pode devolver 8.3 (ADMINI~1) vs nome longo.
        self.assertEqual(
            Path(self.agent.caminho_no_workspace("")).resolve(),
            Path(self.ws).resolve(),
        )

    def test_traversal_simples_rejeitado(self):
        with self.assertRaises(ValueError):
            self.agent.caminho_no_workspace(os.path.join("..", "fora.txt"))

    def test_prefixo_irmao_rejeitado_regressao(self):
        """Regressão: 'workspace_evil' começa com 'workspace' e passava no guard antigo."""
        irmao = self.ws.parent / f"{self.ws.name}_evil"
        with self.assertRaises(ValueError):
            self.agent.caminho_no_workspace(f"../{irmao.name}/pwn.txt")

    def test_symlink_para_fora_do_workspace_rejeitado(self):
        externo = self.ws.parent / f"{self.ws.name}_externo"
        externo.mkdir()
        link = self.ws / "atalho_externo"
        try:
            link.symlink_to(externo, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlink indisponivel neste ambiente: {exc}")
        with self.assertRaises(ValueError):
            self.agent.caminho_no_workspace("atalho_externo/segredo.txt")

    def test_caminho_absoluto_rejeitado(self):
        alvo = Path(tempfile.gettempdir()) / "myra_pwn_abs.txt"
        with self.assertRaises(ValueError):
            self.agent.caminho_no_workspace(str(alvo))

    def test_leitura_ampla_em_pastas_do_perfil_sem_cadastro(self):
        import shutil
        home = Path(tempfile.mkdtemp(prefix="myra_profile_read_", dir=str(Path.home())))
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        documento = home / "Documents" / "projeto" / "notas.txt"
        documento.parent.mkdir(parents=True)
        documento.write_text("leitura permitida", encoding="utf-8")
        with mock.patch.object(Path, "home", return_value=home):
            resolvido = Path(self.agent.caminho_arquivo_leitura(str(documento))).resolve()
            self.assertEqual(resolvido, documento.resolve())
            self.assertEqual(self.agent.caminho_arquivo_leitura(str(home / "Documents")), str((home / "Documents").resolve()))

    def test_leitura_ampla_bloqueia_credenciais_e_outros_perfis(self):
        import shutil
        home = Path(tempfile.mkdtemp(prefix="myra_profile_guard_", dir=str(Path.home())))
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        with mock.patch.object(Path, "home", return_value=home):
            with self.assertRaises(ValueError):
                self.agent.caminho_arquivo_leitura(str(home / ".ssh" / "id_rsa"))
            with self.assertRaises(ValueError):
                self.agent.caminho_arquivo_leitura(str(home / "Documents" / ".env"))
            with self.assertRaises(ValueError):
                self.agent.caminho_arquivo_leitura(str(home / "Documents" / "private.pem"))
            with self.assertRaises(ValueError):
                self.agent.caminho_arquivo_leitura(str(home.parent / "OtherUser" / "Documents" / "private.txt"))

    def test_leitura_ampla_bloqueia_diretorios_do_sistema_e_unc(self):
        import shutil
        home = Path(tempfile.mkdtemp(prefix="myra_profile_system_", dir=str(Path.home())))
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        with mock.patch.object(Path, "home", return_value=home):
            if os.name == "nt":
                with self.assertRaises(ValueError):
                    self.agent.caminho_arquivo_leitura(r"C:\\Windows\\win.ini")
                for protegido in (r"C:\\hiberfil.sys", r"C:\\pagefile.sys", r"C:\\Documents and Settings\\Administrator\\secret.txt"):
                    with self.subTest(protegido=protegido), self.assertRaises(ValueError):
                        self.agent.caminho_arquivo_leitura(protegido)
                with self.assertRaises(ValueError):
                    self.agent.caminho_arquivo_leitura(r"\\\\server\\share\\secret.txt")

    def test_base_diferente_e_respeitada(self):
        base = self.ws / "code"
        base.mkdir(parents=True, exist_ok=True)
        ok = Path(self.agent.caminho_no_workspace("x.py", str(base))).resolve()
        base_resolvido = Path(base).resolve()
        self.assertEqual(ok.parent, base_resolvido)
        self.assertEqual(ok.name, "x.py")
        with self.assertRaises(ValueError):
            self.agent.caminho_no_workspace("../fora.py", str(base))

    def test_travessia_profunda_rejeitada(self):
        with self.assertRaises(ValueError):
            self.agent.caminho_no_workspace("a/b/../../../../etc/passwd")


class RotasFicheirosTestCase(unittest.TestCase):
    """Severidade nas rotas de ficheiros: nada pode sair do workspace."""

    @classmethod
    def setUpClass(cls):
        cls.agent = helpers.importar_agent()
        cls.client = helpers.cliente_agent()

    def setUp(self):
        self._ctx = helpers.workspace_temporario(self.agent)
        self.ws = self._ctx.__enter__()
        self.addCleanup(lambda: self._ctx.__exit__(None, None, None))

    def _post(self, rota, payload):
        return self.client.post(rota, json=payload)

    def _aprovar(self):
        a = self.client.post("/confirm_action")
        self.assertEqual(a.status_code, 200)
        self.assertEqual(a.json().get("status"), "ok", a.json())
        r = self.client.post("/confirm_and_execute")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json().get("status"), "ok", r.json())
        return r

    # ------------------------------------------------------------
    # Comportamento normal (para garantir que a correção não bloqueia o uso legítimo)
    # ------------------------------------------------------------
    def test_ciclo_normal_escrever_ler_listar_apagar(self):
        conteudo = "linha 1\nção ção 😀\n"
        r = self._post("/write_file", {"caminho": "sub/arquivo.txt", "conteudo": conteudo})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "aguardando")
        self.assertFalse((self.ws / "sub" / "arquivo.txt").exists(), "escrita ocorreu antes da aprovacao")
        bypass = self.client.post("/confirm_and_execute")
        self.assertEqual(bypass.json().get("status"), "erro")
        self.assertFalse((self.ws / "sub" / "arquivo.txt").exists(), "execucao ocorreu sem confirmacao explicita")
        self._aprovar()
        self.assertTrue((self.ws / "sub" / "arquivo.txt").is_file())

        r = self._post("/read_file", {"caminho": "sub/arquivo.txt"})
        self.assertEqual(r.json()["status"], "ok")
        self.assertIn("ção ção 😀", r.json()["result"])

        r = self._post("/list_dir", {"caminho": "sub"})
        self.assertEqual(r.json()["status"], "ok")
        self.assertIn("arquivo.txt", r.json()["result"])

        r = self._post("/delete_file", {"caminho": "sub/arquivo.txt"})
        self.assertEqual(r.json()["status"], "aguardando")
        self.assertTrue((self.ws / "sub" / "arquivo.txt").exists(), "arquivo apagado antes da aprovacao")
        self._aprovar()
        self.assertFalse((self.ws / "sub" / "arquivo.txt").exists())

    def test_unicode_no_nome_do_arquivo(self):
        r = self._post("/write_file", {"caminho": "sub/arquivo-ção-😀.txt", "conteudo": "x"})
        self.assertEqual(r.json()["status"], "aguardando")
        self._aprovar()
        self.assertTrue((self.ws / "sub" / "arquivo-ção-😀.txt").is_file())

    def test_rotas_leem_e_listam_pasta_do_perfil_sem_cadastro(self):
        import shutil
        home = Path(tempfile.mkdtemp(prefix="myra_profile_routes_", dir=str(Path.home())))
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        pasta = home / "Documents" / "projeto"
        pasta.mkdir(parents=True)
        arquivo = pasta / "readme.txt"
        arquivo.write_text("conteudo fora do workspace", encoding="utf-8")
        with mock.patch.object(Path, "home", return_value=home):
            leitura = self._post("/read_file", {"caminho": str(arquivo)})
            self.assertEqual(leitura.json()["status"], "ok")
            self.assertIn("conteudo fora do workspace", leitura.json()["result"])
            listagem = self._post("/list_dir", {"caminho": str(pasta)})
            self.assertEqual(listagem.json()["status"], "ok")
            self.assertIn("readme.txt", listagem.json()["result"])
            metadados = self._post("/file_info", {"caminho": str(arquivo)}).json()
            self.assertEqual(metadados["status"], "ok")
            self.assertEqual(metadados["result"]["type"], "file")
            self.assertEqual(metadados["result"]["size_bytes"], len("conteudo fora do workspace".encode("utf-8")))
            self.assertEqual(metadados["result"]["extension"], ".txt")

    def test_file_info_bloqueia_credenciais_e_aceita_pasta(self):
        segredo = self.ws / ".env"
        segredo.write_text("SECRET=nao_expor", encoding="utf-8")
        bloqueado = self._post("/file_info", {"caminho": str(segredo)}).json()
        self.assertEqual(bloqueado["status"], "erro")
        pasta = self._post("/file_info", {"caminho": str(self.ws)}).json()
        self.assertEqual(pasta["status"], "ok")
        self.assertEqual(pasta["result"]["type"], "directory")
        self.assertIsNone(pasta["result"]["size_bytes"])

    def test_endpoint_descobre_unidades_locais(self):
        with mock.patch.object(self.agent, "_listar_unidades_locais", return_value=["C:\\\\", "D:\\\\"]):
            resposta = self.client.get("/files/drives")
        self.assertEqual(resposta.json(), {"status": "ok", "drives": ["C:\\\\", "D:\\\\"]})

    def test_busca_de_conteudo_em_pasta_do_perfil_sem_cadastro(self):
        import shutil
        home = Path(tempfile.mkdtemp(prefix="myra_profile_search_", dir=str(Path.home())))
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        docs = home / "Documents"
        docs.mkdir()
        (docs / "notas.txt").write_text("marcador_unico_myra", encoding="utf-8")
        (docs / ".env").write_text("marcador_unico_myra=nao_expor", encoding="utf-8")
        with mock.patch.object(Path, "home", return_value=home):
            resposta = self._post("/search_in_files", {"termo": "marcador_unico_myra", "extensao": "", "caminho": str(docs)})
        self.assertEqual(resposta.json()["status"], "ok")
        self.assertIn("notas.txt", resposta.json()["result"])
        self.assertNotIn(".env", resposta.json()["result"])
        self.assertNotIn("nao_expor", resposta.json()["result"])

    def test_busca_de_conteudo_nao_acessa_areas_protegidas(self):
        if os.name == "nt":
            resposta = self._post("/search_in_files", {"termo": "Windows", "extensao": ".ini", "caminho": r"C:\\Windows"})
            self.assertEqual(resposta.json()["status"], "erro")
            self.assertIn("Acesso negado", resposta.json()["result"])

    def test_busca_ignora_arquivo_maior_que_um_megabyte(self):
        grande = self.ws / "grande.txt"
        grande.write_text("marcador_grande " + ("x" * 1_000_100), encoding="utf-8")
        resposta = self._post("/search_in_files", {"termo": "marcador_grande", "extensao": ".txt"}).json()
        self.assertEqual(resposta["status"], "ok")
        self.assertIn("Nenhuma ocorrencia", resposta["result"])
        self.assertIn("0 arquivo(s) verificado(s)", resposta["result"])

    def test_busca_rejeita_extensao_nao_textual(self):
        resposta = self._post("/search_in_files", {"termo": "x", "extensao": ".exe"}).json()
        self.assertEqual(resposta["status"], "erro")
        self.assertIn("nao textual", resposta["result"])

    def test_solicitacoes_concorrentes_de_aprovacao_nao_se_sobrepoem(self):
        from concurrent.futures import ThreadPoolExecutor
        auditoria = self.ws / "audit" / "concorrencia.jsonl"
        with mock.patch.object(self.agent, "FILE_APPROVAL_AUDIT_PATH", auditoria):
            with self.agent._pending_confirmation_lock:
                self.agent.pending_confirmation = None
            try:
                def solicitar(indice):
                    return self.agent._solicitar_aprovacao_arquivo("write_file", f"pedido-{indice}", {"caminho": f"{indice}.txt"})
                with ThreadPoolExecutor(max_workers=8) as pool:
                    resultados = list(pool.map(solicitar, range(8)))
                estados = [resultado["status"] for resultado in resultados]
                self.assertEqual(estados.count("aguardando"), 1)
                self.assertEqual(estados.count("bloqueado"), 7)
                eventos = auditoria.read_text(encoding="utf-8").splitlines()
                self.assertEqual(len(eventos), 1)
            finally:
                with self.agent._pending_confirmation_lock:
                    self.agent.pending_confirmation = None

    def test_auditoria_persistente_nao_registra_conteudo_do_arquivo(self):
        import json
        audit = self.ws / "audit" / "file_approvals.jsonl"
        with mock.patch.object(self.agent, "FILE_APPROVAL_AUDIT_PATH", audit):
            r = self._post("/write_file", {"caminho": "auditado.txt", "conteudo": "CONTEUDO_PRIVADO_NAO_REGISTRAR"})
            self.assertEqual(r.json()["status"], "aguardando")
            self._aprovar()
        eventos = [json.loads(linha) for linha in audit.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([item["event"] for item in eventos], ["requested", "approved", "executed"])
        self.assertTrue(all(item["action"] == "write_file" for item in eventos))
        self.assertTrue(all("auditado.txt" in item["paths"].get("caminho", "") for item in eventos))
        self.assertNotIn("CONTEUDO_PRIVADO_NAO_REGISTRAR", audit.read_text(encoding="utf-8"))

    def test_auditoria_registra_cancelamento(self):
        import json
        audit = self.ws / "audit" / "cancelamentos.jsonl"
        with mock.patch.object(self.agent, "FILE_APPROVAL_AUDIT_PATH", audit):
            r = self._post("/write_file", {"caminho": "cancelado.txt", "conteudo": "nao gravar"})
            self.assertEqual(r.json()["status"], "aguardando")
            cancel = self.client.post("/cancel_confirmation")
            self.assertEqual(cancel.json().get("status"), "ok")
        eventos = [json.loads(linha) for linha in audit.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([item["event"] for item in eventos], ["requested", "cancelled"])
        self.assertFalse((self.ws / "cancelado.txt").exists())

    def test_estado_em_execucao_bloqueia_duplicata_e_cancelamento(self):
        pedido = self._post("/write_file", {"caminho": "execucao_unica.txt", "conteudo": "uma vez"})
        self.assertEqual(pedido.json()["status"], "aguardando")
        aprovado = self.client.post("/confirm_action")
        self.assertEqual(aprovado.json()["status"], "ok")
        aprovado_novamente = self.client.post("/confirm_action")
        self.assertEqual(aprovado_novamente.json()["status"], "ok")
        self.assertIn("ja foi aprovada", aprovado_novamente.json()["result"])

        self.agent.pending_confirmation["executing"] = True
        duplicado = self._post("/write_file", {"caminho": "segunda.txt", "conteudo": "nao"})
        self.assertEqual(duplicado.json()["status"], "bloqueado")
        cancelamento = self.client.post("/cancel_confirmation")
        self.assertEqual(cancelamento.json()["status"], "erro")
        estado = self.client.get("/confirmation_status").json()
        self.assertTrue(estado["pending"])
        self.assertTrue(estado["executing"])

        self.agent.pending_confirmation["executing"] = False
        executado = self.client.post("/confirm_and_execute")
        self.assertEqual(executado.json()["status"], "ok")
        self.assertTrue((self.ws / "execucao_unica.txt").is_file())
        repetido = self.client.post("/confirm_and_execute")
        self.assertEqual(repetido.json()["status"], "erro")
        self.assertFalse((self.ws / "segunda.txt").exists())

    def test_falha_na_execucao_limpa_pendencia_e_registra_auditoria(self):
        import json
        audit = self.ws / "audit" / "falha_execucao.jsonl"
        with mock.patch.object(self.agent, "FILE_APPROVAL_AUDIT_PATH", audit):
            pedido = self._post("/write_file", {"caminho": "falha.txt", "conteudo": "nao gravar"})
            self.assertEqual(pedido.json().get("status"), "aguardando")
            aprovado = self.client.post("/confirm_action")
            self.assertEqual(aprovado.json().get("status"), "ok")
            with mock.patch.object(self.agent, "write_file", side_effect=RuntimeError("falha simulada")):
                resultado = self.client.post("/confirm_and_execute")
            self.assertEqual(resultado.json().get("status"), "erro")
            self.assertFalse(self.client.get("/confirmation_status").json().get("pending"))
        eventos = [json.loads(linha) for linha in audit.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([item["event"] for item in eventos], ["requested", "approved", "execution_failed"])
        self.assertNotIn("nao gravar", audit.read_text(encoding="utf-8"))

    def test_movimento_e_criacao_de_pasta_exigem_aprovacao(self):
        origem = self.ws / "origem.txt"
        destino = self.ws / "destino" / "arquivo.txt"
        origem.write_text("conteudo", encoding="utf-8")

        r = self._post("/move_file", {"origem": "origem.txt", "destino": "destino/arquivo.txt"})
        self.assertEqual(r.json()["status"], "aguardando")
        self.assertTrue(origem.exists())
        self.assertFalse(destino.exists())
        estado = self.client.get("/confirmation_status").json()
        self.assertTrue(estado["pending"])
        self.assertEqual(estado["acao_pendente"], "move_file")
        self._aprovar()
        self.assertFalse(origem.exists())
        self.assertTrue(destino.exists())

        r = self._post("/create_dir", {"caminho": "nova_pasta"})
        self.assertEqual(r.json()["status"], "aguardando")
        self.assertFalse((self.ws / "nova_pasta").exists())
        self._aprovar()
        self.assertTrue((self.ws / "nova_pasta").is_dir())

    # ------------------------------------------------------------
    # Escapes: todas as rotas devem responder erro e NAO tocar no exterior
    # ------------------------------------------------------------
    def test_write_fora_do_workspace_rejeitado(self):
        vizinho = self.ws.parent / "myra_escape_write"
        if vizinho.exists():
            vizinho.unlink()
        r = self._post("/write_file", {"caminho": "../myra_escape_write", "conteudo": "pwn"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "erro")
        self.assertFalse(vizinho.exists(), "escreveu fora do workspace")

    def test_write_prefixo_irmao_rejeitado_regressao(self):
        irmao = self.ws.parent / f"{self.ws.name}_evil"
        caminho_relativo = f"../{irmao.name}/pwn.txt"
        r = self._post("/write_file", {"caminho": caminho_relativo, "conteudo": "pwn"})
        self.assertEqual(r.json()["status"], "erro")
        self.assertFalse(irmao.exists(), "explorou prefixo irmao do workspace")

    def test_read_and_list_rejeitam_symlink(self):
        externo = self.ws.parent / f"{self.ws.name}_externo_link"
        externo.mkdir(exist_ok=True)
        alvo = externo / "segredo.txt"
        alvo.write_text("conteudo externo", encoding="utf-8")
        link = self.ws / "atalho_externo_api"
        try:
            link.symlink_to(externo, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlink indisponivel neste ambiente: {exc}")
        self.addCleanup(lambda: link.unlink(missing_ok=True))
        self.addCleanup(lambda: __import__("shutil").rmtree(externo, ignore_errors=True))

        leitura = self._post("/read_file", {"caminho": str(link / "segredo.txt")})
        listagem = self._post("/list_dir", {"caminho": str(link)})
        self.assertEqual(leitura.json().get("status"), "erro", leitura.json())
        self.assertEqual(listagem.json().get("status"), "erro", listagem.json())
        self.assertNotIn("conteudo externo", leitura.json().get("result", ""))

    def test_junction_rejeitada_em_read_list_and_metadata(self):
        import subprocess
        if os.name != "nt" or not hasattr(os.path, "isjunction"):
            self.skipTest("junction nao suportada neste ambiente")
        externo = self.ws.parent / f"{self.ws.name}_externo_junction"
        externo.mkdir(exist_ok=True)
        (externo / "segredo.txt").write_text("nao ler", encoding="utf-8")
        junction = self.ws / "junction_externa"
        criado = subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(externo)], capture_output=True, text=True)
        if criado.returncode != 0 or not os.path.isjunction(str(junction)):
            __import__("shutil").rmtree(externo, ignore_errors=True)
            self.skipTest(f"nao foi possivel criar junction: {criado.stderr or criado.stdout}")
        self.addCleanup(lambda: subprocess.run(["cmd", "/c", "rmdir", str(junction)], capture_output=True))
        self.addCleanup(lambda: __import__("shutil").rmtree(externo, ignore_errors=True))

        for rota, payload in (
            ("/read_file", {"caminho": str(junction / "segredo.txt")}),
            ("/list_dir", {"caminho": str(junction)}),
            ("/file_info", {"caminho": str(junction)}),
            ("/search_in_files", {"termo": "nao ler", "extensao": ".txt", "caminho": str(junction)}),
        ):
            with self.subTest(rota=rota):
                resposta = self._post(rota, payload)
                self.assertEqual(resposta.json().get("status"), "erro", resposta.json())

    def test_symlink_antes_de_parent_traversal_nao_e_normalizado(self):
        externo = self.ws.parent / f"{self.ws.name}_externo_parent"
        externo.mkdir(exist_ok=True)
        link = self.ws / "atalho_parent"
        try:
            link.symlink_to(externo, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlink indisponivel neste ambiente: {exc}")
        self.addCleanup(lambda: link.unlink(missing_ok=True))
        self.addCleanup(lambda: __import__("shutil").rmtree(externo, ignore_errors=True))
        caminho = str(link / ".." / "fora.txt")
        with self.assertRaises(ValueError):
            self.agent.caminho_arquivo_leitura(caminho)

    def test_read_absoluto_rejeitado(self):
        alvo = Path(tempfile.gettempdir()) / "myra_segredo_leitura.txt"
        alvo.write_text("segredo-do-sistema", encoding="utf-8")
        self.addCleanup(lambda: alvo.unlink(missing_ok=True))
        r = self._post("/read_file", {"caminho": str(alvo)})
        self.assertEqual(r.json()["status"], "erro")
        self.assertNotIn("segredo-do-sistema", r.json().get("result", ""))

    def test_delete_fora_do_workspace_rejeitado(self):
        alvo = self.ws.parent / "myra_nao_apagar.txt"
        alvo.write_text("manter", encoding="utf-8")
        self.addCleanup(lambda: alvo.unlink(missing_ok=True))
        r = self._post("/delete_file", {"caminho": f"../{alvo.name}"})
        self.assertEqual(r.json()["status"], "erro")
        self.assertTrue(alvo.exists(), "apagou ficheiro fora do workspace")

    def test_create_dir_fora_rejeitado(self):
        alvo = self.ws.parent / "myra_dir_escape"
        r = self._post("/create_dir", {"caminho": f"../{alvo.name}"})
        self.assertEqual(r.json()["status"], "erro")
        self.assertFalse(alvo.exists())

    def test_move_file_fora_rejeitado(self):
        dentro = self.ws / "dentro.txt"
        dentro.write_text("x", encoding="utf-8")
        alvo = self.ws.parent / "myra_move_escape.txt"
        self.addCleanup(lambda: alvo.unlink(missing_ok=True))

        r = self._post("/move_file", {"origem": "dentro.txt", "destino": f"../{alvo.name}"})
        self.assertEqual(r.json()["status"], "erro")
        self.assertTrue(dentro.exists(), "moveu para fora do workspace")
        self.assertFalse(alvo.exists())

        r = self._post("/move_file", {"origem": f"../{alvo.name}", "destino": "roubado.txt"})
        self.assertEqual(r.json()["status"], "erro")
        self.assertFalse((self.ws / "roubado.txt").exists())

    def test_list_dir_fora_rejeitado(self):
        r = self._post("/list_dir", {"caminho": ".."})
        self.assertEqual(r.json()["status"], "erro")

    def test_travessia_profunda_rejeitada_em_todas_as_rotas(self):
        caminho = "a/b/../../../../../../Windows/System32/drivers/etc/hosts"
        for rota, payload in (
            ("/write_file", {"caminho": caminho, "conteudo": "x"}),
            ("/read_file", {"caminho": caminho}),
            ("/delete_file", {"caminho": caminho}),
            ("/create_dir", {"caminho": caminho}),
        ):
            with self.subTest(rota=rota):
                r = self._post(rota, payload)
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json()["status"], "erro", f"{rota} aceitou {caminho}")

    def test_code_run_file_fora_rejeitado(self):
        r = self._post("/code_run_file", {"caminho": "../evil.py", "args": [], "timeout": 5})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "erro")

    # ------------------------------------------------------------
    # Entradas degeneradas: nunca 500
    # ------------------------------------------------------------
    def test_entradas_degeneradas_nao_derrubam_o_backend(self):
        casos = [
            ("/write_file", {"caminho": "", "conteudo": "x"}),
            ("/write_file", {"caminho": "a\x00b.txt", "conteudo": "x"}),
            ("/write_file", {"caminho": "sub/", "conteudo": "x"}),
            ("/write_file", {"caminho": "a.txt"}),            # falta conteudo -> 422
            ("/read_file", {"caminho": "\x00"}),
            ("/read_file", {}),                                # falta caminho -> 422
            ("/delete_file", {"caminho": "."}),
            ("/list_dir", {"caminho": "nao_existe_mesmo"}),
            ("/create_dir", {"caminho": ""}),
        ]
        for rota, payload in casos:
            with self.subTest(rota=rota, payload=payload):
                r = self._post(rota, payload)
                self.assertIn(r.status_code, (200, 422))
                if r.status_code == 200:
                    self.assertIn(r.json().get("status"), ("ok", "erro"))

    def test_caminho_muito_longo_nao_derruba(self):
        r = self._post("/write_file", {"caminho": "a" * 5000 + ".txt", "conteudo": "x"})
        self.assertEqual(r.status_code, 200)
        self.assertIn(r.json()["status"], ("ok", "erro"))


if __name__ == "__main__":
    unittest.main()


class AuthorizedRootsTestCase(unittest.TestCase):
    """Pastas pessoais autorizadas aceitam caminhos absolutos sem abrir o disco inteiro."""

    @classmethod
    def setUpClass(cls):
        cls.agent = helpers.importar_agent()

    def test_caminho_absoluto_dentro_de_raiz_extra_autorizada(self):
        with tempfile.TemporaryDirectory(prefix="myra_allowed_") as pasta:
            arquivo = Path(pasta) / "teste.txt"
            arquivo.write_text("leitura autorizada", encoding="utf-8")
            with mock.patch.dict(os.environ, {"MYRA_ALLOWED_FILE_ROOTS": pasta}):
                resolvido = Path(self.agent.caminho_no_workspace(str(arquivo)))
            self.assertEqual(resolvido, arquivo.resolve())

    def test_caminho_absoluto_fora_das_raizes_e_rejeitado(self):
        with tempfile.TemporaryDirectory(prefix="myra_denied_") as pasta:
            arquivo = Path(pasta) / "privado.txt"
            with mock.patch.dict(os.environ, {"MYRA_ALLOWED_FILE_ROOTS": ""}):
                with self.assertRaises(ValueError):
                    self.agent.caminho_no_workspace(str(arquivo))

    def test_caminho_relativo_continua_preso_ao_workspace(self):
        with tempfile.TemporaryDirectory(prefix="myra_relative_") as pasta:
            with mock.patch.object(self.agent, "WORKSPACE_DIR", str(Path(pasta) / "workspace")):
                with mock.patch.dict(os.environ, {"MYRA_ALLOWED_FILE_ROOTS": pasta}):
                    with self.assertRaises(ValueError):
                        self.agent.caminho_no_workspace("..\\fora.txt")

    def test_base_de_codigo_nao_herda_raizes_pessoais(self):
        with tempfile.TemporaryDirectory(prefix="myra_codebase_") as pasta:
            raiz_codigo = Path(pasta) / "code"
            raiz_codigo.mkdir()
            fora = Path(pasta) / "fora.py"
            with mock.patch.dict(os.environ, {"MYRA_ALLOWED_FILE_ROOTS": pasta}):
                with self.assertRaises(ValueError):
                    self.agent.caminho_no_workspace(str(fora), str(raiz_codigo))


class FilePermissionManagerApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agent = helpers.importar_agent()
        from fastapi.testclient import TestClient
        cls.client_type = TestClient

    def test_add_list_and_revoke_custom_root(self):
        with tempfile.TemporaryDirectory(prefix="myra_permission_api_") as tmp:
            root = Path(tmp) / "shared"
            root.mkdir()
            config = Path(tmp) / "permissions.json"
            with mock.patch.object(self.agent, "FILE_ACCESS_CONFIG", config):
                with self.client_type(self.agent.app) as client:
                    added = client.post("/files/permissions", json={"path": str(root)})
                    self.assertEqual(added.status_code, 200)
                    self.assertIn(str(root.resolve()), added.json()["managed_roots"])
                    listed = client.get("/files/permissions")
                    self.assertIn(str(root.resolve()), listed.json()["roots"])
                    removed = client.request("DELETE", "/files/permissions", json={"path": str(root.resolve())})
                    self.assertEqual(removed.status_code, 200)
                    self.assertNotIn(str(root.resolve()), removed.json()["managed_roots"])

    def test_rejects_nonexistent_directory(self):
        with tempfile.TemporaryDirectory(prefix="myra_permission_missing_") as tmp:
            config = Path(tmp) / "permissions.json"
            missing = Path(tmp) / "does-not-exist"
            with mock.patch.object(self.agent, "FILE_ACCESS_CONFIG", config):
                with self.client_type(self.agent.app) as client:
                    response = client.post("/files/permissions", json={"path": str(missing)})
                    self.assertEqual(response.status_code, 400)

    @unittest.skipUnless(os.name == "nt", "Windows-only system directory guard")
    def test_rejects_windows_directory(self):
        windows_dir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        with self.assertRaises(ValueError):
            self.agent._validate_managed_file_root(str(windows_dir))
