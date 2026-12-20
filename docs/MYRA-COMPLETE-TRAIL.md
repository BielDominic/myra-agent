# Myra — Trilha Completa (roadmap único e canónico)

> **Este é o documento canónico do projeto.** Objetivo, capacidades reais,
> estado de cada item, arquitetura, segurança, instalação, suporte e fases
> futuras vivem aqui — e só aqui. `docs/ROADMAP.md` apenas aponta para este
> ficheiro. Qualquer outro documento que divirja deste está desatualizado.
>
> **Regra de manutenção:** sempre que uma atividade terminar, marcar aqui
> como concluída **com evidência** (commit, PR ou teste). Nunca declarar
> "funciona" sem teste ou validação real.
>
> Última atualização: 2026-12-09 · Versão da Myra: **0.2.0**
> (`tasks/version.py` é a fonte única da versão) · Branch de trabalho:
> `novas-funcoes` · Fase 0 mergeada na `main` via PR #9 (`cf785d5`);
> continuação mergeada via PR #10 (`00ac9248`), PR #11 (`d1b507e`), PR #12, PR #13 e PR #14 (`86140959`).

## Legenda de estado

| Estado | Significado |
|---|---|
| ✅ **Funciona — testado** | Implementado e coberto por testes automatizados (ou validação real registada). |
| 🧪 **Validar na máquina** | Implementado e testado em ambiente de desenvolvimento; falta validação real no Windows/macOS do utilizador (hardware, permissões, contas reais). |
| 📋 **Planeado** | Desenhado/decidido, ainda não implementado. |
| ⛔ **Não agora** | Explicitamente fora do âmbito atual por decisão do dono do projeto. |

---

## 1. Objetivo

A **Myra** é uma agente pessoal de IA **local-first, autónoma e livre** que
corre no computador do próprio utilizador:

- conversa e executa tarefas reais em vários passos (navegador, ficheiros,
  código, e-mail, YouTube, rotinas, desktop);
- tem **controlo de teclado e rato e visão da tela** quando o utilizador
  concede essas permissões;
- usa **modelos locais via Ollama** por padrão — dados, memória e histórico
  ficam na máquina do utilizador;
- cada utilizador novo começa **do zero**: sem chaves, dados ou contas de
  outra pessoa; conectores só funcionam com as credenciais do próprio;
- o utilizador continua **no controlo**: ações sensíveis/destrutivas pedem
  aprovação, tudo pode ser pausado/cancelado/desfeito quando reversível, e
  os dados podem ser exportados ou apagados;
- é **honesta sobre limites**: se uma função precisa de configuração
  (modelo, microfone, conta), diz isso em vez de fingir;
- distribui-se pelo **GitHub**, sem depender de lojas nem de licenças pagas
  (nomeadamente sem licença Apple — ver §9).

**O que a Myra não é:** não é um serviço cloud, não tem capacidade ilimitada,
não age em contas que o utilizador não configurou, e não remove as próprias
salvaguardas. Modelos locais podem errar; por isso o ciclo verifica
resultados antes de declarar sucesso.

## 2. Identidade

- Nome: **Myra**. O botão de chamada de voz chama-se **"Hey Myra"**
  (não "Remira" — nome antigo, substituído).
- Identidade visual **preto e branco premium**, baseada na logo "M"
  prateado sobre preto (`docs/assets/myra-logo.png`, logo fixa
  versionada, sem gerador nem variantes); identidade
  roxa antiga removida do repositório.
- Fontes locais: **Michroma** (marca/títulos) + **Sora** (corpo), ambas
  SIL OFL 1.1 (ver [LIBRARIES.md](LIBRARIES.md)), coerentes em modo
  claro/escuro.
- Identidade canónica única em `tasks/identity.py` (nome, propósito,
  capacidades reais do registo, limites, privacidade, personalidade),
  usada em chat, planner, voz, Telegram, overlay e primeira execução, em
  pt-BR e en, com respostas determinísticas para "quem é você?" /
  "o que você sabe fazer?". ✅ (commit `cb9c642`)
- Interface multilíngue **pt-BR/en** com troca rápida persistente. ✅
  (commit `4f0f4c5`)

## 3. Capacidades reais hoje

O registo canónico de capacidades é o de `tasks/identity.py`, do qual
`docs/WELCOME.md`/`docs/WELCOME.en.md` são **gerados automaticamente**
(teste falha se uma função registada não aparecer nas boas-vindas).

### 3.1 Conversa, tarefas autónomas e execução

