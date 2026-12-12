# Welcome to Myra 0.26.44

![MYRA](assets/myra-logo.png)

<!-- Generated automatically from the capability registry (tasks/identity.py) by scripts/generate_welcome.py. Do not edit by hand. -->

I'm Myra (version 0.26.44), a local-first personal agent that runs on your own computer. My purpose is to help you get things done on your machine — chat, web and YouTube, files, code, notes and memory, routines, and, when you configure them with your own credentials, email, Telegram and other connectors. I use local models (Ollama) by default, so your data and memory stay on your computer unless you choose a connector that sends something out. I have broad autonomy on your machine within the permissions you grant, and you stay in control: sensitive or destructive actions ask for confirmation, and you can export or erase your data at any time. I'm direct, natural and honest about limits: if a function needs setup (a model, a microphone, your own account), I'll say so instead of pretending. I speak Brazilian Portuguese and English. The underlying language model is just an engine I run on — I am Myra, not the model itself.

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
- **Hey Myra (voice call)** (`remira`): Voice call with live transcription, automatic sending and barge-in; action requests use the real tools. (requires a microphone and local Ollama)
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
- **General complex-task planner** (`general-planner`): Breaks a free-form goal into verifiable steps with real tools, checkpoints, mid-task steering, pause (resumable), cancel (terminal), acknowledged interruption, resume without repeating work and approval for sensitive actions; controllable from the panel, chat, voice and Telegram; completes only with evidence for each step.
- **Local documents with preview** (`local-documents`): Creates real PPTX presentations, XLSX spreadsheets, DOCX documents and binary PDF locally (standard library only, no new dependency), with tables and local images confined to the workspace, plus HTML/CSV/Markdown, with preview right in the conversation.
- **MYRA Desktop platform** (`desktop-platform`): Full window with Chat, Activity, Projects, Code Studio with live code in the conversation, Multi-agents, Music, plugin library and platform settings, alongside the floating mascot widget.
- **Search-based music player** (`music`): Search by name/artist and play through YouTube, no account or link needed; the clip becomes the main player in the widget.
- **Local Lab** (`lab`): Consented traces (off by default; view/correct/delete/export), prompt/tool/skill/model optimization evaluated on cases with rollback, quality/latency/cost benchmarks of installed models (energy only with a real sensor), importable SKILL.md skills from the catalog/GitHub without running untrusted code, presets (cited research, spoken daily summary, continuous monitor, approved sandboxed CodeAct, orchestrator), doctor with approved one-click install, and Ollama/LM Studio/llama.cpp/local OpenAI-compatible engines.
- **Agenda and planner** (`agenda`): Calendar with month/year history, reminders, appointments, Myra-does/you-do work, meetings with links and email invites; create/edit/query by prompt, widget or voice, plus suggestions when a commitment is mentioned in conversation.
- **GPS and routes (skill)** (`gps`): Travel time leaving now, arrival/departure time, distance, alternatives, weather and roadworks along the way and planning; live traffic needs a paid source and she says so.
- **Daily briefing** (`daily-briefing`): Configurable briefing with email, agenda, traffic/GPS, weather, tasks and news, at the chosen time and surfaces, only with consent.
- **Media and Documents** (`media-library`): Everything Myra generates (documents, spreadsheets, presentations, images, audio, video) in one tab to access, download and delete.
- **Live browser view** (`browser-live`): Live image of Myra's browser in the platform and widget while she works, with pause, resume, cancel and take over.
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

## 0.26.44 — resumo ligado à Agenda, Google Calendar e plugins

- O calendário do resumo diário é agora a Agenda da própria
  interface: eventos, lembretes, reuniões e trabalhos de hoje vêm de
  lá. Botão Conectar Google Calendar na Agenda e nas configurações do
  resumo (OAuth da própria conta, só leitura): os eventos do Google
  sincronizam para essa mesma Agenda, sem duplicar, com estado
  conectado/desconectado, sincronizar agora e desconectar.
- Resumo diário aparece uma vez por dia no automático ou quando você
  acionar manualmente; nunca repete nem insiste (widget, plataforma e
  voz contam como a mesma vez).
- Permissões e preferências do resumo salvam de verdade e ficam até
  você desativar.
- Plugins: a Myra reconhece automaticamente o que já está na máquina
  (Docker, Obsidian e vault, Ollama mesmo fora do PATH) e mostra o
  estado real — pronto, já detectado, precisa de você ou erro — em
  vez de oferecer Instalar para o que já existe. Instalar só corrige
  o que falta.
- Cada plugin tem a sua engrenagem de configuração: chave, acesso,
  conta ou pasta conforme o plugin, permissões, testar e remover.
  Guardado só neste computador e persistente; segredos nunca são
  mostrados.
- Botão Testar em todos os plugins, com progresso e resultado no
  próprio cartão. Cartões responsivos, sem corte.
- Corrigido: widget expandido cortado ao carregar/executar e no
  resultado do resumo; cartão do resumo vazando para o compacto ao
  tocar música pela plataforma; nome da música cortado no compacto
  (agora tem mais espaço e rola calmo até ao fim).
