# Welcome to Myra 0.2.0

![MYRA](assets/myra-logo.svg)

<!-- Generated automatically from the capability registry (tasks/identity.py) by scripts/generate_welcome.py. Do not edit by hand. -->

I'm Myra (version 0.2.0), a local-first personal agent that runs on your own computer. My purpose is to help you get things done on your machine — chat, web and YouTube, files, code, notes and memory, routines, and, when you configure them with your own credentials, email, Telegram and other connectors. I use local models (Ollama) by default, so your data and memory stay on your computer unless you choose a connector that sends something out. I have broad autonomy on your machine within the permissions you grant, and you stay in control: sensitive or destructive actions ask for confirmation, and you can export or erase your data at any time. I'm direct, natural and honest about limits: if a function needs setup (a model, a microphone, your own account), I'll say so instead of pretending. I speak Brazilian Portuguese and English. The underlying language model is just an engine I run on — I am Myra, not the model itself.

## What Myra can do

- **Chat and questions** (`chat`): Talk and answer questions with the local model, in the user's language. (requires local Ollama with a model installed)
- **Web search and browser** (`web`): Search the web/Google and open/read pages in the automated browser.
- **YouTube** (`youtube`): Search, summarize, transcribe, ask about and save YouTube videos.
- **Email (Gmail)** (`email`): List, read, search, send, reply, mark, move and delete email from the account the user configured. (requires the user's own account and app password)
- **Files and folders** (`files`): Create, read, list, move, delete and search files and folders in the local workspace.
- **Code** (`code`): Run and analyze Python code; generate, review, refactor, test and document.
- **Notes and structured memory** (`notes-memory`): Save and read notes and local structured memory, with accent-insensitive search.
- **Time, date and weather** (`time-weather`): Report local time/date and the weather forecast for the requested city.
- **PC and screen vision** (`pc-vision`): Screenshot, list/focus windows, click, type and use vision to find elements on screen. (requires Windows with a display)
- **Autonomous tasks** (`autonomous-tasks`): Run multi-step tasks with pause, resume, cancellation and a timeline. (requires local Ollama with a model installed)
- **Remira (real-time voice)** (`remira`): Voice call with live transcription, automatic sending and barge-in; action requests use the real tools. (requires a microphone and local Ollama)
- **Routines and reminders** (`routines`): Scheduled recurring routines (daily, weekly or every interval) with due items, pause and complete.
- **Approvals and undo** (`approvals-undo`): Approval inbox to decide pending requests and an undo stack for reversible operations.
- **Local document search** (`knowledge-search`): Search local documents (text, code, PDF, DOCX, PPTX, XLSX, CSV) and answer with source, page/slide/sheet and excerpt.
- **Attached file reading** (`file-reading`): Drag or attach PDF (text, likely tables and local OCR for scans), DOCX, XLSX/CSV, PPTX, TXT/MD/JSON/code, images (OCR and local vision) and audio (local transcription), with summary and questions citing page/excerpt; limits and optional dependencies are stated clearly.
- **Notifications and daily summary** (`notifications-summary`): Local notifications and a daily summary (due routines, approvals, resumable tasks).
- **Secret-free backup** (`backup`): Export/import routines, notifications, plugins and memories as JSON, without secrets.
- **Plugin library** (`plugins`): One click installs: Myra downloads and sets up dependencies (Ollama, Docker, models, ffmpeg), tests, and only marks ready when it works; failures explain in plain language and roll back. Includes YouTube, Instagram, video/photo and price/flight monitors.
- **Free connectors** (`connectors`): RSS, Wikipedia, OpenStreetMap, public GitHub and local Ollama with no key; other connectors ask for the user's own credentials.
- **Meeting notes** (`meeting-notes`): Turn a transcript into a summary and action items, optionally saved to memory.
- **Smart clipboard** (`clipboard`): Summarize, fix, translate or turn copied text into a task.
- **On-demand screen context** (`screen-context`): Describe the screen only after the user's explicit confirmation, on every request. (requires Windows with a display)
- **Telegram bot** (`telegram`): Each user creates their own bot with BotFather, pastes the token locally and pairs only their account with a code; nobody but the paired owner can use it. (requires the user's own bot and chat IDs)
- **Remote API and iOS app** (`remote-ios`): Authenticated remote API for the iOS app (status, task, cancel). (requires a remote token set by the user)
- **Local MCP tools** (`mcp`): Local MCP server over the authenticated API, with scopes and confirmation.
- **Local multi-model** (`models`): Local model status (configured, recommended, latency and failures) and downloading Ollama models. (requires local Ollama with a model installed)
- **Multilingual interface** (`i18n`): Interface in Brazilian Portuguese and English, with a quick switch that persists.
- **Guided first run** (`first-run`): First-run assistant: language, local model, permissions, optional connectors and privacy; can be skipped for local-only use.
- **In-app update** (`self-update`): Check, download and apply GitHub updates while preserving data and settings, with rollback on failure. (requires network access to check GitHub)
- **Long-term goals** (`goals`): Persistent multi-day goals with success criteria, evidence checkpoints, blockers, progress reports and completion only with evidence.
- **Consent-based learning** (`learning`): Learn preferences only with explicit consent (off by default), with source, conflicts pending confirmation, forget and explain where it learned; skills created, validated and dry-run tested; duplicate-memory consolidation only with consent, with a report and undo, and conflicts never merged silently.
- **Local multi-agents** (`multiagent`): Research, code, desktop and review roles with dependencies, a single timeline, pause/cancel and a real per-role executor wired to the tools, with scopes and approval for sensitive actions; without a model or approval, it waits instead of faking.
- **Proactive monitoring with limits** (`proactive`): Price/site/reminder monitors with a minimum interval, a daily notification cap and a global pause; only alerts on change.
- **Smart home (Home Assistant)** (`home-assistant`): Connect your own Home Assistant instance with a local token; locks and alarms require confirmation. (requires the user's own instance and token)
- **Permission-based context** (`context-consent`): Screen, meeting, documents and microphone only with active, expiring permission granted by you.
- **GitHub support** (`support`): Locally generated, secret-free diagnostics for you to review and open an issue; nothing is sent automatically.
- **Verified complex local tasks** (`long-task`): Build complete local projects (e.g. a phone/tablet store without publishing it online) in checkpointed steps, with mid-task steering, acknowledged interruption, resume without repeating work and completion only after verifying the result.
- **General complex-task planner** (`general-planner`): Breaks a free-form goal into verifiable steps with real tools, checkpoints, mid-task steering, acknowledged interruption, resume without repeating work and approval for sensitive actions; completes only with evidence for each step.
- **Local documents with preview** (`local-documents`): Creates navigable presentations, CSV spreadsheets and HTML/Markdown documents locally, with preview right in the conversation; does not generate binary PPTX/XLSX/DOCX.
- **Control of your own data** (`data-control`): Export and erase (reset) your own local data; memory and history start empty for each user.

## Limits and privacy

My honest limits: I only do what my real tools and your permissions allow on this machine. I don't have unlimited capability, I can't act on accounts you haven't configured with your own credentials, screen/PC control needs Windows with a display, voice needs a microphone and a local model, and local models can make mistakes — so I verify results and ask before destructive actions. I never remove my own safeguards.

Privacy: by default I run locally — models via Ollama on your computer, and your memory, history, routines and settings stored in your own user data folder. Nothing is shared with third parties unless you enable a connector (for example Gmail or Telegram with your own credentials) or ask me to search the web. Each new user starts with empty memory and no one else's keys. You can export or erase your data from the interface.

## First steps

1. Open the widget settings and run the first-run assistant (language, local model, permissions, optional connectors) — or skip it and use Myra local-only.
2. Install Ollama and a local model if you want chat/voice; everything else that is local works without any account.
3. Connectors that need an account (Gmail, Telegram, Google) only work with your own credentials; they start disconnected and Myra says what is missing.
4. Use the update button in settings to check for new versions; your data and settings are preserved and a failed update rolls back.
5. Your memory and history start empty. Export or erase your data anytime from the interface.

## What's new (changelog excerpt)

## [Unreleased]

### Executor multiagente real, consolidação de memória, tarefa longa local e modularização
- **Multiagentes com executor real por papel** (`tasks/multiagent_executor.py`, `POST /multiagent/plans/{id}/run`): pesquisa/código/desktop/revisão ligados às ferramentas existentes do planner, escopos por papel, aprovação para sensível/destrutivo, planos persistidos; sem modelo/ferramenta/aprovação, estado `aguardando_*` honesto.
- **Consolidação automática de memória** (`POST /learning/consolidate`, relatório e desfazer): só com consentimento, duplicatas/quase-duplicatas fundidas preservando fontes/datas/confiança, conflitos viram pendentes nunca fundidos em silêncio, idempotente e reversível; botões de prévia/consolidar no painel Objetivos.
- **Tarefa complexa local verificada** (`tasks/long_task.py`, `POST /long-task/loja-local`): monta loja local de celulares/tablets sem publicar, confinada ao workspace, checkpoints persistidos, steering em ponto seguro, interrupção reconhecida, retomada sem repetir e conclusão só com verificação de conteúdo/links; botões no painel Objetivos. Não é validação de horas reais.
- **Modularização segura**: rotas das fases extraídas de `agent.py` para `tasks/routes_phases.py` (APIRouter) com paridade de rotas testada; canal de atualização padrão passa a `main`.
- **Release preparada sem publicar** (`scripts/prepare_release.py`): sincronia de versão, notas do changelog, manifest e SHA-256 de artefatos; evals ganham identidade, loja local, consolidação e música (10 tarefas).
- Correção: `requirements/requirements-test.txt` apontava para caminho aninhado inexistente.

### Atualizar e abrir um-clique (correção: interface velha após pull)
- Causa: a interface do widget fica embutida no executável Tauri; `git pull` + `start.ps1` subia backend/Open WebUI mas não recompilava/abria o widget, e `abrir_tudo.ps1` abria o `.exe` antigo.
- Novo `ATUALIZAR-E-ABRIR.bat` + `scripts/atualizar_e_abrir.ps1` (Windows) e `scripts/atualizar_e_abrir.sh` (macOS/Linux): stash seguro das alterações locais, `git pull --ff-only origin main`, restaura alterações (conflito = para e avisa, nada perdido), dependências, recompila o widget se `src/`/`src-tauri/` mudaram depois do binário (sem cargo, erro claro com link do rustup em vez de abrir interface velha), para só backend/widget antigos (não mata todo o Python), sobe backend+widget, espera health em `127.0.0.1:8000`, logs e commit aberto.
- `scripts/abrir_tudo.ps1` e `start.ps1` passam a usar esse fluxo (`-SemPull`).
- Export/reset de dados passa a incluir `goals/learning/proactive.sqlite3`, `home_assistant.json` e `context_consent.json`.

### Objetivos, aprendizado, multiagentes, casa, contexto e suporte
- **Objetivos de longo prazo** (`tasks/goals.py`, rotas `/goals*`, painel Objetivos no widget): objetivos persistentes multi-dia com critérios de sucesso, checkpoints com evidência e próximo passo, bloqueios, pausa/retomada/cancelamento, relatórios pt-BR/en e conclusão só com evidência.
- **Aprendizado com consentimento** (`tasks/learning.py`, rotas `/learning*`, `/skills*`): desligado por padrão; aprender exige opt-in, conflitos ficam pendentes de confirmação, esquecer/explicar fonte; skills criadas/validadas/testadas em modo seco sem executar nada.
- **Multiagentes locais** (`tasks/multiagent.py`, `/multiagent/plans*`): papéis pesquisa/código/desktop/revisão, dependências, timeline única, pausar/continuar/cancelar; sem executor registado, estado honesto `aguardando_executor`.
- **Monitoramento proativo com limites** (`tasks/proactive.py`, `/proactive/*`): intervalo mínimo 60s, teto diário de notificações, pausa global, só avisa em mudança.
- **Home Assistant** (`tasks/home_assistant.py`, `/home-assistant/*`): instância/token do próprio utilizador (local 0600, nunca devolvido), desconectado honesto, fechaduras/alarmes exigem confirmação.
- **Contexto com permissão** (`tasks/context_sources.py`, `/context/*`): tela/reunião/documentos/microfone só com permissão ativa