| Capacidade | Estado | Evidência / notas |
|---|---|---|
| Conversa com modelo local (Ollama), pt-BR/en | ✅ | `/v1/chat/completions`, roteamento central |
| Planner adaptativo multi-passo (observar → agir → verificar → recuperar) | ✅ | `tasks/simple_task.py`, `tasks/autonomy.py`; sucesso só com evidência |
| Persistência de tarefas (SQLite), pausa/retomada, retomada após crash | ✅ | `tasks/task_store.py`; validação com Ollama real em 2026-10-15 |
| Timeline/auditoria por tarefa | ✅ | `GET /task_timeline/{task_id}`, `/task_detalhe/{id}` |
| Fonte única de eventos de execução (fases reais, origem, SSE com replay, polling de reconciliação) | ✅ | `tasks/execution.py` (commit `d6e8738`); barra só chega a 100% em conclusão real |
| Controlos reais no widget: aprovar/recusar, pausar, continuar, cancelar, responder pendente, desfazer, copiar, repetir | ✅ | Só controlos válidos para o estado; confirmação em ações destrutivas |
| **Steering em tempo real**: orientar/corrigir durante a execução sem parar a tarefa | ✅ testado / 🧪 validar uso real | `tasks/steering.py` (commit `f439568`, `tests/test_steering_autonomia.py`); orientação entra no próximo ponto seguro como diretriz obrigatória |
| **Consciência de interrupção**: regista motivo/origem e retoma reconhecendo o que aconteceu, sem fingir | ✅ testado / 🧪 validar uso real | commit `f439568` |
| Memória estruturada local (preferência/projeto/decisão/tarefa/nota) com fonte e datas | ✅ | `/memory/remember`, `/memory/search`; consultada por planner e voz |
| Rotinas/lembretes recorrentes, notificações, resumo do dia | ✅ | `/routines`, `/notifications`, `/daily_summary` |
| Caixa de aprovações + undo de operações reversíveis | ✅ | `/approvals`, `/undo` |
| Backup/restauração sem segredos; exportar/apagar dados (reset) | ✅ | `/backup/export\|import`; memória/histórico começam vazios por utilizador |
| Multi-modelo local (estado, latência, falhas, baixar modelos Ollama) | ✅ | `/models/status\|record`, `/ollama/models\|pull` |
| Servidor MCP local com escopos e confirmação | ✅ | `python -m tasks.mcp_server`; execução/PC exigem flags + confirmação |
| Evals de referência | ✅ | `python evals/run_evals.py --dry-run` (6 tarefas; indentação corrigida) |
| Objetivos persistentes multi-dia (checkpoints com evidência, bloqueios, relatórios, conclusão só com evidência) | ✅ testado | `tasks/goals.py`, rotas `/goals*`, painel Objetivos no widget |
| Aprendizado com consentimento (off por padrão, conflito pendente, esquecer/explicar) + skills validadas/testadas em modo seco + consolidação de duplicatas reversível | ✅ testado | `tasks/learning.py`, rotas `/learning*` (incl. `/learning/consolidate*`) e `/skills*`; conflitos nunca fundidos em silêncio |
| Multiagentes locais (pesquisa/código/desktop/revisão, dependências, timeline única) | ✅ testado / 🧪 uso real | `tasks/multiagent.py` + `tasks/multiagent_executor.py`: executor real por papel ligado às ferramentas, escopos e aprovações; sem modelo/aprovação, `aguardando_*` honesto |
| Monitoramento proativo com limites (intervalo mínimo, teto diário, pausa global) | ✅ testado | `tasks/proactive.py`, rotas `/proactive/*` |
| Home Assistant (instância/token do utilizador, sensíveis com confirmação) | ✅ testado / 🧪 instância real | `tasks/home_assistant.py`, rotas `/home-assistant/*` |
| Contexto tela/reunião/documentos/microfone só com permissão expirável | ✅ testado | `tasks/context_sources.py`, rotas `/context/*` |
| Diagnóstico de suporte sem segredos + modelos de issue | ✅ testado | `tasks/support.py`, `/support/diagnostic`, `.github/ISSUE_TEMPLATE/` |
| Planejador geral de tarefas complexas | ✅ testado / 🧪 horas reais | `tasks/general_planner.py`, `POST /planner`: objetivo livre → passos verificáveis, escopos, checkpoints, steering, interrupção/retomada, aprovações, evidência por passo; painel ao vivo em Plataforma>Objetivos (passos/checkpoints/evidência, orientar/interromper, aprovar com id real, polling estado real) |
| Documentos locais com preview | ✅ testado | `tasks/local_documents.py`, `/documents*`: PPTX/XLSX/DOCX binários reais OOXML só stdlib + HTML/CSV/MD, confinados, preview na conversa; validado LibreOffice/leitores OOXML, 🧪 PowerPoint/Excel/Word reais |
| Tarefa complexa local verificada (loja celulares/tablets sem publicar) | ✅ testado / 🧪 horas reais | `tasks/long_task.py`, `/long-task/loja-local`: workspace confinado, checkpoints, steering, interrupção/retomada, conclusão só com verificação |

### 3.2 Navegador, web e YouTube

| Capacidade | Estado | Notas |
|---|---|---|
| Pesquisa web e leitura de páginas (Chrome via CDP, perfil da Myra) | 🧪 | Ferramentas `browser_*` preservadas, sem extensão; validar instalada |
| Navegador CDP sem extensão (perfil próprio persistente, login uma vez) | 🧪 | Perfil pessoal opcional com limitação honesta; validar com Chrome real instalado |
| YouTube: buscar, transcrever, resumir, perguntar, guardar transcrições | ✅ | `yt-dlp` + `youtube-transcript-api`; plugin de transcrição um-clique (ver §7) |
| Conectores gratuitos sem chave: RSS, Wikipedia, OpenStreetMap, GitHub público, Ollama | ✅ | `/connectors/status\|rss\|wikipedia\|osm` |

### 3.3 Desktop: teclado, rato e visão da tela

| Capacidade | Estado | Notas |
|---|---|---|
| Mover/clicar rato, duplo clique, clique direito, scroll | 🧪 | `computer/controller.py` (PyAutoGUI); requer display |
| Digitar, teclas, hotkeys | 🧪 | idem; `keyboard` só Windows |
| Screenshot e análise de tela (visão local `llm-eyes`, porta 8081) | 🧪 | `/screenshot`, `/see` |
| Listar/focar janelas, janela ativa | 🧪 | `computer/windows.py`; `PyGetWindow` só Windows |
| Localização visual por descrição (`vision_locate/click/type`, fuzzy + fallback LLM, OCR) | 🧪 | FASE 25; não é garantia universal — validar coordenadas em runtime; problemas conhecidos no CHANGELOG |
| Contexto de tela sob demanda, só após confirmação explícita a cada pedido | ✅ | `/screen_context` |
| Overlay visual (FASE 27) | ✅ testado / 🧪 validar uso real | Janela transparente, estados, SSE `/task_events` |
| Controlo de PC no macOS (acessibilidade/gravação de tela) | 🧪 | Permissões do macOS necessárias; ver `docs/MACOS.md` (frente própria) |

> Historicamente a Myra já teve controlo de teclado/rato e visão da tela na
> máquina do dono; o estado 🧪 significa que cada nova versão precisa de
> revalidação na máquina real antes de ser declarada pronta para outros.

### 3.4 Ficheiros, documentos e código

| Capacidade | Estado | Notas |
|---|---|---|
| Workspace: listar/ler/escrever/mover/apagar/criar pastas/pesquisar | ✅ | Contenção de caminhos testada (`caminho_no_workspace`, 20 testes) |
| Leitura real de PDF (páginas, tabelas prováveis, OCR de digitalizado), DOCX/PPTX/XLSX (OOXML sem dependência), CSV/TSV, TXT/MD/JSON/código, imagens (OCR/visão), áudio (transcrição local) | ✅ | `tasks/file_reader.py` (commit `ede746d`); `/files/read\|upload\|ask\|formats`; resumo e perguntas **com fontes** (página/slide/planilha/trecho) |
| Busca em documentos locais com fontes | ✅ | `/knowledge/search` |
| Código: gerar/explicar/revisar/refatorar/testar/documentar, SQL/regex, lint, métricas, executar Python | ✅ | `tools/codeagent.py`; código gerado é não confiável até revisão |
| Tabelas/gráficos/timelines (texto/HTML) | ✅ | `tools/visuals_core.py` |
| Notas de reunião (transcrição → resumo + ações) | ✅ | `/meeting/notes` |
| Área de transferência inteligente (resumir/corrigir/traduzir/virar tarefa) | ✅ | `/clipboard/transform` |

