"""Auditoria 0.26.42: roubos de intenção e pedidos diretos."""
import os
import tempfile

os.environ.setdefault("MYRA_DATA_DIR", tempfile.mkdtemp())

from tasks.agenda import handle_agenda_prompt
from tasks.gps import handle_gps_prompt
from tasks.prompt_direct import handle_direct_prompt


def test_agenda_nao_rouba_musica_arquivo_volume_tarefa():
    for frase in ("cancela a música", "apaga o arquivo teste.txt",
                  "muda o volume para 50", "cancela a tarefa",
                  "cria uma chamada com o João"):
        assert handle_agenda_prompt(frase) is None, frase


def test_gps_nao_rouba_download_pagina():
    assert handle_gps_prompt("quanto tempo demora para baixar o modelo?") is None
    assert handle_gps_prompt("me leva para a página do GitHub") is None


def test_timer_direto():
    item, texto = handle_direct_prompt("coloca um timer de 10 minutos")
    assert "10 min" in texto


def test_resumo_direto():
    item, texto = handle_direct_prompt("faz um resumo do meu dia")
    assert texto


def test_documento_direto_gera_pdf_na_biblioteca():
    item, texto = handle_direct_prompt("cria um pdf sobre vendas")
    assert "Mídias e Documentos" in texto


def test_esquecer_sem_memoria_honesto():
    item, texto = handle_direct_prompt("esquece que eu gosto de café")
    assert "Não encontrei memória" in texto
