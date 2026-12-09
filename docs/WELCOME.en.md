# Welcome to Myra 0.2.0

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
- **Plugin library** (`plugins`): Free catalog with scopes, hash and license; install, enable, disable, import, rollback and uninstall.
- **Free connectors** (`connectors`): RSS, Wikipedia, OpenStreetMap, public GitHub and local Ollama with no key; other connectors ask for the user's own credentials.
- **Meeting notes** (`meeting-notes`): Turn a transcript into a summary and action items, optionally saved to memory.
- **Smart clipboard** (`clipboard`): Summarize, fix, translate or turn copied text into a task.
- **On-demand screen context** (`screen-context`): Describe the screen only after the user's explicit confirmation, on every request. (requires Windows with a display)
- **Telegram bot** (`telegram`): Control and chat via Telegram with the user's own chat allowlist. (requires the user's own bot and chat IDs)
- **Remote API and iOS app** (`remote-ios`): Authenticated remote API for the iOS app (status, task, cancel). (requires a remote token set by the user)
- **Local MCP tools** (`mcp`): Local MCP server over the authenticated API, with scopes and confirmation.
- **Local multi-model** (`models`): Local model status (configured, recommended, latency and failures) and downloading Ollama models. (requires local Ollama with a model installed)
- **Multilingual interface** (`i18n`): Interface in Brazilian Portuguese and English, with a quick switch that persists.
- **Guided first run** (`first-run`): First-run assistant: language, local model, permissions, optional connectors and privacy; can be skipped for local-only use.
- **In-app update** (`self-update`): Check, download and apply GitHub updates while preserving data and settings, with rollback on failure. (requires network access to check GitHub)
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

### Leitura de arquivos + instalador macOS
- Leitura real de arquivos (tasks/file_reader.py): PDF (texto por página, tabelas prováveis, OCR local de escaneado quando disponível), DOCX/PPTX/XLSX via OOXML sem dependência, CSV/TSV, TXT/MD/JSON/código, imagens (OCR/visão local) e áudio (transcrição local faster-whisper/whisper.cpp), com resumo extrativo, perguntas com fontes por página/slide/planilha/trecho, paginação, limites e erros honestos. Rotas /files/read, /files/upload (arrastar-soltar/anexar), /files/ask e /files/formats; /read_file e a busca em documentos passam a cobrir esses formatos.
- Painel Documentos ganha arrastar-soltar/anexar, resumo, avisos e perguntas sobre o arquivo (pt-BR/en).
- macOS: setup.sh/start.sh, diagnóstico (scripts/doctor.py), dependências por plataforma (sem pywin32/PowerShell/PyGetWindow no caminho Mac), dados em ~/Library/Application Support/MYRA, guias docs/MACOS.md e docs/MACOS.en.md (permissões, Gatekeeper/quarentena). Backend não quebra mais no Mac por imports só-Windows; Windows preservado.

### Fase 0 — identidade, i18n, usuário novo, boas-vindas e atualização (0.2.0)
- Identidade canônica única (tasks/identity.py): nome, propósito local-first, capacidades reais do registro, limites honestos, privacidade, autonomia local com salvaguardas e personalidade; usada em chat, planner, Remira, Telegram, overlay/WebUI e primeira execução, em pt-BR e en, com respostas determinísticas para "quem é você?", "se apresente" e "o que você sabe fazer?" (e equivalentes em inglês).
- Interface multilíngue pt-BR/en com botão de troca rápida persistente, traduzindo telas, painéis, ações, estados e erros.
- Usuário novo do zero: sem segredos/dados/caminhos de outra pessoa no repo, padrões locais gratuitos sem conta, assistente de primeira execução (idioma, modelo local/Ollama, permissões, conectores opcionais com credenciais do próprio usuário, privacidade, pular e usar só local), memória/histórico vazios, conectores desconectados com motivo claro, exportação e reset dos próprios dados.
- Boas-vindas geradas automaticamente do registro de capacidades + versão + changelog (docs/WELCOME.md e docs/WELCOME.en.md), com teste que falha se função registrada não aparecer.
- Botão de atualização na interface: versão atual, consulta ao GitHub (releases ou branch), novidades, aplicar preservando dados/configurações, integridade, progresso, erro claro, reinício orientado e rollback se falhar; sem canal válido, estado honesto e caminho de configuração.


### Roadmap e validacao (2026-10-20)
- Auditoria do `ROADMAP.md`: progresso atualizado para 32% por contagem simples dos checkboxes em portugues (76/241); o valor anterior de 72% nao correspondia ao checklist verificavel.
- FASE 27 (Overlay Visual TARS) marcada como concluida no roadmap, com base nos sete itens implementados e nos testes de contrato/integração existentes.
- FASE 26 permanece em progresso: adicionados como pendentes os dois problemas de visao/encoding identificados nos testes.
- Suite completa executada: `pytest -q` — 997 passed, 9 skipped, 60 xfailed, 79 warnings e 2.905 subtests aprovados. Os testes xfailed continuam precisando de triagem; teste automatizado nao substitui validacao real no navegador, Telegram, Tailscale e iOS.


### Added
- Roteamento central do myra-agent em /v1/chat/completions; o Pipe MYRA Local foi removido do Open WebUI.
- Memória curta por conversa, separada por user_id/chat_id, armazenada localmente em %LOCALAPPDATA%\\MYRA\\myra_openwebui_chat_memory.json.
- Testes de roteamento, separação de memória, IDs explícitos e encaminhamento de identidade por headers.

### Changed
- Ações explícitas chamam a rota existente /task_simple em thread, mantendo um único ciclo de task, persistência, cancelamento e atualização do widget.
- Os 12 nomes browser_* existentes foram preservados, mas suas implementações no registro do planner agora usam Playwright isolado; a extensão/Browser Bridge continua disponível pelas rotas própria