### 3.5 Voz — "Hey Myra"

| Capacidade | Estado | Notas |
|---|---|---|
| Botão de chamada **Hey Myra**: conversa por voz em tempo real, transcrição ao vivo, envio automático após silêncio, barge-in (interromper falando) | 🧪 | Web Speech API (STT) + `speechSynthesis` (TTS), gratuitos e sem chave; validar microfone/voz pt-BR no Windows e no macOS |
| Pedidos de ação por voz usam as ferramentas reais | ✅ testado / 🧪 | `POST /remira/stream` (SSE) — rota interna mantém nome antigo; `/remira/turn` disponível |
| STT/TTS 100% locais (faster-whisper/whisper.cpp + Piper) | ✅ backend testado / 🧪 validar voz real | `tasks/voice_local.py` + rotas `/hey-myra/voice-local/status\|transcribe\|synthesize`; estado honesto sem motor instalado, Web Speech como reserva; modelos gratuitos, download único, depois offline |

### 3.6 E-mail, Telegram e remoto

| Capacidade | Estado | Notas |
|---|---|---|
| Gmail IMAP/SMTP: listar/ler/buscar/enviar/responder/marcar/mover/apagar | 🧪 | Credenciais do próprio utilizador (senha de app); confirmar antes de enviar/apagar |
| **Telegram por utilizador**: cada um cria o **seu** bot no @BotFather, cola o token (guardado só localmente, `0600`, nunca devolvido pela API), pareia só a sua conta com código de uso único; terceiros ignorados; revogar/trocar token | ✅ testado / 🧪 bot real | Commit `d6e8738`; ninguém usa o bot de outra pessoa |
| API remota autenticada + app iOS (status/tarefa/cancelar) | 🧪 | Token remoto do utilizador; validação em aparelho pendente |
| Google Calendar/Drive | 📋/🧪 | Exigem OAuth do utilizador; aparecem desconectados até configurar — estado nunca fingido |

### 3.7 Interface: chat, widget e mascote

| Capacidade | Estado | Notas |
|---|---|---|
| Chat na interface própria MYRA Desktop com identidade P&B | 🧪 | Sem OpenWebUI/Docker |
| Plataforma "MYRA Desktop" (Chat/Atividades/Projetos/Code Studio/Multiagentes/Música/Biblioteca) | ✅ integrada / 🧪 validar Windows | Fonte da branch `plataforma-myra-desktop` integrada em `src/desktop.*` + janela `desktop` no mesmo Tauri; auth local injetada (causa do "Biblioteca indisponível" era 401 sem token), catálogo/instalação reais, rotas de compatibilidade em `tasks/routes_platform.py`, botão topo widget, telefone só ícone, PT/EN, P&B responsivo. Ver [PLATAFORMA-MYRA-DESKTOP.md](PLATAFORMA-MYRA-DESKTOP.md) |
| Widget Tauri (`src/` + `src-tauri/`), always-on-top sem roubar foco | 🧪 | Modos minimizado (mascote + engrenagens) e expandido |
| **Mascote/Orb novo**: motor vetorial **open-mascot-studio (MIT)** vendorizado em `src/vendor/open-mascot` com licença; 15 expressões/11 movimentos mapeados a estados reais (ociosa, ouvindo, pensando, executando, aguardando aprovação, pausada, sucesso, erro, dormindo); olhos seguem o cursor global (Windows/macOS); personalização com prévia ao vivo; clique/duplo clique/clique direito com ações rápidas | ✅ testado / 🧪 validar na máquina | Commit `4df6805`; Orb WebGL antigo fica no repo sem carregar, para reversão |
| Pílula do widget com transparência total ao redor (sem retângulo visível) | 🧪 | Visual aprovado; garantir transparência real no Windows/macOS |
| Falar/digitar com a Myra no próprio widget; avisos no mascote (aprovação/fim/erro); arrastar ficheiro sobre o mascote; histórico curto com desfazer | 🧪 | Aprovado e implementado na frente do widget; validar UX real |
| Painéis de funções ligados a rotas reais (Biblioteca, Conectores, Aprovações, Notificações, Memória, Saúde, Documentos) | ✅ | Sem funções fictícias: painel sem backend não existe |
| Responsividade (telemóvel/TV/Mac/Windows, várias resoluções, claro/escuro, contraste) | 🧪 | Verificação contínua; validar em dispositivos reais |
| Código na conversa com preview ao vivo (estilo Codex/Manus) e aba Mira ampliada | ✅ testado / 🧪 validar UX | commit `1435ca5`: `/code/panel`, `/code/preview` interativo em iframe sandbox, editor expandido, passos reais sem animação falsa |

### 3.8 Primeira execução, boas-vindas e termos

| Capacidade | Estado | Notas |
|---|---|---|
| Assistente de primeira execução (idioma, modelo local, permissões, conectores opcionais, privacidade; pode saltar e usar só local) | ✅ | Commit `38db519` |
| Boas-vindas em **pop-up** na primeira vez e a cada atualização (versão + funções do registo real, pt-BR/en; fechar não repete até à próxima) | ✅ | Commit `4df6805`; `docs/WELCOME.md` gerado do registo |
| **Termos de Uso e Consentimento** completos em linguagem simples (uso local, privacidade, permissões, automação/aprovações, conectores, plugins/licenças, modelos, limites sem garantia, atualização/rollback, exportar/apagar); aceite registado por versão; novo aceite se os termos mudarem | ✅ testado / 🧪 rever texto final | `tests/test_terms_welcome.py` |
| Botão de atualização na interface (ver §9) | ✅ testado / 🧪 canal real | Commit `38db519` |

## 4. Segurança e permissões

Detalhe em [SECURITY.md](SECURITY.md). Resumo canónico:

