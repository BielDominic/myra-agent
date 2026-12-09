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

### Trilha completa única, README profissional e bibliotecas/licenças
- Novo `docs/MYRA-COMPLETE-TRAIL.md`: roadmap único e canónico (objetivo, capacidades reais com estado funciona-testado/validar-na-máquina/planeado, arquitetura, segurança/permissões, interfaces, plugins/conectores, instalação/atualização sem licença Apple, suporte via GitHub sem custo, fases futuras e concluídos com evidência). `docs/ROADMAP.md` passa a ser só um ponteiro para a trilha (histórico no Git), sem duplicação divergente.
- README reescrito em pt-BR: identidade preto/branco com a logo, instalação Windows/macOS/Linux, primeira execução, Hey Myra, plugins um-clique, Telegram do próprio utilizador, widget/mascote, segurança, termos/boas-vindas, versão/atualização com rollback e suporte via GitHub — sem promessas não validadas nem dados pessoais.
- Novo `docs/LIBRARIES.md`: inventário de dependências e licenças (requirements por grupo, Rust/Tauri, open-mascot MIT, fontes Michroma/Sora OFL 1.1), com alertas copyleft (Ultralytics AGPL-3.0, PyGetWindow GPL-3.0) antes de distribuir.

### Telegram por usuário, plugins um-clique, execução ao vivo e identidade P&B
- Boas-vindas em pop-up na primeira vez e a cada atualização (versão e funções do registro real, pt-BR/en; fechar não repete até a próxima), com Termos de Uso e Consentimento completos em linguagem simples (uso local, privacidade, permissões, automação/aprovações, conectores, plugins/licenças, modelos, limites sem garantia, atualização/rollback, exportar/apagar), aceite registrado por versão e novo aceite se os termos mudarem.
- Telegram por usuário: assistente guiado em Conectores (criar o próprio bot no @BotFather, colar o token — guardado só na pasta local, 0600, nunca no repo nem devolvido pela API —, código de pareamento de uso único para só a conta do dono entrar na allowlist, teste de conexão e revogar/trocar token). Terceiros são ignorados por padrão.
- Plugins para leigo: um clique detecta, baixa e configura dependências (pacotes Python, Ollama + modelo, Docker, ffmpeg, pasta de notas), guia em linguagem simples quando precisa da conta do usuário (Instagram/Home Assistant), testa de verdade e só marca pronto quando funciona; falha mostra erro claro, corrigir/tentar de novo e rollback. Catálogo ganha transcrição do YouTube, autopostagem no Instagram (API oficial), vídeo/foto e monitores de preço/voo.
- Widget/execução reestruturados: fonte única de eventos no backend (tasks/execution.py) com fases reais, origem (chat/Telegram/voz/widget/remoto/rotina), timestamps, várias tarefas, SSE com replay e reconciliação por polling; o widget nunca finaliza sozinho e a barra só chega a 100% em conclusão real. Controles reais no widget: aprovar/recusar, pausar, continuar, parar/cancelar, responder pendente, desfazer, copiar e repetir — só os válidos, com confirmação destrutiva.
- Identidade premium preto/branco baseada na logo M prateado sobre preto (widget, chat, painéis, ícones/favicons, boas-vindas e docs), fontes locais Michroma (marca/títulos) + Sora (corpo), claro/escuro coerentes.
- Novo Orb: motor vetorial open-mascot-studio (MIT, Copyright © 2026 0oooh; vendorizado em src/vendor/open-mascot com licença) como presença principal, substituindo o Orb WebGL restaurado (que fica no repo, sem carregar, para reversão). 15 expressões/11 movimentos mapeados aos estados reais (ociosa, ouvindo, pensando, executando, aguardando aprovação, pausada, sucesso, erro, dormindo), piscar/micro-movimentos, olhos seguindo o cursor global (Windows e macOS), personalização com prévia ao vivo (forma, cores, olhos, expressão padrão, tamanho, sons), clique com boing, duplo clique/clique direito com ações rápidas, widget always-on-top sem roubar foco.

### Leitura de arquivos + instalador macOS
- Leitura real de arquivos (tasks/file_reader.py): PDF (texto por página, tabelas prováveis, OCR local de escaneado quando disponível), DOCX/PPTX/XLSX via OOXML sem dependência, CSV/TSV, TXT/MD/JSON/código, imagens
