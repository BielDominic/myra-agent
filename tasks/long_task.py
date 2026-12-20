# -*- coding: utf-8 -*-
"""Executor determinístico de tarefa longa LOCAL: loja estática.

Constrói, passo a passo e com checkpoints persistidos, uma loja local
estática de celulares e tablets (HTML/CSS/JS + catálogo JSON) dentro de
um workspace confinado. Não publica nada, não usa rede, não apaga
ficheiros e nunca escreve fora do workspace recebido.

Garantias do executor:

- **Passos com checkpoint**: após cada passo concluído, o estado
  (configuração, passos, hashes dos ficheiros, orientações consumidas,
  interrupções) é gravado atomicamente em
  ``<workspace>/.myra-long-task/checkpoint.json``.
- **Steering em ponto seguro**: orientações (``orientar``) ficam
  persistidas numa fila e só são aplicadas entre passos, nunca a meio
  de uma escrita. Se uma orientação alterar entradas de passos já
  concluídos, esses passos (e os seguintes) são invalidados e refeitos
  com a nova configuração — nunca se finge que a correção vale só para
  o futuro quando ela afeta o que já foi gerado.
- **Interrupção reconhecida e retomada sem repetir**: ``interromper``
  (ou Ctrl-C) para no próximo ponto seguro com o checkpoint salvo. Uma
  nova execução no mesmo workspace reconhece explicitamente a
  interrupção anterior, verifica os hashes dos passos concluídos e
  continua a partir do primeiro passo pendente, sem repetir os
  concluídos cuja evidência (hash) continua válida.
- **Recuperação limitada**: falhas transitórias de um passo são
  repetidas até ``max_tentativas``; falhas de verificação disparam até
  ``max_reparos`` ciclos de regeneração dos passos afetados. Esgotado
  o limite, a tarefa termina como ``falhou``/``verificacao_falhou`` —
  nunca como concluída.
- **Conclusão só com evidência verificada**: o passo final relê os
  ficheiros do disco e verifica conteúdo esperado, links internos
  existentes e confinados, ausência de referências de rede e hashes.
  Só com todas as verificações a passar o estado passa a ``concluida``.

API pública simples::

    tarefa = TarefaLongaLojaLocal(workspace)
    resultado = tarefa.executar()            # dict com status/evidência
    tarefa.orientar({"nome_loja": "Nova Loja"})   # steering persistido
    tarefa.interromper("pausa pedida")            # para no ponto seguro
    tarefa.estado()                               # estado do checkpoint

Ou, numa chamada: ``executar_loja_local(workspace)``.

Limites honestos: é um executor determinístico para esta tarefa local
concreta (loja estática), não um planeador geral; não executa código
arbitrário, não acede à rede e não resolve conflitos com ficheiros
alheios pré-existentes (recusa sobrescrevê-los).
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import time
import uuid
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

__all__ = [
    "TarefaLongaLojaLocal",
    "executar_loja_local",
    "verificar_loja",
    "ErroTarefaLonga",
    "ConfinamentoError",
    "ConflitoArquivo",
    "CheckpointCorrompido",
    "CATALOGO",
    "PASSOS",
]

ESTADO_DIR = ".myra-long-task"
CHECKPOINT = "checkpoint.json"
ORIENTACOES_DIR = "orientacoes"
INTERRUPCAO = "interrupcao.json"
RELATORIO = "relatorio-verificacao.json"

# Catálogo determinístico (sem rede, sem dados do utilizador).
CATALOGO = [
    {"id": "celular-aurora-x1", "nome": "Celular Aurora X1",
     "categoria": "celulares", "preco_centavos": 149900,
     "descricao": "Tela de 6,5 polegadas, 128 GB e câmera dupla."},
    {"id": "celular-aurora-x2-pro", "nome": "Celular Aurora X2 Pro",
     "categoria": "celulares", "preco_centavos": 249900,
     "descricao": "Tela de 6,7 polegadas, 256 GB e câmera tripla."},
    {"id": "celular-brisa-lite", "nome": "Celular Brisa Lite",
     "categoria": "celulares", "preco_centavos": 89900,
     "descricao": "Leve, 64 GB e bateria para dois dias."},
    {"id": "celular-brisa-max", "nome": "Celular Brisa Max",
     "categoria": "celulares", "preco_centavos": 329900,
     "descricao": "512 GB, carregamento rápido e tela de 120 Hz."},
    {"id": "celular-cume-5g", "nome": "Celular Cume 5G",
     "categoria": "celulares", "preco_centavos": 199900,
     "descricao": "5G, 256 GB e resistência a água."},
    {"id": "celular-duna-mini", "nome": "Celular Duna Mini",
     "categoria": "celulares", "preco_centavos": 74900,
     "descricao": "Compacto, 128 GB e leitor de digitais lateral."},
    {"id": "tablet-aurora-tab-10", "nome": "Tablet Aurora Tab 10",
     "categoria": "tablets", "preco_centavos": 179900,
     "descricao": "Tela de 10,9 polegadas e 128 GB, ideal para estudo."},
    {"id": "tablet-brisa-tab-8", "nome": "Tablet Brisa Tab 8",
     "categoria": "tablets", "preco_centavos": 99900,
     "descricao": "Tela de 8 polegadas, leve para leitura e vídeo."},
    {"id": "tablet-cume-tab-pro", "nome": "Tablet Cume Tab Pro",
     "categoria": "tablets", "preco_centavos": 349900,
     "descricao": "Tela de 12,4 polegadas, caneta incluída e 256 GB."},
    {"id": "tablet-duna-tab-kids", "nome": "Tablet Duna Tab Kids",
     "categoria": "tablets", "preco_centavos": 64900,
     "descricao": "Capa reforçada, controles parentais e 64 GB."},
]

PASSOS = [
    "catalogo",
    "pagina_inicial",
    "pagina_celulares",
    "pagina_tablets",
    "paginas_produto",
    "assets",
    "verificacao",
]

_CONFIG_PADRAO = {
    "nome_loja": "Loja Local Myra",
    "slogan": "Celulares e tablets, sem sair de casa.",
    "cor_destaque": "#111111",
    "destaque_categoria": "celulares",
    "ordenar_por_preco": False,
}

# Chaves de steering reconhecidas e como validar cada uma.
_CHAVES_STEERING = set(_CONFIG_PADRAO)


class ErroTarefaLonga(Exception):
    """Erro base do executor (não recuperável automaticamente)."""


class ConfinamentoError(ErroTarefaLonga):
    """Tentativa de escrever/ler fora do workspace confinado."""


class ConflitoArquivo(ErroTarefaLonga):
    """Ficheiro alheio pré-existente no caminho de um ficheiro gerado."""


class CheckpointCorrompido(ErroTarefaLonga):
    """Checkpoint existente mas ilegível; nunca é sobrescrito em silêncio."""


def _sha256(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _preco(centavos: int) -> str:
    reais, cent = divmod(int(centavos), 100)
    inteiro = f"{reais:,}".replace(",", ".")
    return f"R$ {inteiro},{cent:02d}"


def _validar_config(parcial: dict) -> tuple[dict, list[str]]:
    """Valida valores de configuração/steering; devolve (válidos, erros)."""
    validos, erros = {}, []
    for chave, valor in (parcial or {}).items():
        if chave not in _CHAVES_STEERING:
            erros.append(f"orientação desconhecida ignorada: {chave!r}")
            continue
        if chave in ("nome_loja", "slogan"):
            texto = str(valor or "").strip()
            if not texto or len(texto) > 120:
                erros.append(f"{chave}: texto vazio ou demasiado longo")
                continue
            validos[chave] = texto
        elif chave == "cor_destaque":
            texto = str(valor or "").strip().lower()
            if not re.fullmatch(r"#[0-9a-f]{6}", texto):
                erros.append("cor_destaque: esperado formato #rrggbb")
                continue
            validos[chave] = texto
        elif chave == "destaque_categoria":
            texto = str(valor or "").strip().lower()
            if texto not in ("celulares", "tablets"):
                erros.append("destaque_categoria: esperado 'celulares' ou 'tablets'")
                continue
            validos[chave] = texto
        elif chave == "ordenar_por_preco":
            if not isinstance(valor, bool):
                erros.append("ordenar_por_preco: esperado true/false")
                continue
            validos[chave] = valor
    return validos, erros


def _parse_orientacao_texto(texto: str) -> dict:
    """Interpreta orientações em texto livre de forma determinística.

    Reconhece apenas padrões explícitos; o resto volta vazio e é
    registado como não reconhecido (nunca fingido como aplicado).
    """
    t = " ".join(str(texto or "").strip().split())
    baixo = t.casefold()
    resultado = {}
    m = re.search(r"nome da loja\s*[:=]\s*(.+)$", t, re.IGNORECASE)
    if m:
        resultado["nome_loja"] = m.group(1).strip(" .\"'")
    m = re.search(r"slogan\s*[:=]\s*(.+)$", t, re.IGNORECASE)
    if m:
        resultado["slogan"] = m.group(1).strip(" .\"'")
    m = re.search(r"#[0-9a-fA-F]{6}\b", t)
    if m and ("cor" in baixo or "destaque" in baixo):
        resultado["cor_destaque"] = m.group(0).lower()
    if re.search(r"destac\w*\s+(os\s+|as\s+)?tablets", baixo):
        resultado["destaque_categoria"] = "tablets"
    elif re.search(r"destac\w*\s+(os\s+|as\s+)?celulares", baixo):
        resultado["destaque_categoria"] = "celulares"
    if "ordenar por preço" in baixo or "ordenar por preco" in baixo:
        resultado["ordenar_por_preco"] = True
    return resultado


class _LinksParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []

    def handle_starttag(self, tag, attrs):
        for nome, valor in attrs:
            if nome in ("href", "src") and valor:
                self.links.append(valor)


class TarefaLongaLojaLocal:
    """Executor passo a passo da loja local, confinado a ``workspace``.

    ``hooks`` (opcional): dict com callables ``antes_passo``,
    ``apos_passo`` e ``antes_verificacao``, chamados com um dict de
    evento. Servem para integração (progresso na UI) e para testes
    determinísticos de steering/interrupção/falha. Um hook pode chamar
    ``orientar``/``interromper`` da própria tarefa: o efeito só é
    aplicado no próximo ponto seguro.
    """

    def __init__(self, workspace, nome_loja=None, slogan=None,
                 cor_destaque=None, max_tentativas=2, max_reparos=2,
                 hooks=None):
        raiz = Path(workspace).expanduser()
        if raiz.exists() and not raiz.is_dir():
            raise ErroTarefaLonga(f"workspace não é uma pasta: {raiz}")
        raiz.mkdir(parents=True, exist_ok=True)
        self.raiz = raiz.resolve()
        if self.raiz.parent == self.raiz or self.raiz == Path.home().resolve():
            raise ConfinamentoError(
                "workspace demasiado amplo: escolha uma pasta própria da tarefa")
        self.max_tentativas = max(1, int(max_tentativas))
        self.max_reparos = max(0, int(max_reparos))
        self.hooks = dict(hooks or {})
        inicial = {k: v for k, v in {
            "nome_loja": nome_loja, "slogan": slogan,
            "cor_destaque": cor_destaque}.items() if v is not None}
        validos, erros = _validar_config(inicial)
        if erros:
            raise ErroTarefaLonga("; ".join(erros))
        self._config_inicial = {**_CONFIG_PADRAO, **validos}
        self._estado = self._carregar_ou_criar_estado()

    # ---------------------------------------------------------- estado
    @property
    def _dir_estado(self) -> Path:
        return self.raiz / ESTADO_DIR

    def _carregar_ou_criar_estado(self) -> dict:
        caminho = self._dir_estado / CHECKPOINT
        if caminho.is_file():
            try:
                dados = json.loads(caminho.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise CheckpointCorrompido(
                    f"checkpoint ilegível em {caminho}: {exc}") from exc
            if not isinstance(dados, dict) or dados.get("versao") != 1:
                raise CheckpointCorrompido(
                    f"checkpoint com formato desconhecido em {caminho}")
            # Na retomada, a configuração do checkpoint manda: mudar a
            # loja faz-se por steering, não por um construtor diferente.
            dados.setdefault("config", dict(self._config_inicial))
            dados.setdefault("passos", {})
            for passo in PASSOS:
                dados["passos"].setdefault(passo, self._passo_novo())
            return dados
        return {
            "versao": 1,
            "status": "pendente",
            "config": dict(self._config_inicial),
            "passos": {p: self._passo_novo() for p in PASSOS},
            "orientacoes_consumidas": [],
            "orientacoes_aplicadas": [],
            "interrupcao": None,
            "historico": [],
            "evidencia": None,
        }

    @staticmethod
    def _passo_novo() -> dict:
        return {"estado": "pendente", "execucoes": 0, "tentativas": 0,
                "arquivos": {}, "fingerprint": None, "erro": None}

    def _registar(self, evento: str, detalhe: str = "") -> None:
        self._estado["historico"].append(
            {"ts": time.time(), "evento": evento, "detalhe": detalhe[:500]})
        self._estado["historico"] = self._estado["historico"][-200:]

    def _salvar_checkpoint(self) -> None:
        self._dir_estado.mkdir(parents=True, exist_ok=True)
        texto = json.dumps(self._estado, ensure_ascii=False, indent=2,
                           sort_keys=True)
        self._escrever_atomico(self._dir_estado / CHECKPOINT, texto)

    def estado(self) -> dict:
        """Cópia do estado persistido (recarrega do disco se existir)."""
        caminho = self._dir_estado / CHECKPOINT
        if caminho.is_file():
            self._estado = self._carregar_ou_criar_estado()
        return json.loads(json.dumps(self._estado))

    # ------------------------------------------------- escrita confinada
    def _caminho_confinado(self, relativo: str) -> Path:
        rel = Path(relativo)
        if rel.is_absolute() or ".." in rel.parts:
            raise ConfinamentoError(f"caminho fora do workspace: {relativo!r}")
        atual = self.raiz
        for parte in rel.parts:
            atual = atual / parte
            if atual.is_symlink():
                raise ConfinamentoError(
                    f"link simbólico recusado dentro do workspace: {relativo!r}")
        destino = (self.raiz / rel).resolve()
        if destino != self.raiz and self.raiz not in destino.parents:
            raise ConfinamentoError(f"caminho fora do workspace: {relativo!r}")
        return destino

    def _escrever_atomico(self, destino: Path, texto: str) -> None:
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(f".{destino.name}.tmp-{uuid.uuid4().hex[:8]}")
        tmp.write_text(texto, encoding="utf-8")
        os.replace(tmp, destino)  # move sobre o próprio ficheiro; sem deletes

    def _arquivos_proprios(self) -> set[str]:
        proprios = set()
        for passo in self._estado["passos"].values():
            proprios.update(passo.get("arquivos") or {})
        return proprios

    def _escrever_gerado(self, relativo: str, texto: str) -> str:
        """Escreve um ficheiro gerado; recusa sobrescrever ficheiro alheio."""
        destino = self._caminho_confinado(relativo)
        if destino.is_file():
            atual = destino.read_text(encoding="utf-8", errors="replace")
            if atual != texto and relativo not in self._arquivos_proprios():
                raise ConflitoArquivo(
                    f"{relativo} já existe e não foi gerado por esta tarefa; "
                    "recuso sobrescrevê-lo")
        self._escrever_atomico(destino, texto)
        return _sha256(texto)

    def _ler(self, relativo: str) -> str | None:
        destino = self._caminho_confinado(relativo)
        if not destino.is_file():
            return None
        return destino.read_text(encoding="utf-8", errors="replace")

    # ------------------------------------------------------- steering
    def orientar(self, orientacao, origem="chat") -> dict:
        """Persiste uma orientação para aplicar no próximo ponto seguro.

        Aceita dict (chaves de configuração) ou texto com padrões
        explícitos (ex.: ``"nome da loja: X"``, ``"destacar tablets"``).
        Devolve o registo persistido; orientações desconhecidas são
        registadas como não reconhecidas, nunca fingidas como aplicadas.
        """
        if isinstance(orientacao, dict):
            pedido = dict(orientacao)
            texto = ""
        else:
            texto = str(orientacao or "").strip()
            pedido = _parse_orientacao_texto(texto)
        item = {
            "id": uuid.uuid4().hex,
            "ts": time.time(),
            "origem": str(origem or "chat"),
            "texto": texto[:2000],
            "pedido": pedido,
        }
        pasta = self._dir_estado / ORIENTACOES_DIR
        pasta.mkdir(parents=True, exist_ok=True)
        self._escrever_atomico(
            pasta / f"{item['ts']:.6f}-{item['id']}.json",
            json.dumps(item, ensure_ascii=False, sort_keys=True))
        return dict(item)

    def _orientacoes_pendentes(self) -> list[dict]:
        pasta = self._dir_estado / ORIENTACOES_DIR
        if not pasta.is_dir():
            return []
        consumidas = set(self._estado["orientacoes_consumidas"])
        pendentes = []
        for ficheiro in sorted(pasta.glob("*.json")):
            try:
                item = json.loads(ficheiro.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue  # ilegível: fica por consumir, nunca inventado
            if item.get("id") and item["id"] not in consumidas:
                pendentes.append(item)
        return pendentes

    def _aplicar_steering(self) -> list[dict]:
        """Ponto seguro: consome orientações e invalida passos afetados."""
        aplicadas = []
        mudou = False
        for item in self._orientacoes_pendentes():
            validos, erros = _validar_config(item.get("pedido") or {})
            if not validos:
                erros = erros or ["orientação sem padrão reconhecido"]
            registo = {
                "id": item["id"], "origem": item.get("origem", "chat"),
                "texto": item.get("texto", ""), "aplicado": validos,
                "erros": erros, "ts": time.time(),
            }
            if validos:
                # Orientação repetida com os mesmos valores é registada,
                # mas não invalida passos outra vez (sem ciclos).
                mudou = mudou or any(
                    self._estado["config"].get(k) != v
                    for k, v in validos.items())
                self._estado["config"].update(validos)
            self._estado["orientacoes_consumidas"].append(item["id"])
            self._estado["orientacoes_aplicadas"].append(registo)
            aplicadas.append(registo)
            self._registar("orientacao_aplicada",
                           json.dumps(validos, ensure_ascii=False) or "; ".join(erros))
        if aplicadas:
            if mudou:
                self._invalidar_passos_desatualizados()
            self._salvar_checkpoint()
        return aplicadas

    # ----------------------------------------------------- interrupção
    def interromper(self, motivo="interrupção pedida", origem="utilizador") -> dict:
        """Pede paragem no próximo ponto seguro (persistido em disco)."""
        item = {"id": uuid.uuid4().hex, "motivo": str(motivo)[:500],
                "origem": str(origem or "utilizador"), "ts": time.time()}
        self._dir_estado.mkdir(parents=True, exist_ok=True)
        self._escrever_atomico(self._dir_estado / INTERRUPCAO,
                               json.dumps(item, ensure_ascii=False, sort_keys=True))
        return dict(item)

    def _interrupcao_pendente(self) -> dict | None:
        caminho = self._dir_estado / INTERRUPCAO
        if not caminho.is_file():
            return None
        try:
            item = json.loads(caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"id": "ilegivel", "motivo": "pedido de interrupção ilegível",
                    "origem": "sistema", "ts": time.time()}
        reconhecida = (self._estado.get("interrupcao") or {}).get("id")
        if item.get("id") == reconhecida and \
                (self._estado.get("interrupcao") or {}).get("reconhecida"):
            return None
        return item

    # ------------------------------------------------------ fingerprints
    def _fingerprint(self, passo: str) -> str:
        cfg = self._estado["config"]
        fatias = {
            "catalogo": {"nome_loja": cfg["nome_loja"]},
            "pagina_inicial": cfg,
            "pagina_celulares": {k: cfg[k] for k in
                                 ("nome_loja", "slogan", "ordenar_por_preco")},
            "pagina_tablets": {k: cfg[k] for k in
                               ("nome_loja", "slogan", "ordenar_por_preco")},
            "paginas_produto": {k: cfg[k] for k in ("nome_loja", "slogan")},
            "assets": {"cor_destaque": cfg["cor_destaque"]},
            "verificacao": cfg,
        }
        base = {"passo": passo, "config": fatias[passo],
                "catalogo": _sha256(json.dumps(CATALOGO, sort_keys=True))}
        return _sha256(json.dumps(base, sort_keys=True, ensure_ascii=False))

    def _invalidar_a_partir_de(self, passo: str, motivo: str) -> None:
        for nome in PASSOS[PASSOS.index(passo):]:
            dados = self._estado["passos"][nome]
            if dados["estado"] == "concluido":
                dados["estado"] = "pendente"
                dados["erro"] = None
                self._registar("passo_invalidado", f"{nome}: {motivo}")
        if self._estado["status"] == "concluida":
            self._estado["status"] = "em_execucao"
            self._estado["evidencia"] = None

    def _invalidar_passos_desatualizados(self) -> None:
        for passo in PASSOS:
            dados = self._estado["passos"][passo]
            if dados["estado"] == "concluido" and \
                    dados.get("fingerprint") != self._fingerprint(passo):
                self._invalidar_a_partir_de(
                    passo, "configuração alterada por orientação")
                return

    def _passo_ainda_valido(self, passo: str) -> bool:
        """Passo concluído só é saltado se os ficheiros baterem com o hash."""
        dados = self._estado["passos"][passo]
        if dados["estado"] != "concluido":
            return False
        if dados.get("fingerprint") != self._fingerprint(passo):
            return False
        for relativo, esperado in (dados.get("arquivos") or {}).items():
            conteudo = self._ler(relativo)
            if conteudo is None or _sha256(conteudo) != esperado:
                return False
        return True

    # --------------------------------------------------------- geração
    def _produtos(self, categoria: str) -> list[dict]:
        itens = [p for p in CATALOGO if p["categoria"] == categoria]
        if self._estado["config"]["ordenar_por_preco"]:
            itens = sorted(itens, key=lambda p: p["preco_centavos"])
        return itens

    def _layout(self, titulo: str, corpo: str) -> str:
        cfg = self._estado["config"]
        nome = html.escape(cfg["nome_loja"])
        return (
            "<!DOCTYPE html>\n"
            '<html lang="pt-BR">\n<head>\n<meta charset="utf-8">\n'
            f"<title>{html.escape(titulo)} — {nome}</title>\n"
            '<link rel="stylesheet" href="assets/estilo.css">\n</head>\n<body>\n'
            f"<header><h1>{nome}</h1>"
            f"<p>{html.escape(cfg['slogan'])}</p>"
            '<nav><a href="index.html">Início</a> '
            '<a href="celulares.html">Celulares</a> '
            '<a href="tablets.html">Tablets</a></nav></header>\n'
            f"<main>\n{corpo}\n</main>\n"
            "<footer>Loja local de demonstração — sem vendas online.</footer>\n"
            '<script src="assets/loja.js"></script>\n</body>\n</html>\n'
        )

    def _cartao(self, produto: dict) -> str:
        return (
            '<article class="produto">'
            f"<h3>{html.escape(produto['nome'])}</h3>"
            f"<p>{html.escape(produto['descricao'])}</p>"
            f'<p class="preco">{_preco(produto["preco_centavos"])}</p>'
            f'<a href="produto-{produto["id"]}.html">Ver detalhes</a> '
            f'<button type="button" data-adicionar="{produto["id"]}">'
            "Adicionar ao carrinho local</button></article>"
        )

    def _gerar(self, passo: str) -> dict[str, str]:
        """Devolve {caminho_relativo: conteúdo} determinístico do passo."""
        cfg = self._estado["config"]
        if passo == "catalogo":
            dados = {"loja": cfg["nome_loja"], "moeda": "BRL",
                     "produtos": CATALOGO}
            return {"dados/catalogo.json":
                    json.dumps(dados, ensure_ascii=False, indent=2) + "\n"}
        if passo == "pagina_inicial":
            destaque = cfg["destaque_categoria"]
            outra = "tablets" if destaque == "celulares" else "celulares"
            corpo = (
                f"<h2>Destaques em {destaque}</h2>\n"
                + "\n".join(self._cartao(p) for p in self._produtos(destaque))
                + f'\n<p><a href="{destaque}.html">Ver todos os {destaque}</a> · '
                f'<a href="{outra}.html">Ver {outra}</a></p>'
            )
            return {"index.html": self._layout("Início", corpo)}
        if passo in ("pagina_celulares", "pagina_tablets"):
            categoria = passo.removeprefix("pagina_")
            corpo = (f"<h2>{categoria.capitalize()}</h2>\n"
                     '<label>Pesquisar <input type="search" '
                     'data-pesquisa placeholder="Nome do produto"></label>\n'
                     + "\n".join(self._cartao(p)
                                 for p in self._produtos(categoria)))
            return {f"{categoria}.html":
                    self._layout(categoria.capitalize(), corpo)}
        if passo == "paginas_produto":
            paginas = {}
            for produto in CATALOGO:
                corpo = (
                    f"<h2>{html.escape(produto['nome'])}</h2>"
                    f"<p>{html.escape(produto['descricao'])}</p>"
                    f'<p class="preco">{_preco(produto["preco_centavos"])}</p>'
                    f'<p>Categoria: <a href="{produto["categoria"]}.html">'
                    f'{produto["categoria"]}</a></p>'
                    f'<button type="button" data-adicionar="{produto["id"]}">'
                    "Adicionar ao carrinho local</button>"
                )
                paginas[f"produto-{produto['id']}.html"] = self._layout(
                    produto["nome"], corpo)
            return paginas
        if passo == "assets":
            css = (
                ":root { --destaque: " + cfg["cor_destaque"] + "; }\n"
                "body { font-family: system-ui, sans-serif; margin: 2rem; }\n"
                "header h1 { color: var(--destaque); }\n"
                ".produto { border: 1px solid #ccc; border-radius: 8px; "
                "padding: 1rem; margin: 1rem 0; }\n"
                ".preco { font-weight: 700; color: var(--destaque); }\n"
            )
            js = (
                "// Loja local: carrinho e pesquisa só no navegador, sem rede.\n"
                "const carrinho = JSON.parse("
                "localStorage.getItem('carrinho-local') || '[]');\n"
                "document.querySelectorAll('[data-adicionar]')"
                ".forEach((botao) => {\n"
                "  botao.addEventListener('click', () => {\n"
                "    carrinho.push(botao.dataset.adicionar);\n"
                "    localStorage.setItem('carrinho-local', "
                "JSON.stringify(carrinho));\n"
                "    botao.textContent = 'No carrinho (' + carrinho.length + ')';\n"
                "  });\n});\n"
                "const pesquisa = document.querySelector('[data-pesquisa]');\n"
                "if (pesquisa) {\n"
                "  pesquisa.addEventListener('input', () => {\n"
                "    const termo = pesquisa.value.toLowerCase();\n"
                "    document.querySelectorAll('.produto').forEach((cartao) => {\n"
                "      cartao.style.display = cartao.textContent"
                ".toLowerCase().includes(termo) ? '' : 'none';\n"
                "    });\n  });\n}\n"
            )
            return {"assets/estilo.css": css, "assets/loja.js": js}
        raise ErroTarefaLonga(f"passo sem gerador: {passo}")

    # ----------------------------------------------------- verificação
    def verificar(self) -> dict:
        """Verifica o resultado relendo o disco; devolve a evidência."""
        return verificar_loja(self.raiz, config=self._estado["config"])

    def _executar_verificacao(self) -> dict:
        hook = self.hooks.get("antes_verificacao")
        if hook:
            hook({"passo": "verificacao", "workspace": str(self.raiz)})
        evidencia = self.verificar()
        if evidencia["ok"]:
            texto = json.dumps(evidencia, ensure_ascii=False, indent=2,
                               sort_keys=True) + "\n"
            # O relatório é evidência gerada; pode ser regerado em reparos.
            destino = self._caminho_confinado(RELATORIO)
            self._escrever_atomico(destino, texto)
            evidencia = {**evidencia,
                         "arquivos": {**evidencia["arquivos"],
                                      RELATORIO: _sha256(texto)}}
        return evidencia

    # -------------------------------------------------------- execução
    def _hook(self, nome: str, evento: dict) -> None:
        hook = self.hooks.get(nome)
        if hook:
            hook(evento)

    def _executar_passo(self, passo: str) -> dict:
        """Executa um passo com recuperação limitada; devolve o registo."""
        dados = self._estado["passos"][passo]
        ultimo_erro = None
        for tentativa in range(1, self.max_tentativas + 1):
            dados["tentativas"] += 1
            try:
                self._hook("antes_passo", {"passo": passo,
                                           "tentativa": tentativa,
                                           "workspace": str(self.raiz)})
                if passo == "verificacao":
                    evidencia = self._executar_verificacao()
                    if not evidencia["ok"]:
                        dados["estado"] = "verificacao_falhou"
                        dados["erro"] = "; ".join(
                            c["nome"] for c in evidencia["verificacoes"]
                            if not c["ok"])
                        self._estado["evidencia"] = evidencia
                        self._salvar_checkpoint()
                        return dados
                    dados["arquivos"] = {RELATORIO:
                                         evidencia["arquivos"][RELATORIO]}
                    self._estado["evidencia"] = evidencia
                else:
                    arquivos = {}
                    for relativo, conteudo in self._gerar(passo).items():
                        arquivos[relativo] = self._escrever_gerado(
                            relativo, conteudo)
                    dados["arquivos"] = arquivos
                dados["estado"] = "concluido"
                dados["execucoes"] += 1
                dados["fingerprint"] = self._fingerprint(passo)
                dados["erro"] = None
                self._registar("passo_concluido", passo)
                self._salvar_checkpoint()
                self._hook("apos_passo", {"passo": passo,
                                          "workspace": str(self.raiz)})
                return dados
            except (ConflitoArquivo, ConfinamentoError):
                raise  # não é transitório: repetir não resolve
            except KeyboardInterrupt:
                raise
            except Exception as exc:  # falha transitória: recuperação limitada
                ultimo_erro = exc
                dados["erro"] = f"{type(exc).__name__}: {exc}"[:500]
                self._registar("passo_falhou",
                               f"{passo} tentativa {tentativa}: {dados['erro']}")
                self._salvar_checkpoint()
        dados["estado"] = "falhou"
        dados["erro"] = f"{type(ultimo_erro).__name__}: {ultimo_erro}"[:500]
        self._salvar_checkpoint()
        return dados

    def _resultado(self, status: str, aviso: str | None = None,
                   orientacoes: list | None = None) -> dict:
        return {
            "status": status,
            "concluida": status == "concluida",
            "workspace": str(self.raiz),
            "config": dict(self._estado["config"]),
            "passos": [
                {"id": passo,
                 "estado": self._estado["passos"][passo]["estado"],
                 "execucoes": self._estado["passos"][passo]["execucoes"],
                 "tentativas": self._estado["passos"][passo]["tentativas"],
                 "arquivos": sorted(
                     self._estado["passos"][passo].get("arquivos") or {}),
                 "erro": self._estado["passos"][passo].get("erro")}
                for passo in PASSOS
            ],
            "orientacoes_aplicadas": orientacoes
            if orientacoes is not None
            else list(self._estado["orientacoes_aplicadas"]),
            "interrupcao": self._estado.get("interrupcao"),
            "aviso": aviso,
            "evidencia": self._estado.get("evidencia"),
            "checkpoint": str(self._dir_estado / CHECKPOINT),
        }

    def executar(self, limite_passos: int | None = None) -> dict:
        """Executa/retoma até concluir, interromper, pausar ou falhar.

        ``limite_passos`` executa no máximo N passos nesta chamada e
        devolve ``pausada`` (útil para fatias de trabalho); sem limite,
        vai até ao fim. Conclusão (``concluida``) só após o passo de
        verificação passar com evidência relida do disco.
        """
        # Recarrega do disco: outra instância pode ter orientado/interrompido.
        self._estado = self._carregar_ou_criar_estado()
        aviso_retomada = None
        anterior = self._estado.get("interrupcao") or {}
        if self._estado["status"] == "interrompida" and anterior \
                and not anterior.get("reconhecida_na_retomada"):
            anterior["reconhecida"] = True
            anterior["reconhecida_na_retomada"] = True
            anterior["retomada_em"] = time.time()
            feitos = [p for p in PASSOS
                      if self._estado["passos"][p]["estado"] == "concluido"]
            aviso_retomada = (
                f"Fui interrompida ({anterior.get('motivo', 'sem motivo')}). "
                "Reconheço a interrupção e retomo do checkpoint, sem repetir "
                f"os passos já concluídos: {', '.join(feitos) or 'nenhum'}.")
            self._registar("retomada_apos_interrupcao", aviso_retomada)

        # Passos marcados concluídos mas com ficheiros alterados/ausentes
        # ou configuração nova não são saltados: são invalidados.
        for passo in PASSOS:
            if self._estado["passos"][passo]["estado"] == "concluido" \
                    and not self._passo_ainda_valido(passo):
                self._invalidar_a_partir_de(
                    passo, "evidência no disco não confere com o checkpoint")
                break
        self._estado["status"] = "em_execucao"
        self._salvar_checkpoint()

        executados = 0
        reparos = 0
        orientacoes_nesta_execucao: list[dict] = []
        iteracoes = 0
        try:
            while True:
                iteracoes += 1
                if iteracoes > 200:  # trava contra invalidações em ciclo
                    self._estado["status"] = "falhou"
                    self._salvar_checkpoint()
                    return self._resultado(
                        "falhou", "limite interno de iterações atingido",
                        orientacoes_nesta_execucao)

                # Ponto seguro 1: steering antes de decidir o próximo passo.
                orientacoes_nesta_execucao.extend(self._aplicar_steering())

                # Ponto seguro 2: interrupção pedida (por hook/outra instância).
                pendente = self._interrupcao_pendente()
                if pendente is not None:
                    feitos = [p for p in PASSOS if
                              self._estado["passos"][p]["estado"] == "concluido"]
                    self._estado["interrupcao"] = {
                        **pendente, "reconhecida": True,
                        "reconhecida_na_retomada": False,
                        "passos_concluidos": feitos,
                    }
                    self._estado["status"] = "interrompida"
                    aviso = (
                        f"Interrupção reconhecida ({pendente.get('motivo')}). "
                        "Parei num ponto seguro com o checkpoint salvo após: "
                        f"{', '.join(feitos) or 'nenhum passo'}. A retomada "
                        "continua daqui sem repetir o que está concluído.")
                    self._registar("interrompida", aviso)
                    self._salvar_checkpoint()
                    return self._resultado("interrompida", aviso,
                                           orientacoes_nesta_execucao)

                proximo = next(
                    (p for p in PASSOS
                     if self._estado["passos"][p]["estado"] != "concluido"),
                    None)
                if proximo is None:
                    # Todos os passos concluídos, incluindo verificação com
                    # evidência: só agora se declara conclusão.
                    self._estado["status"] = "concluida"
                    self._registar("concluida", "verificação aprovada")
                    self._salvar_checkpoint()
                    return self._resultado("concluida", aviso_retomada,
                                           orientacoes_nesta_execucao)
                if limite_passos is not None and executados >= limite_passos:
                    self._estado["status"] = "pausada"
                    self._salvar_checkpoint()
                    return self._resultado(
                        "pausada",
                        aviso_retomada or "Pausa por limite de passos; "
                        "checkpoint salvo para retomar.",
                        orientacoes_nesta_execucao)

                dados = self._executar_passo(proximo)
                executados += 1

                if dados["estado"] == "falhou":
                    self._estado["status"] = "falhou"
                    self._salvar_checkpoint()
                    return self._resultado(
                        "falhou",
                        f"Passo {proximo} falhou após "
                        f"{self.max_tentativas} tentativa(s): {dados['erro']}",
                        orientacoes_nesta_execucao)
                if dados["estado"] == "verificacao_falhou":
                    if reparos >= self.max_reparos:
                        self._estado["status"] = "verificacao_falhou"
                        self._salvar_checkpoint()
                        return self._resultado(
                            "verificacao_falhou",
                            "A verificação do resultado falhou e os reparos "
                            f"limitados ({self.max_reparos}) esgotaram-se; "
                            "a tarefa NÃO está concluída. Ver evidência.",
                            orientacoes_nesta_execucao)
                    reparos += 1
                    afetado = _passo_afetado_pela_verificacao(
                        self._estado.get("evidencia") or {})
                    self._registar("reparo_verificacao",
                                   f"ciclo {reparos}: regenerar desde {afetado}")
                    dados["estado"] = "pendente"
                    self._invalidar_a_partir_de(
                        afetado, "reparo após verificação falhada")
                    self._salvar_checkpoint()
        except KeyboardInterrupt:
            feitos = [p for p in PASSOS
                      if self._estado["passos"][p]["estado"] == "concluido"]
            self._estado["interrupcao"] = {
                "id": uuid.uuid4().hex, "motivo": "interrupção por teclado",
                "origem": "teclado", "ts": time.time(), "reconhecida": True,
                "reconhecida_na_retomada": False, "passos_concluidos": feitos,
            }
            self._estado["status"] = "interrompida"
            aviso = ("Interrupção por teclado reconhecida. Checkpoint salvo "
                     f"após: {', '.join(feitos) or 'nenhum passo'}; a retomada "
                     "continua daqui sem repetir o concluído.")
            self._registar("interrompida", aviso)
            self._salvar_checkpoint()
            return self._resultado("interrompida", aviso,
                                   orientacoes_nesta_execucao)
        except ErroTarefaLonga as exc:
            self._estado["status"] = "falhou"
            self._registar("falhou", str(exc))
            self._salvar_checkpoint()
            return self._resultado("falhou", str(exc),
                                   orientacoes_nesta_execucao)


def _passo_afetado_pela_verificacao(evidencia: dict) -> str:
    """Mapeia a primeira verificação falhada para o passo a regenerar."""
    for check in evidencia.get("verificacoes") or []:
        if check.get("ok"):
            continue
        nome = check.get("nome", "")
        if nome.startswith("catalogo"):
            return "catalogo"
        if nome.startswith("assets") or nome.startswith("sem_rede"):
            return "assets"
        if nome.startswith("celulares"):
            return "pagina_celulares"
        if nome.startswith("tablets"):
            return "pagina_tablets"
        if nome.startswith("produto"):
            return "paginas_produto"
        return "pagina_inicial"
    return "pagina_inicial"


def verificar_loja(workspace, config: dict | None = None) -> dict:
    """Verificação independente: relê a loja do disco e devolve evidência.

    Não confia em memória do executor: lê catálogo e páginas, confere
    conteúdo esperado, resolve todos os links internos (existentes e
    confinados ao workspace) e rejeita qualquer referência de rede.
    """
    raiz = Path(workspace).expanduser().resolve()
    cfg = {**_CONFIG_PADRAO, **(config or {})}
    verificacoes: list[dict] = []

    def check(nome: str, ok: bool, detalhe: str = "") -> bool:
        verificacoes.append({"nome": nome, "ok": bool(ok),
                             "detalhe": detalhe[:300]})
        return bool(ok)

    def ler(relativo: str) -> str | None:
        caminho = raiz / relativo
        if caminho.is_symlink() or not caminho.is_file():
            return None
        if raiz not in caminho.resolve().parents:
            return None
        return caminho.read_text(encoding="utf-8", errors="replace")

    # Catálogo
    catalogo_texto = ler("dados/catalogo.json")
    produtos = []
    if catalogo_texto is None:
        check("catalogo_existe", False, "dados/catalogo.json ausente")
    else:
        try:
            produtos = json.loads(catalogo_texto).get("produtos") or []
            ids = [p.get("id") for p in produtos]
            check("catalogo_conteudo",
                  ids == [p["id"] for p in CATALOGO],
                  f"{len(produtos)} produtos no catálogo")
        except ValueError as exc:
            check("catalogo_conteudo", False, f"JSON inválido: {exc}")

    # Páginas e conteúdo
    paginas = ["index.html", "celulares.html", "tablets.html"] + [
        f"produto-{p['id']}.html" for p in CATALOGO]
    conteudos = {}
    for pagina in paginas:
        conteudos[pagina] = ler(pagina)
    check("paginas_existem", all(v is not None for v in conteudos.values()),
          "ausentes: " + ", ".join(p for p, v in conteudos.items() if v is None))

    def contem(pagina: str, trecho: str) -> bool:
        return conteudos.get(pagina) is not None and trecho in conteudos[pagina]

    nome_html = html.escape(cfg["nome_loja"])
    check("pagina_inicial_conteudo",
          contem("index.html", nome_html)
          and contem("index.html", 'href="celulares.html"')
          and contem("index.html", 'href="tablets.html"'),
          "nome da loja e links para as categorias")
    for categoria in ("celulares", "tablets"):
        itens = [p for p in CATALOGO if p["categoria"] == categoria]
        check(f"{categoria}_conteudo",
              all(contem(f"{categoria}.html", html.escape(p["nome"]))
                  and contem(f"{categoria}.html", _preco(p["preco_centavos"]))
                  for p in itens),
              f"{len(itens)} produtos com nome e preço")
    check("produto_conteudo",
          all(contem(f"produto-{p['id']}.html", html.escape(p["nome"]))
              and contem(f"produto-{p['id']}.html",
                         _preco(p["preco_centavos"]))
              and contem(f"produto-{p['id']}.html",
                         f'href="{p["categoria"]}.html"')
              for p in CATALOGO),
          "cada produto com nome, preço e volta à categoria")

    # Assets
    css, js = ler("assets/estilo.css"), ler("assets/loja.js")
    check("assets_conteudo",
          css is not None and cfg["cor_destaque"] in css
          and js is not None and "carrinho-local" in js,
          "CSS com cor de destaque e JS do carrinho local")

    # Sem rede / sem placeholders em tudo o que é gerado
    gerados = {p: c for p, c in conteudos.items() if c is not None}
    if css is not None:
        gerados["assets/estilo.css"] = css
    if js is not None:
        gerados["assets/loja.js"] = js
    if catalogo_texto is not None:
        gerados["dados/catalogo.json"] = catalogo_texto
    proibido = re.compile(
        r"https?://|//[a-z0-9.-]+\.[a-z]{2,}|fetch\s*\(|XMLHttpRequest|"
        r"WebSocket|lorem ipsum|\bTODO\b", re.IGNORECASE)
    ofensores = [p for p, c in gerados.items() if proibido.search(c)]
    check("sem_rede_nem_placeholders", not ofensores,
          "ofensores: " + ", ".join(ofensores))

    # Links internos: todos resolvem dentro do workspace e existem
    total_links, links_maus = 0, []
    for pagina, conteudo in conteudos.items():
        if conteudo is None:
            continue
        parser = _LinksParser()
        parser.feed(conteudo)
        for link in parser.links:
            if link.startswith("#"):
                continue
            partes = urlsplit(link)
            if partes.scheme or partes.netloc:
                links_maus.append(f"{pagina} -> {link} (externo)")
                continue
            total_links += 1
            alvo_rel = unquote(partes.path)
            alvo = (raiz / Path(pagina).parent / alvo_rel).resolve()
            if raiz not in alvo.parents or not alvo.is_file():
                links_maus.append(f"{pagina} -> {link}")
    check("links_internos", not links_maus and total_links > 0,
          f"{total_links} links internos verificados"
          + ("; maus: " + "; ".join(links_maus[:5]) if links_maus else ""))

    arquivos = {rel: _sha256(texto) for rel, texto in sorted(gerados.items())}
    return {
        "ok": all(c["ok"] for c in verificacoes),
        "verificacoes": verificacoes,
        "arquivos": arquivos,
        "total_links_internos": total_links,
        "total_produtos": len(produtos),
        "workspace": str(raiz),
    }


def executar_loja_local(workspace, **kwargs) -> dict:
    """Atalho: cria a tarefa e executa/retoma até ao fim."""
    return TarefaLongaLojaLocal(workspace, **kwargs).executar()