- **Autenticação local obrigatória por padrão**: `MYRA_AUTH_MODE=enforce`,
  bind `127.0.0.1:8000`, CORS só para origens locais/Tauri conhecidas.
  Token gerado **fora do repositório** (`%LOCALAPPDATA%\Myra\local_token`
  no Windows, `~/.local/share/myra/local_token` no Linux/macOS equivalente),
  nunca em docs/issues/chats. ✅ (commits `9da449f`, `d8e7454`)
- **Escopos de token**: leitura/escrita/execução/PC
  (`MYRA_READ_TOKEN` etc.); nenhum substitui o token principal. Bridge e
  `/remote/v1/*` têm autenticação própria.
- Bind não-loopback com autenticação desligada é **recusado** na arranque.
  Backend em loopback; bind externo só com auth enforce.
- **Segredos fora da árvore**: scanning no GitHub
  (`.github/workflows/secret-scanning.yml`); segredo que entrou no Git é
  considerado comprometido — rotacionar primeiro. ✅ (commit `d866965`)
- Ações sensíveis/destrutivas pedem **aprovação**; operações reversíveis
  têm **undo**; contexto de tela exige confirmação a cada pedido.
- Plugins declaram **escopos antes de instalar**; importação de pasta/zip
  não executa código; hash SHA-256 verificado (ver §7).
- MCP: leitura liberada; execução e PC exigem flags explícitas +
  confirmação.
- Paridade funcional é regra: nenhuma função existente pode ser perdida em
  refatorações de segurança/organização.

## 5. Arquitetura

Detalhe em [ARCHITECTURE.md](ARCHITECTURE.md); inventário de ferramentas em
[TOOLS.md](TOOLS.md).

```text
Utilizador ── chat / widget + mascote / voz Hey Myra / Telegram próprio / iOS
                    │
        FastAPI backend (agent.py, 127.0.0.1:8000, token local)
          ├── planner (tasks/simple_task.py) ── Ollama (11434, modelo local)
          ├── execução/eventos (tasks/execution.py, steering.py, task_store.py)
          ├── ferramentas: navegador (Chrome via CDP, sem extensão),
          │   desktop (computer/: rato/teclado/screenshot/janelas/visão),
          │   ficheiros/documentos, código, e-mail, YouTube, conectores
          ├── plugins (catálogo, instalação um-clique, rollback)
          └── visão local llm-eyes (127.0.0.1:8081)
Persistência: SQLite (tarefas, bridge) + JSON na pasta de dados do utilizador
```

| Componente | Responsabilidade |
|---|---|
| `agent.py` | App FastAPI e rotas (monolítico por decisão: extração em routers adiada por risco; paridade de rotas travada por teste) |
| `tasks/` | Planner, autonomia, execução/steering, memória, plugins, conectores, identidade, versão |
| `computer/` | Controlo de desktop, screenshot, janelas, localização visual |
| `src/` + `src-tauri/` | Widget oficial Tauri + mascote open-mascot |
| `clients/` | iOS, widgets antigos |
| `tools/` | Removido (wrappers OpenWebUI) |
| `requirements/` | Dependências por grupo/plataforma (ver [LIBRARIES.md](LIBRARIES.md)) |
| `tests/` + `evals/` | Testes automatizados e tarefas de referência |

Portas padrão: backend **8000**, visão **8081**, Ollama **11434**,
Sem porta de interface web. Não expor à rede
pública.

## 6. Interfaces

- **Chat** — conversa, tarefas, código e resultados; identidade P&B,
  pt-BR/en.
- **Widget + mascote** — presença sempre visível, estado real da execução,
  controlos, aprovações, Hey Myra/digitar rápido, configurações completas
  (Biblioteca, Conectores, Aprovações, Notificações, Memória, Saúde,
  Documentos, atualização, termos).
- **Voz (Hey Myra)** — chamada em tempo real com transcrição e interrupção.
- **Telegram** — bot **do próprio utilizador** (ver §3.6).
- **API local** — rotas autenticadas + `/v1/chat/completions`
  (compatível OpenAI) + MCP local.
- **iOS/remoto** — API remota autenticada (🧪 validar em aparelho).

## 7. Plugins e conectores

- **Biblioteca real de plugins gratuitos** (`/plugins/catalog|install|import`,
  desinstalar/rollback, SHA-256, escopos antes de instalar). ✅
  (commits `b5ecb84`, `7b36aa1`; `tests/test_plugin_library.py`)
- **Instalação um-clique para leigos**: deteta, baixa e configura
  dependências (pacotes Python, Ollama + modelo, Docker, ffmpeg, pasta de
  notas), guia em linguagem simples quando precisa da conta do utilizador
  (ex.: Instagram/Home Assistant), **testa de verdade** e só marca pronto
  quando funciona; falha mostra erro claro, corrigir/tentar de novo e
  rollback. ✅ testado / 🧪 validar instalações reais
- Catálogo inclui: transcrição do YouTube, autopostagem no Instagram
  (API oficial, conta do utilizador), vídeo/foto, monitores de preço/voo.
- **Conectores**: gratuitos sem chave (RSS, Wikipedia, OpenStreetMap,
  GitHub público, Ollama) ✅; com conta do utilizador (Gmail, Telegram
  próprio, Google via OAuth) 🧪 — começam desconectados, com motivo claro.
- Nenhum plugin/conector fictício: sem backend real, não aparece como
  funcional.

## 8. Instalação

### Windows
**Atualizar e abrir (um clique):** duplo clique em
`ATUALIZAR-E-ABRIR.bat` — guarda alterações locais (stash), baixa a
`main` com `--ff-only`, restaura, instala dependências, **recompila o
widget se a interface (`src/`) mudou** (a interface fica embutida no
`.exe` Tauri; pull sozinho mostra a interface velha), para os antigos,
sobe backend+widget e espera o health. macOS/Linux:
`./scripts/atualizar_e_abrir.sh`. ✅ testado (salvaguardas) / 🧪 validar
na máquina real.
`.\setup.ps1` (opção `-Vision` para o grupo de visão) e scripts de arranque
em `scripts/`; dependências completas em `requirements.txt` (Python 3.14
verificado). Ollama + um modelo local para conversa/voz/tarefas.

