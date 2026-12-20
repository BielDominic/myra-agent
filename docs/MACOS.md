# Myra no macOS (MacBook) — instalação e uso

Guia em português. English: [MACOS.en.md](MACOS.en.md).

O backend da Myra roda no macOS. O que era só-Windows (listar/focar
janelas por título) devolve um erro claro no Mac em vez de derrubar o
programa; mouse/teclado/screenshot funcionam com as permissões do macOS
abaixo. Nada aqui usa PowerShell nem pacotes só-Windows (pywin32,
PyGetWindow, keyboard ficam fora do caminho Mac por marcadores de
plataforma nos requirements).

## 1. Pré-requisitos

- **Python 3.11 ou mais novo**: https://www.python.org/downloads/macos/
  ou, com Homebrew, `brew install python@3.12`.
  Atenção: o `/usr/bin/python3` que vem no macOS pode ser só um stub que
  pede o Xcode Command Line Tools — o `setup.sh` detecta e avisa.
- **Ollama** (grátis, modelo local): https://ollama.com/download ou
  `brew install ollama`. Sem ele, conversa e hey_myra (voz) não funcionam;
  arquivos, rotinas, memória e busca local funcionam.
- **Git** (recomendado): clonar evita a quarentena do Gatekeeper.

## 2. Baixar e instalar

```bash
git clone <url-do-repositorio> myra-agent
cd myra-agent
./setup.sh
```

Opções: `./setup.sh --vision` (OCR/controle de PC, pesado),
`--audio` (transcrição local de áudio), `--browser` (Chromium do
Playwright), `--pull-model` (baixa o modelo de conversa do Ollama).

O setup cria `.venv/` na pasta do projeto e instala só ali dentro:
dependências core + leitura de documentos (pypdf). Nada vai para o
Python do sistema.

### Se baixou o ZIP pelo navegador (Gatekeeper/quarentena)

Arquivos baixados ganham o atributo `com.apple.quarantine` e o macOS
pode bloquear scripts/apps. Opções, da mais limpa à mais direta:

1. Clonar com `git clone` (sem quarentena).
2. Remover a quarentena só desta pasta:
   `xattr -dr com.apple.quarantine .` (ou `./setup.sh --fix-quarantine`).
3. Clicar com o botão direito no arquivo > **Abrir** (para apps).

## 3. Iniciar

```bash
./start.sh            # sobe Ollama (se instalado) + backend em 127.0.0.1:8000
./start.sh --check    # só diagnóstico
.venv/bin/python scripts/doctor.py   # diagnóstico completo
```

Dados do usuário (memória, configurações, workspace, token local) ficam
em `~/Library/Application Support/MYRA`, fora do repositório. Cada
usuário começa do zero, sem chaves de outra pessoa.

O widget flutuante (Tauri) é compilado a partir de `src-tauri/` e exige
Rust + Xcode Command Line Tools no Mac (`cargo tauri build`); ainda não
há um `.app` assinado/notarizado publicado — sem assinatura, o Gatekeeper
exige botão direito > Abrir na primeira vez. O backend e as funções
locais não dependem do widget.

## 4. Permissões do macOS

Em **Ajustes do Sistema > Privacidade e Segurança**, conceda ao
Terminal (ou ao app que roda a Myra):

| Permissão | Para quê |
|---|---|
| Microfone | hey_myra (chamada de voz) |
| Acessibilidade | Mouse e teclado (pyautogui) |
| Gravação de Tela | Screenshot e contexto de tela |
| Automação | Controlar outros apps (o macOS pergunta por app) |

Sem a permissão, a função correspondente devolve erro explicando o que
conceder — o resto da Myra continua funcionando.

## 5. Problemas comuns

- **`python3` pede Xcode / versão antiga** → instale Python 3.11+ (passo 1)
  e rode `./setup.sh` de novo.
- **`./setup.sh: Permission denied`** → `chmod +x setup.sh start.sh`
  (ZIPs às vezes perdem o bit executável).
- **Backend sobe mas a conversa falha** → Ollama parado ou sem modelo:
  `ollama serve` e `ollama pull qwen2.5:3b-instruct-q5_K_M`.
- **Mouse/teclado/tela negados** → permissões do passo 4; depois de
  conceder, feche e reabra o Terminal.
- **Diagnóstico geral** → `.venv/bin/python scripts/doctor.py --json`.

## Instalador .app/.dmg sem licença Apple (GitHub)

A Myra é publicada pelo GitHub justamente para não pagar a licença de
desenvolvedor da Apple. Por isso o `Myra.app`/`Myra.dmg` **não é
assinado nem notarizado** — e funciona para usuário novo assim:

1. Baixe `Myra.dmg` da release no GitHub e arraste **Myra** para Aplicativos.
2. Na **primeira abertura**, o macOS mostra o aviso do Gatekeeper
   ("desenvolvedor não identificado"). Clique com o **botão direito**
   no app > **Abrir** > **Abrir** de novo. Só precisa fazer uma vez.
   Se o botão não aparecer: Ajustes do Sistema > Privacidade e
   Segurança > "Abrir mesmo assim" ao lado do aviso da Myra.
3. Na primeira execução o app baixa/instala as dependências
   automaticamente (bootstrap com progresso em `/tmp/myra-bootstrap.log`);
   você não instala pacotes à mão. Sem Python 3.11+, ele abre a página
   oficial do Python e explica o passo seguinte.

Gerar localmente (Mac): `./scripts/build-macos-app.sh` cria
`dist/Myra.app`, `dist/Myra.dmg` e o checksum SHA-256. Validação final
é no MacBook do usuário — nenhum artefato é prometido sem existir.
