# MYRA — Architecture

## High-level diagram

```text
                         User
                          |
                          v
       +--------------------------------------+
       | Frontend                             |
       | MYRA Desktop (interface própria)     |
       | Tauri widget                         |
       | Chrome via CDP (sem extensão)        |
       +------------------+-------------------+
                          |
             chat / tool calls / task events
                          |
                          v
       +--------------------------------------+
       | Backend: FastAPI (agent.py) :8000    |
       |                                      |
       | Routes, confirmation, task state     |
       | /task_simple  /task_status           |
       | /task_cancel  /task_events            |
       | /v1/chat/completions                 |
       +------------------+-------------------+
                          |
             +------------+-------------+
             |                          |
             v                          v
 +---------------------------+  +---------------------------+
 | tasks/                    |  | computer/                 |
 | simple_task.py            |  | controller.py             |
 | structured_tools.py       |  | screen.py                 |
 | browser_cdp.py            |  | windows.py                |
 | cancel_state.py           |  | vision_locate.py          |
 +-------------+-------------+  +-------------+-------------+
               |                              |
               | bridge commands              | screenshots,
               v                              | mouse/keyboard
 +---------------------------+                v
 | Perfil persistente Myra   |       +-------------------------+
 | cookies/logins próprios   |       | Windows desktop/apps    |
 +-------------+-------------+       +-------------------------+
               |
       CDP em 127.0.0.1
               |
               v
 +---------------------------+
 | Chrome/Chromium           |
 | active tab / navigation   |
 | click / type / scroll     |
 +---------------------------+

  agent.py ---- HTTP :11434 ----> Ollama (local LLM)
  computer/vision tools -- HTTP :8081 --> llm-eyes / llama-server
  MYRA Desktop/widget -- local --> FastAPI :8000
  MYRA Desktop ---- local data dir ----> conversations/memory

  Optional:
  Tauri widget <---- task state / SSE events ----> FastAPI
```

## Components

| Component | Responsibility |
|---|---|
| MYRA Desktop | Own chat/platform interface (Tauri), no OpenWebUI/Docker. |
| Tauri widget | Desktop mascot/widget and task status UI; optional local build. |
| Chrome/Chromium via CDP | Real tabs/actions with no extension; Myra-owned persistent profile by default, user profile optional with Chrome limitation. |
| `agent.py` | FastAPI application, API routes, tool registration, task endpoints and OpenAI-compatible chat endpoint. |
| `tasks/simple_task.py` | Adaptive planner/executor loop and tool selection; observe → act → verify → recover cycle with pause/resume support. |
| `tasks/autonomy.py` | Goal verification (`verificar`) and failure recovery (`recuperar`) with blocked-action signatures and explicit limits. |
| `tasks/task_store.py` | Task persistence in SQLite: goal, current step, history, state, timestamps and audit events; enables resume after pause or crash. |
| `tasks/structured_tools.py` | Structured web and YouTube discovery helpers. |
| `tasks/browser_cdp.py` | Launches/attaches Chrome on a 127.0.0.1 CDP port; persistent Myra profile by default, optional user profile, honest failure. |
| `tasks/cancel_state.py` | Shared cancellation state for tasks. |
| `computer/controller.py` | Desktop mouse/keyboard actions. |
| `computer/screen.py` | Screen capture. |
| `computer/windows.py` | Window listing and focus. |
| `computer/vision_locate.py` | Locates screen elements from descriptions and exposes locate/click/type operations. |
| Ollama | Runs the configured local language model. |
| llm-eyes | Separate local vision inference service. |
| Docker | Optional plugin only; not required for the interface. |

## Default local ports

| Port | Service | Connection |
|---:|---|---|
| 8000 | MYRA FastAPI | Local backend API; Docker clients may use `host.docker.internal:8000`. |
| 8081 | llm-eyes / vision server | Local vision inference endpoint, when enabled. |
| 11434 | Ollama | Local LLM inference endpoint. |
| — | (removed) | No OpenWebUI/proxy port; interface is the desktop app. |

These are documented defaults, not a guarantee that every service is running or mapped to these ports. Check local environment variables, Docker port mappings and launch scripts.

## Request flow

1. The user sends a message through the MYRA Desktop interface.
2. MYRA Desktop calls the FastAPI endpoint; tools run in the backend.
3. `agent.py` passes a task to `tasks/simple_task.py`, which selects a tool and parses its result.
4. Planner browser actions keep the published browser_* tool names and execute through CDP in agent.py, with no extension.
5. The default profile is Myra's own persistent profile (sign in once there); the user's Chrome profile is an explicit settings option and Chrome may refuse CDP control of the main profile, which is reported honestly.
6. For visual interaction, `computer/vision_locate.py` captures/analyses the screen using its OCR/fuzzy-match/LLM pipeline, returns coordinates, and can invoke click/type actions.
7. For local reasoning, the configured LLM is called through Ollama on port 11434. Vision inference is served separately through llm-eyes on port 8081.
8. The planner uses the tool result to decide the next step until it finishes, fails, or reaches the step limit. Task state/events can update the widget.
9. After each state-changing action, `computer/observer.py` judges the outcome and `tasks/autonomy.py` verifies the goal; failures produce a recovery directive, blocked actions, or an explicit failure reason. Progress is persisted by `tasks/task_store.py`, so a task can be paused (`/task_pause`) and resumed (`/task_resume`) without losing context — including after a crash.

### OpenAI-compatible chat routing

POST /v1/chat/completions is the single chat entry point for the myra-agent model; no external chat UI is required. Ordinary questions use the configured local Ollama chat model, while explicit computer actions go through the existing POST /task_simple route so task state, cancellation, persistence, and widget events remain centralized. The planner keeps the existing browser_* tool names, but their registered implementations use Chrome through CDP with no extension, in Myra's persistent profile by default. Task status/control and current-time requests reuse existing backend routes. A short local chat history is stored per stable user_id/chat_id under %LOCALAPPDATA%\MYRA\myra_chat_memory.json (legacy file migrated by copy, never deleted); explicit IDs are read from request metadata/body or headers `X-Myra-Chat-Id` / `X-Myra-User-Id`. If the provider omits IDs, MYRA falls back to a fingerprint of the first user message in the supplied history. When the client sends a full conversation, that incoming history takes precedence. Important limitation: if the provider sends only the latest message and omits all conversation IDs, reliable per-chat persistence is impossible; callers should forward a stable chat ID rather than using shared per-user history, which could mix conversations.

## Databases and persistence

- **Browser profile:** Myra's persistent Chrome profile lives under the local data dir (`browser_profile`, or the previous dedicated `chrome_profile` when it already has logins); `MYRA_BROWSER_PROFILE` can override it.
- **Task store SQLite:** stores task goal, current step, history, state, timestamps and audit events for pause/resume and crash recovery. Default location is `%LOCALAPPDATA%\MYRA\myra_tasks.sqlite3` (or `~/.myra/myra_tasks.sqlite3`); `MYRA_TASK_DB` can override it (used by the tests).
- **Conversations:** MYRA Desktop syncs conversations to `myra_conversations.json` in the local data dir. Any old OpenWebUI Docker volume is untouched and no longer used.
- **Other state:** some features use JSON files or local workspace files, depending on the module.

## Security and operational notes

- The CDP debugging port is bound to 127.0.0.1 only; never expose it on the network.
- Use local-only networking unless access controls and firewall rules have been reviewed.
- Authenticated browser sessions can perform real actions. Supervise sensitive operations.
- Do not commit credentials, cookies, tokens, or personal data.
- Local model inference does not mean every feature is offline: web search, browsing, YouTube and email need network access.