### macOS / Linux
`./setup.sh` depois `./start.sh`; diagnóstico com
`.venv/bin/python scripts/doctor.py`; dados em
`~/Library/Application Support/MYRA` (macOS). Guias: `docs/MACOS.md` /
`docs/MACOS.en.md` (frente própria — permissões, Gatekeeper/quarentena).
Backend arranca fora do Windows (imports preguiçosos e guardas de
plataforma). ✅ testado / 🧪 validar instalador no Mac real
(commits `aec39e7`, `9539cfd`).

### Instaladores de verdade (Mac/Windows, todas as dependências, um clique)
✅ scripts de build testados / 🧪 validar nas máquinas reais (commit
`5574f8e`): `scripts/build-macos-app.sh` gera `Myra.app`/`.dmg` +
checksum **sem licença Apple** (instruções Gatekeeper simples pt-BR/en)
com bootstrap automático de dependências na 1ª execução;
`scripts/build-windows-installer.ps1` equivalente (Inno Setup ou ZIP
com bootstrap). Artefato final ainda precisa de validação no MacBook/
Windows reais — não declarar pronto para leigos antes disso.

## 9. Atualização e distribuição sem licença Apple

- Distribuição pelo **GitHub** (releases/branch), precisamente para não
  depender de licença paga da Apple nem de lojas.
- **Botão de atualização na interface**: mostra versão atual, consulta o
  GitHub, mostra novidades, aplica preservando dados/configurações,
  verifica integridade, mostra progresso, erro claro, reinício orientado
  e **rollback se falhar**; sem canal válido, estado honesto. ✅ testado /
  🧪 validar contra canal real (commit `38db519`)
- Repositório/canal configurável por `MYRA_UPDATE_REPO` /
  branch, sem alterar código (`tasks/version.py`).
- macOS sem assinatura Apple: o utilizador pode precisar de autorizar a
  app no Gatekeeper (clique direito → Abrir / Definições → Privacidade);
  o guia macOS explica o passo a passo. Isto é uma limitação da
  distribuição sem assinatura, dita com clareza — nunca contornada com
  promessas falsas.
- Boas-vindas em pop-up reaparecem a cada atualização com as novidades;
  termos novos pedem novo aceite.

## 10. Suporte e manutenção via GitHub (sem custo)

Modelo aprovado: **sem cobrar dos utilizadores e sem custo para o dono**,
usando só o GitHub.

| Necessidade | Mecanismo | Estado |
|---|---|---|
| Distribuir versões | GitHub Releases (+ botão de atualização na app) | 🧪 canal real por validar |
| Receber diagnóstico | Issue no GitHub **só com autorização do utilizador**; diagnóstico exportado pela app, revisto pelo utilizador antes de enviar, **sem segredos** (tokens, e-mails, dados pessoais removidos) | ✅ `/support/diagnostic` + painel Objetivos; nada enviado automaticamente |
| Acompanhar instalações/versões | Contagem de downloads das releases do GitHub (agregada, sem telemetria escondida) | 📋 quando houver releases públicas |
| Entregar correções a todos | Nova release + botão de atualização com rollback | ✅ mecanismo / 🧪 canal |
| Pedidos de função / bugs | Issues com modelo: comportamento esperado, atual, passos, logs sem segredos, ambiente | ✅ `.github/ISSUE_TEMPLATE/` (bug/feature) |
| Segurança | `docs/SECURITY.md` + secret scanning em CI | ✅ |

Regras: nunca pedir nem aceitar segredos em issues; nunca telemetria sem
consentimento explícito; suporte é melhor-esforço, sem garantia (consta
nos Termos).

## 11. Fases futuras

Ordem sujeita a repriorização; cada item só sai daqui com evidência.

### Autonomia de longo prazo 📋/✅ parcial
- ✅ Objetivos persistentes multi-dia com checkpoints/relatórios (ver §3.1);
  falta ligar o ciclo autónomo a objetivos e validar horas reais.
- **Tarefas muito complexas por longas horas sem intervenção** (ex.: montar
  uma loja local completa, sem publicar na internet): interpretar o pedido,
  planear muitas ações, executar sozinha com verificações e testes pelo
  caminho, e entregar resultado correto. Exige testes com o máximo de
  ações possíveis antes de declarar pronto. Steering e consciência de
  interrupção (✅ testados, §3.1) são a base; falta a validação de longa
  duração em tarefas reais.
- Observação com screenshot no ciclo autónomo (hoje a observação é
  textual + ferramentas de visão separadas) e validação end-to-end com
  navegador real.
- Scheduler proativo (rotinas já existem; falta iniciativa com limites e
  aprovações claras).

### Voz local ✅ parcial / 🧪 validar na máquina
- Kokoro local (voz grave, prosódia/pausas) preferido, Piper reserva,
  barge-in com cancelamento de eco, fila sem descartar prompts e ack
  imediato (0.26.42/0.26.43); falta validar microfone/colunas reais e
  latência/qualidade na máquina do utilizador.

### Aprendizado e memória ✅ parcial/📋
- ✅ Preferências só com consentimento, conflito pendente, esquecer e
  explicar fontes; skills criadas/validadas/testadas em modo seco.
- ✅ Consolidação automática de memória (só com consentimento, reversível, conflitos pendentes).

### Multiagentes ✅ parcial/📋
- ✅ Orquestração determinística com papéis, dependências e timeline única.
- ✅ Executor real do planner por papel, com escopos/aprovações (validar uso real).

### Casa, telemóvel e mídia 📋
- ✅ Home Assistant código testado (instância/token do utilizador); 🧪 validar instância real.
- Telemóvel: iOS validado em aparelho; Android 📋.
- Mídia: vídeo/foto mais profundos (plugin já no catálogo), monitores de
  preço/voo com alertas.
- **Player de música** ✅ / 🧪 validar na máquina: **só YouTube por
  decisão do dono (2026-12-10)** — Spotify/Deezer removidos da interface
  e sem promessa/ativação pendente; busca/seleção dentro da Myra,
  miniplayer compacto vidro desfocado 356×58 aprovado, completo opção 5
  ilha dinâmica, volume do sistema sincronizado, clipe principal.

### Interface 📋
- Aba Mira ampliada ainda mais (código/preview ao vivo já ✅, §3.7).
- Screenshots oficiais dos modos do widget (minimizado/expandido) na
  documentação, após validação visual.

### Qualidade e distribuição 📋/🧪
- Testes severos de todas as ferramentas (contratos, argumentos inválidos,
  limites, unicode, path traversal) — em curso; triagem dos `xfail`.
- Instaladores empacotados Mac/Windows validados por leigos.
- CI Windows + macOS a verde como porta de release.

### Monetização ⛔ não agora
Decisão expressa do dono: **não** colocar monetização no projeto neste
momento. Fica registado apenas como possibilidade futura (ex.: serviços
opcionais), sem qualquer código, preço ou promessa hoje.

## 12. Concluído (com evidência)

Marcos verificáveis no histórico Git (branch `novas-funcoes`, sobre a
`main` com a Fase 0 mergeada via PR #9 `cf785d5`):

- [x] Segurança: autenticação local obrigatória com escopos (`9da449f`),
  remoção de segredos da árvore + scanning (`d866965`), contratos de auth
  nos testes (`d8e7454`).
- [x] Organização da raiz em `clients/docs/scripts/requirements`
  (`c675764`, `f04240a`) sem remover funções.
- [x] Evolução: voz, memória, timeline, MCP (`b4a8edd`); auditoria
  funcional pt-BR e planner (`f23633b`).
- [x] Novas funções reais: rotinas, aprovações/undo, conhecimento local,
  notificações/resumo, backup, plugins com escopos, reunião, clipboard,
  contexto de tela, multi-modelo; biblioteca de plugins e conectores
  gratuitos (`b5ecb84`).
- [x] Painéis do widget ligados a rotas reais; UX/acessibilidade
  (`974d11e`, `ebe7cf3`, `8c8d716`, `b46d2e3`).
- [x] Fase 0: identidade canónica + boas-vindas geradas do registo
  (`cb9c642`), usuário novo do zero + primeira execução + atualização com
  rollback (`38db519`), i18n pt-BR/en (`4f0f4c5`) — mergeada na `main`
  (PR #9, `cf785d5`).
- [x] Backend fora do Windows (`aec39e7`); leitura real de
  PDF/Office/texto/imagem/áudio com fontes (`ede746d`); setup/start/
  doctor macOS e requirements por plataforma (`9539cfd`).
- [x] Execução ao vivo: fonte única de eventos, controlos reais, Telegram
  por utilizador (`d6e8738`).
- [x] Plugins um-clique com dependências, teste e rollback (`7b36aa1`).
- [x] Widget: mascote open-mascot (MIT), identidade P&B, modos, termos e
  boas-vindas em pop-up (`4df6805`).
- [x] Steering em tempo real e consciência de interrupção com retomada
  honesta (`f439568`).
- [x] Trilha completa única + README profissional + inventário de
  bibliotecas/licenças (este documento, `README.md`, `docs/LIBRARIES.md`).

- [x] Continuação pós-PR #9 mergeada na `main` (PR #10, `00ac9248`):
  steering/interrupção, Hey Myra + código/preview, instaladores
  Mac sem licença Apple/Windows, música Spotify/Deezer/YouTube +
  miniplayer, transparência total da pílula, responsividade
  celular/TV/desktop.
- [x] Suíte completa verde reproduzível: causa das 3 falhas
  intermitentes corrigida (contexto de tarefa vazava entre testes;
  snapshot mudava de chaves) — ver §13 nota de testes.
- [x] Instagram só publica com confirmação explícita (prévia antes);
  voz local Whisper/Piper com estado honesto (`tasks/voice_local.py`).
- [x] Binários/workflow que o conector não publica inventariados com
  SHA-256 e instrução mínima em `docs/PUBLICACAO-BINARIOS.md`
  (logo SVG já na `main`; README/boas-vindas usam SVG).

## 13. Pendências de validação na máquina real (🧪)

1. Instalador/arranque no Mac real (Gatekeeper, permissões de microfone/
   acessibilidade/gravação de tela) e no Windows real.
2. Hey Myra: microfone, voz pt-BR, interrupção e encerramento.
3. Telegram com bot real de um utilizador novo (pareamento, allowlist).
4. Plugins um-clique instalando dependências reais (Ollama/Docker/ffmpeg)
   e rollback em falha real.
5. Mascote/widget: cursor global, always-on-top, modos, personalização,
   screenshots dos dois modos.
6. Atualização pelo botão contra o canal GitHub real + rollback.
7. Extensão Chrome/bridge e visão (`vision_locate`) em uso real;
   observação com screenshot no ciclo autónomo.
8. iOS em aparelho; responsividade em telemóvel/TV.
9. Revisão final do texto dos Termos antes de distribuição pública.
10. Plataforma "MYRA Desktop": validar na máquina Windows (pull +
    ATUALIZAR-E-ABRIR.bat, capturas plataforma+widget) — integração no
    repo concluída, ver [PLATAFORMA-MYRA-DESKTOP.md](PLATAFORMA-MYRA-DESKTOP.md).

## 14. Como retomar (outro programador ou modelo de IA)

1. Ler este documento, depois [ARCHITECTURE.md](ARCHITECTURE.md),
   [TOOLS.md](TOOLS.md), [SECURITY.md](SECURITY.md),
   [CHANGELOG.md](CHANGELOG.md) e [LIBRARIES.md](LIBRARIES.md).
2. Confirmar branch/commit e correr os testes:
   `python -m pytest -q` (ver `docs/baseline-tests.md` para a linha de
   base e limitações por plataforma).
3. Não considerar função concluída por estar listada: confirmar
   implementação + teste, e atualizar **este** documento com evidência.
4. Nunca commitar segredos/dados pessoais; nunca remover funções
   existentes sem paridade; nunca prometer o que não está testado.

- [x] Fases seguintes (pós-PR #11): objetivos persistentes, aprendizado
  com consentimento + skills, multiagentes, monitoramento proativo com
  limites, Home Assistant, contexto com permissão, suporte/diagnóstico
  sem segredos e modelos de issue; painel Objetivos no widget; evals
  corrigidos. Suíte **1248 passed, 0 failed** (15 skipped, 60 xfailed).
- [x] Pós-PR #12/#13: executor multiagente real por papel, consolidação
  de memória consentida/reversível, tarefa longa local verificada
  (loja sem publicar), modularização `tasks/routes_phases.py` com
  paridade, release preparada (`scripts/prepare_release.py`), canal de
  atualização padrão `main`, evals com 10 tarefas.
- [x] Pós-PR #14: suíte completa rerodada verde (1283 passed) após
  regeneração das boas-vindas; planejador geral sobre o executor
  determinístico, documentos locais com preview na conversa,
  Telegram/iOS hardening, modularização `tasks/routes_media.py` com
  paridade, evals 13 tarefas. Suíte **1341 passed, 0 failed**
  (15 skipped, 60 xfailed).

- [x] Pós-PR #17: PDF binário local A4 (só stdlib) com tabelas e
  imagens locais confinadas, DOCX/preview com tabelas/imagens, PPTX
  recusando tabela/imagem explicitamente; planejador geral com
  pausar retomável e cancelar terminal reais (painel, chat, Hey Myra,
  Telegram e widget pela mesma rota/ferramenta); modularização das
  rotas de e-mail (`agent.py` 5099→4768, paridade de rotas); evals
  16 tarefas. Validação em máquina real continua pendente (§13).
- [x] Widget aparência: resize ilha+janela sincronizado, contraste
  mínimo mascote/olhos, 1.344 combinações medidas; mascote sem
  seletor manual de expressão (estado real natural) e maior
  (24→30px, teto compacto 36px). Plataforma MYRA Desktop: fonte
  ausente, contrato em PLATAFORMA-MYRA-DESKTOP.md.

- [x] Integração plataforma MYRA Desktop: fonte recuperada integrada
  sem cópia morta (desktop+widget mesmo Tauri), Biblioteca corrigida
  (auth + catálogo real), Multiagentes/Música, código ao vivo na
  conversa, botão topo widget, telefone só ícone, anti-fake das telas,
  screenshots desktop/notebook/tablet/celular/TV claro/escuro.
  Validação Windows/Mac/contas pendente.

- [x] Pós-PR #19: ciclo plataforma/widget no lifecycle Tauri (abrir
  mostra widget por autostart padrão; fechar plataforma recolhe p/
  widget; reabrir restaura, sem ficar preso oculto), PT/EN sincronizado
  plataforma+widget, polish premium P&B/foco/responsivo, roteamento
  anti-negação de funções da plataforma, erro simples+retry, modo leve,
  checagem usuário novo, modularização routes_identity, evals 20
  tarefas (passos/nao_contem/timeout/smoke), updater semver sem
  downgrade e versão única nos instaladores. Validação Windows/Mac/
  contas/horas reais continua pendente; stash intacto; monetização não.

## 2026-12-09 — sincronização widget, toggle, plugins, i18n, navegação, contraste, Spotify/Deezer

- ✅ Chat da plataforma entra no hub de execução (widget reage: pensando→concluída/erro); música com estado/comandos compartilhados plataforma↔widget (`/music/state`, `/music/command`). Testes: `tests/test_widget_live_sync.py`.
- ✅ Toggle **Widget ligado/desligado** visível no topo (causa: CSS `display:none!important`); clique oculta/ativa sem fechar backend; visível no celular.
- ✅ Plugins: instalação pelo **id** (antes ia o título e o backend não encontrava — causa da falha), acompanhamento do job até pronto/precisa você/erro, detecção de já instalado/configurado (`pronto/configurado/instalado/precisa_voce/erro`), sem reinstalar o que já está pronto, rollback restaura estado anterior, pip `--user` e ffmpeg em pasta do usuário como fallback Windows, vault/HA persistidos.
- ✅ i18n: todos os textos estáticos da plataforma com tradução PT/EN (teste falha se faltar), placeholders traduzidos, rótulo Atividades corrigido.
- ✅ Navegação enxuta: 14→9 itens (Chat, Atividades, Projetos, Code Studio, Música, Integrações, Biblioteca, Automação, Configurações); Ferramentas/Credenciais/Servidores/Modelos/Primeiros passos acessíveis via Integrações, sem perder função.
- ✅ Contraste modo claro AA (texto/ícones/placeholder/disabled/bordas) + teste automatizado.
- ✅ **Conectar Spotify/Deezer** visível em Música e Integrações: OAuth da conta própria com passo a passo do app gratuito, callback local com state, testar/desconectar, refresh do token Spotify, estados honestos (Premium/aparelho ativo; Deezer preview 30s). 🧪 Validar com contas reais na máquina do Gabriel.
- Suíte: 1529 passed + welcome regenerado (2 falhas corrigidas); screenshots em `screenshots/widget-live-sync/` e `screenshots/platform-polish/` (render local, backend mockado — não é validação Windows).

- [x] 0.26.14 ciclo de vida Desktop/widget, instância única, backend gerenciado sem terminal, atalhos GUI com ícone oficial (validação visual Windows pendente: docs/WINDOWS-LIFECYCLE-TESTS.md)

- [x] 0.26.16 rodapé plataforma+widget com versão do app (fonte única
  backend) e botão verificar atualização (estados PT/EN claro/escuro,
  aplicar com confirmação/progresso/rollback, sem duplicar app).
  Validação visual Windows pendente.

- [x] 0.26.17 pílula vazia/cortada: ilha opaca ancorada, view ativa
  absoluta, tema desconhecido/opacidade/zoom/resize corrigidos,
  compacto mascote+engrenagem visíveis. Validação Windows pendente.

- [x] 0.26.18 página de resposta do widget premium, altura pelo
  conteúdo, PT/EN claro/escuro. Validação Windows pendente.

- [x] 0.26.19 widget só pelo toggle, miniplayer compacto completo,
  modal Myra sem nativos, modelos locais automáticos, ícone oficial
  gerado localmente. Validação Windows pendente.

- [x] 0.26.20 login Spotify/Deezer como usuário comum: conectar,
  login da própria conta, autorizar e usar; app de desenvolvedor é
  do projeto, configurado uma vez pelo proprietário (Spotify PKCE
  sem segredo, `config/oauth_apps.json`; Deezer segredo nunca no
  código). Sem configuração, estado honesto "Aguardando ativação".
  Pendente: proprietário registar o app Myra no Spotify (allowlist/
  quota em modo dev; quota estendida para abrir a todos) e Deezer,
  preencher IDs uma vez e validar com contas reais.

- [x] 0.26.21 OpenWebUI removido (arquivos/referências/startup/docs;
  conversas e memória migradas sem apagar dados; histórico no Git
  como registro) e ícone oficial persistente no update com backend
  MyraBackend.exe. Validação Windows pendente.
- [x] 0.26.22 Backend descobre venv/.venv + auto-reparo; widget abre
  com backend recuperando; guia dev removido da UI comum; logo real
  (fita dobrada) interface/ícones; miniplayer compacto 392×52 sem
  corte (capa/faixa/controles/volume/engrenagem/mascote); topo
  expandido controles à direita; mascote dança ocioso com música
  (trabalho prioridade, reduzir movimento). Validação Windows
  (escala real) pendente.
- [x] 0.26.26 Clipe grande acima dos botões; fim da faixa mantém
  player/faixa com replay; update sem api.github.com (raw/ls-remote/
  codeload, sem HTTPError de limite); imagem anexada roteia p/ modelo
  de visão instalado; home mais calma. Validação Windows pendente.
- [x] 0.26.25 Miniplayer com mascote real à esquerda (sem M de
  fallback) e capa só da faixa; página principal limpa (uma marca,
  sugestões discretas, cards sem corte); embedding classificado como
  memória e fora dos seletores de chat. Validação Windows pendente.
- [x] 0.26.24 Miniplayer compacto premium equilibrado (capa/título/artista/anterior/play/próxima/volume/mascote/engrenagem, 440x56 DPI)
- [x] 0.26.23 Barra de prompt remontada sem modos manuais/Tarefa/Tools
  (Myra escolhe ferramenta; + anexar, Ferramentas com plugins
  instalados ligar/desligar por conversa, modelo discreto, telefone,
  enviar, tarefa automática com andamento); modelos Ollama
  reconhecidos (host normalizado, manifests dos baixados, seletores
  sincronizados selecionar/testar/atualizar); update compara
  release+branch sem cache/downgrade e sem backend com erro honesto;
  topo/sidebar uma marca, sem 01/duplicação, título MYRA.
  Validação Windows (17 modelos, update real) pendente.

- 0.26.37: termos primeiro com consentimentos/propriedade, perfil nome/idade, login local, player/clipe, histórico em Automação e separação widget/Desktop.
- 0.26.38: identidade oficial derivada da logo, player único sem duplicar/cortar, clipe principal, atualização automática, extras no lugar certo, termos consultáveis, só YouTube.

- 0.26.39 (publicada, PR #45; validação Windows pendente): Laboratório no Desktop — traces consentidos opt-in
  (ver/corrigir/apagar/exportar), otimização prompt/ferramenta/
  skill/modelo avaliada em casos com rollback (LoRA/DSPy só gancho
  honesto), benchmarks qualidade/latência/custo dos modelos
  instalados (energia só com sensor RAPL, senão "não mensurável"),
  skills SKILL.md importáveis (catálogo/local/GitHub, hash,
  permissões, teste seco, sem executar código não confiável),
  presets (pesquisa citada, resumo diário falado, monitor contínuo,
  CodeAct sandbox com aprovação, orquestrador), doctor + um clique
  aprovado, spec modular (docs/MODULAR-SPEC.md) e motores LM Studio/
  llama.cpp/OpenAI-compatível local. Testes focados em
  tests/test_bloco_02639.py; validação no Windows pendente.

- 0.26.40 (publicada, PR #46; validação Windows pendente): prepare_release reporta instalador sem versão derivada;
  callbacks Spotify/Deezer sem isenção de auth; código dormente
  Spotify/Deezer removido da plataforma (só YouTube); regressão de
  autonomia longa interrupção/retomada/verificação. Testes focados em
  tests/test_bloco_02640_local.py; validação Windows pendente.

- 0.26.41 (publicada, PR #47; validação Windows pendente): sugestões de resposta clicáveis derivadas da última fala
  da Myra + campo de comentário livre combinável (plataforma e widget
  expandido, PT/EN); auditoria pré-publicação corrigiu sintaxe JS
  quebrada em modal/lock/install-flow/welcome, sincronia de versão
  (README/changelog/roadmap/trilha/boas-vindas) e escopo de auth dos
  callbacks OAuth de música (write, não read). Testes em
  tests/test_reply_suggestions_02641.py e
  tests/test_bloco_02641_audit.py; validação Windows pendente.

- 0.26.44: resumo ligado à Agenda interna + Google Calendar OAuth
  próprio sincronizando para a Agenda sem duplicar; resumo 1x/dia ou
  manual; plugins deteção automática/estado real/Testar no cartão/
  engrenagem de configuração com segredo protegido; sem corte no
  widget expandido, resumo e nome da música.
- 0.26.43: compacto com música em vidro desfocado (ideia 3 aprovada
  por Gabriel, engrenagem discreta), sem hover no compacto, resultados
  YouTube crescem no expandido, largura dinâmica sem corte/sobreposição,
  composer no fluxo, timer determinístico e voz sem descartar prompt
  (fila, ack, abrir/focar site em paralelo, PR #50 integrado).
  Testes em tests/test_hover_resultados_compacto.py e
  tests/test_voz_google_fila.py; validação Windows pendente.
- 0.26.42: índice transparente por modelo local baixado
  (tasks/model_index.py — nota/habilidades/forças/fraquezas de
  metadados reais + benchmark local guardado, "sem dados" quando não
  há dados), recomendação por tarefa e fallback automático com aviso
  no chat/visão/voz (só geração de texto, nunca repete ação).
  Testes em tests/test_model_index_02642.py; validação Windows pendente.

- 0.26.44 (branch fix/auditoria-windows-20261212, PR para rever; validação Windows interativa pendente): correções da auditoria botão a botão no Windows real — widget sem cortes/sobreposições e mascote expressivo, plataforma responsiva e honesta, código ao vivo só quando programa, conta GitHub real com repositórios e integrações guiadas (Gmail/Telegram), GPS centrado no mapa OSM com pesquisa e auto-complete de endereços (Photon/OSM), passo a passo/localização/favoritos/recentes sem trânsito fingido e controlo do mapa pela Myra por chat/widget/voz (mostrar/traçar/mudar/alternativas/zoom/favoritos/POIs/limpar, aba atualiza ao vivo), testes README/pytest/unittest verdes no Linux. Evidência: relatório da auditoria e CORRECOES-MYRA.md da branch.
