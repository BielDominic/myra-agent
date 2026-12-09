# Plataforma MYRA Desktop — integrada

> **Atualização 2026-12-09 (integração):** a fonte recuperada da branch
> `plataforma-myra-desktop` (`61ae3b0`) foi integrada **sem cópia morta**:
> `src/desktop.html|css|js`, `src/credentials-ui.js`,
> `src/desktop-platform.js|css` e janela `desktop` no mesmo Tauri do
> widget (`src-tauri/tauri.conf.json`: desktop + main 320×144 + overlay).
> Causa do "Biblioteca indisponível": a plataforma chamava o backend
> **sem Authorization** (401) e esperava `data.plugins`; agora injeta o
> token local via Tauri `get_local_token`, lê `data.catalog` e instala
> com `install-oneclick` mostrando permissões. Rotas antigas que não
> existiam foram implementadas de verdade em `tasks/routes_platform.py`
> (setup/runtime/voz/modelos/workspace/GitHub/credenciais sem devolver
> segredo/APIs com guarda SSRF/plugins validate-create-enable-disable/
> cognitivo sobre rotinas reais) ou devolvem erro honesto (ComfyUI sem
> workflow, Piper/Ollama ausentes). Novas abas **Multiagentes** e
> **Música** (fontes separadas, predominante salva), painel de código
> ao vivo na conversa, botão no topo para ocultar/ativar o widget,
> chamada só com ícone de telefone, idioma PT/EN na navegação,
> identidade preto/branco e responsivo. Validação na máquina Windows
> do Gabriel continua pendente (pull + ATUALIZAR-E-ABRIR.bat + capturas);
> stash local intacto. O texto histórico abaixo fica como registo do
> diagnóstico anterior.

---
# Plataforma "MYRA Desktop" — estado honesto e contrato de integração

> Verificado em 2026-12-09 contra o working tree deste repositório
> (HEAD `4231c6c`, com alterações não commitadas de outro marco presentes;
> todas as rotas citadas foram conferidas no código presente, não de memória).
>
> **Resumo:** a plataforma com sidebar *Chat / Atividades / Projetos /
> Code Studio / Pré-visualização / Ferramentas* e "Biblioteca da MYRA"
> **não existe neste repositório**. As mudanças recentes foram no
> **backend** (`agent.py`, `tasks/`) e no **widget** (`src/`, `src-tauri/`).
> A plataforma **não foi atualizada** — sem o código-fonte dela, ninguém
> consegue atualizá-la a partir daqui. Este documento regista a evidência,
> o contrato real do backend para ligar a plataforma quando a fonte subir,
> e o diagnóstico do "Biblioteca indisponível".

---

## 1. Evidência: o código da plataforma não está no repo

Busca literal (tracked e working tree, excluindo `.git`/`__pycache__`):

| Texto procurado | Ocorrências |
|---|---|
| `MYRA Desktop` | **0** |
| `Code Studio` | **0** |
| `Biblioteca da MYRA` | **0** |
| `Biblioteca indisponível` | **0** |
| `Atividades` / `Projetos` (sidebar) | **0** em `src/`, `docs/`, `README.md` (único hit: caminho de exemplo `D:\Projetos` em `docs/archive/`) |
| `Pré-visualização` | só "Pré-visualização ao vivo" do mascote no widget (`src/index.html`, `src/i18n.js`) |

Conclusão: o app que o Gabriel abre (janela com aquela sidebar) é
**outro código** — local na máquina dele, num stash não aplicado, ou um
app/fork não versionado. Não é gerado por nada que esteja neste repo.

### O que o repo realmente tem de interface

| Pasta | O que é | Estado |
|---|---|---|
| `src/` + `src-tauri/` | **Widget oficial Tauri** (`frontendDist: ../src`, janela 320×144, always-on-top). `src/index.html` é a ilha do widget: mascote, Hey Myra, miniplayer, configurações **Widget \| Plataforma** e painéis (Biblioteca, Conectores, Aprovações, Documentos, Objetivos, …). É aqui que identidade P&B, mascote e configurações separadas vivem hoje. | Ativo, é o que mudou |
| `clients/webui-custom/` | **Não é uma plataforma própria**: é customização do **Open WebUI** de terceiros — `nginx.conf` faz proxy para `open-webui-custom:8080` e injeta título/favicon via `sub_filter`, `static/custom.css`, favicons e scripts Python legados de patch. Não há fonte de sidebar/chat aqui. | Legado/opcional (Docker) |
| `clients/mobile-ios/` | Scaffold SwiftUI (`MyraMobileApp.swift`, `ContentView.swift`, `RemoteAPI.swift`); nem é projeto Xcode ainda. Fala com `/remote/v1/*` (auth própria). | Scaffold |
| `clients/browser-extension/` | Extensão Chrome MV3 (bridge). | Ativo |
| `clients/widget/`, `clients/widget-tauri/` | Widgets antigos, mantidos até cobertura provada do oficial. | Legado |
| `tools/` | Ferramentas no formato Open WebUI (browser/code/visuals), não UI. | Ativo |

Ou seja: **não há nenhuma pasta de "plataforma desktop"** (sem
`platform/`, `desktop/`, `frontend/`). Se a "MYRA Desktop" for um fork
local do Open WebUI ou um app Tauri/Electron separado, a fonte dele
nunca entrou aqui.

## 2. O que mudou recentemente (e o que não mudou)

Commits recentes na `main` local:

- `4231c6c` documentos PPTX/XLSX/DOCX reais, painel planejador, modularização plugins
- `1630f28` separar configurações do widget e da plataforma *(no widget)*
- `ef17b81` fix do widget compacto/completo, fundo opaco, fontes embutidas
- `084ea17` planejador geral, documentos locais, Telegram/iOS hardening
- `dae5187` executor multiagente, consolidação de memória, tarefa longa

Tudo **backend + widget**. Nada disso altera visualmente uma plataforma
separada: no máximo, ela passa a *poder* chamar rotas novas (§3) — mas
só se o código dela as chamar, com auth e origem certas (§4). A queixa
"nenhuma mudança lá, só widget" está **correta** e é o comportamento
esperado enquanto a fonte da plataforma não subir.

## 3. Contrato do backend (pronto para integrar)

### 3.1 Base, auth e CORS — verificar antes de qualquer rota

- **Base:** `http://127.0.0.1:8000` (FastAPI/uvicorn; `MYRA_BIND_HOST` /
  `MYRA_BIND_PORT` no arranque direto, `MYRA_HOST` / `MYRA_PORT` no
  `start.sh`). Backend é **loopback por padrão** — não expor à rede.
- **Saúde sem auth:** `GET /` → `{"status":"online","agent":"myra","version":…}`.
  É a **única** rota GET isenta (além de `OPTIONS`, `/browser_bridge/*`
  e `/remote/v1/*`, que têm auth própria).
- **Auth local obrigatória** (`tasks/local_auth.py`, middleware global,
  `MYRA_AUTH_MODE=enforce` por padrão): toda a outra rota exige
  `Authorization: Bearer <token local>`. O token é gerado fora do repo:
  - Windows: `%LOCALAPPDATA%\Myra\local_token`
  - macOS: `~/Library/Application Support/MYRA/local_token`
  - Linux: `~/.local/share/myra/local_token`
  - ou env `MYRA_LOCAL_TOKEN` / `MYRA_LOCAL_TOKEN_FILE`.
  O widget lê o mesmo arquivo via comando Tauri `get_local_token`
  (`src-tauri/src/lib.rs`) e injeta o header em `myraAuthFetch`
  (`src/main.js`). **A plataforma tem de fazer o equivalente** — ler o
  arquivo (app nativo/Tauri) ou receber o token por env/config local;
  nunca hardcodar nem commitar o token.
- **Erros de auth:** `401 {"status":"erro","result":"não autorizado"}`
  (sem token ou token errado) · `403 …"escopo insuficiente"` (token
  válido, escopo fraco). Escopos: `read` (todos os GET e POSTs de
  leitura listados em `local_auth.py`), `write` (POST por padrão),
  `execute` (ex.: `/task_simple`, `/plugins/install`, `…/install-oneclick`,
  `/tasks/{id}/control`, `/v1/chat/completions`), `pc` (rotas de
  desktop/visão). O token principal tem todos; tokens por escopo via
  `MYRA_READ_TOKEN`/`MYRA_WRITE_TOKEN`/`MYRA_EXECUTE_TOKEN`/`MYRA_PC_TOKEN`.
- **CORS** (`agent.py`): origens permitidas por padrão —
  `http://127.0.0.1:8080`, `http://localhost:8080`,
  `http://127.0.0.1:3000`, `http://localhost:3000`, `tauri://localhost`,
  `http://tauri.localhost`, `https://tauri.localhost`;
  métodos `GET, POST, OPTIONS`; headers `Authorization, Content-Type`;
  `allow_credentials=False`. `MYRA_CORS_ORIGINS` (lista separada por
  vírgulas) **substitui** a lista padrão, não acrescenta. Se a
  plataforma servir noutra origem (ex.: dev server `5173`, `file://`,
  outro esquema Tauri/Electron), o browser bloqueia antes de a rota
  responder — é preciso acrescentar a origem real a `MYRA_CORS_ORIGINS`
  (mantendo as restantes) ou servir a plataforma numa origem já listada.
- **Formato:** JSON; sucesso costuma ser `{"status":"ok", …}`, erro
  `{"status":"erro","result":"…"}` com HTTP 4xx/5xx. Rotas de preview
  HTML e o SSE de eventos também exigem o header — um `<iframe src>`
  ou `EventSource` simples **não** envia `Authorization`; buscar com
  `fetch` autenticado e injetar via `srcdoc`/blob (é o que o widget faz).

### 3.2 Biblioteca / plugins (`tasks/routes_plugins.py`, `agent.py`)

| Rota | Escopo | Contrato |
|---|---|---|
| `GET /plugins/catalog?q=&category=` | read | → `{"status":"ok","catalog":[{name,title,description,category,scopes,sha256,installed,enabled,pronto,precisa,…}]}` — **é esta a rota da Biblioteca** (o widget usa-a em `src/panels.js: loadLibrary`) |
| `GET /plugins` | read | plugins registados/instalados → `{"status":"ok","plugins":[…]}` |
| `POST /plugins/{name}/install-oneclick` `{granted_scopes, config, origem}` | execute | instalação em segundo plano → `{"status":"ok","job":{id,estado,passos,…}}`; 404 se fora do catálogo |
| `GET /plugins/install-jobs/{job_id}` | read | progresso do job (polling até `estado` terminal; nunca fingir "pronto") |
| `POST /plugins/install` `{name, granted_scopes, config, origem}` | execute | variante síncrona; 422 com `job` se não ficar pronto |
| `GET /plugins/{name}/health` | read | healthcheck real do plugin |
| `POST /plugins/{name}/uninstall` · `POST /plugins/{name}/rollback` | write | desinstalar / reverter |
| `POST /plugins/import` `{path, granted_scopes}` | execute | importar plugin local (403 sem permissão, 422 inválido) |
| `POST /plugins` · `POST /plugins/{name}/enabled` | write | registar / ativar-desativar |
| `POST /plugins/youtube-transcricao/transcrever` `{url, lang}` | execute | transcrição YouTube |
| `POST /plugins/video-foto/processar` `{caminho, acao, largura}` | execute | caminho confinado ao workspace |
| `POST /plugins/instagram-autopost/publicar` `{image_url, legenda, confirmado}` | execute | só publica com `confirmado:true` |
| `GET /monitors` · `POST /monitors` `{tipo,titulo,url,preco_alvo}` · `POST /monitors/check` `{id?}` | read/write/execute | monitores preço/voo |
| `GET /ollama/models` · `POST /ollama/pull` `{model}` | read/execute | modelos locais (503 se Ollama parado) |

### 3.3 Conectores (`tasks/routes_plugins.py`)

| Rota | Escopo | Contrato |
|---|---|---|
| `GET /connectors/status` | read | → `{"status":"ok","connectors":{ollama,docker,home_assistant,gmail,github,rss,wikipedia,openstreetmap,obsidian,…:{conectado,motivo}}}` — estado honesto, sem fingir conexão |
| `POST /connectors/wikipedia` `{title, lang}` | read | resumo Wikipédia |
| `POST /connectors/rss` `{url, limit}` | read | itens do feed |
| `POST /connectors/osm` `{query}` | read | geocoding OpenStreetMap |
| `GET /music/status`, `/music/spotify/auth?redirect_uri=`, `/music/deezer/auth?redirect_uri=`, `/music/spotify/search?q=&limit=`, `/music/youtube/embed?url=&autoplay=` · `POST /music/spotify/control`, `/music/queue` | read/write | música (`tasks/routes_media.py`) |
| `GET /telegram/status`, `/telegram/setup` · `POST /telegram/setup/{pair-code,token,test,revoke}`, `/telegram/start`, `/telegram/stop` | read/execute | bot do próprio utilizador |

### 3.4 Documentos (`tasks/routes_phases.py`)

| Rota | Escopo | Contrato |
|---|---|---|
| `GET /documents` | read | → `{"status":"ok","documentos":[…],"capacidades":{…}}` |
| `POST /documents/generate` `{tipo: documento\|apresentacao\|planilha, formato: pdf\|docx\|pptx\|xlsx\|…, nome, titulo, secoes\|slides\|colunas+linhas, sobrescrever}` | write | gera binário real no workspace → `{"status":"ok","result":{…},"preview_url":"/documents/preview?nome=…"}` |
| `GET /documents/preview?nome=` | read | HTML de preview (fetch autenticado + `srcdoc`; 404 se não existir) |
| `POST /files/read`, `/files/ask`, `/files/upload` · `GET /files/formats` | read/write | ler/perguntar sobre ficheiros com fontes |

### 3.5 Planejador (`tasks/routes_phases.py`)

`POST /planner` (write) — mesma rota para painel, chat, Hey Myra,
Telegram e widget. Payload: `{acao, objetivo, pasta?, plan_id?,
orientacao?, motivo?, origem?, limite_passos?, allow_network?}` com
`acao ∈ plan | execute/executar/retomar | state | steer/orientar |
interrupt/interromper | pause/pausar | cancel/cancelar`.
Resposta `{"status":"ok","result":{…passos/checkpoints/evidência…}}`;
confinado a `<workspace>/<pasta>`; aprovações sensíveis pendem (§3.6).
Relacionadas: `POST /long-task/loja-local`, `GET|POST /multiagent/plans`,
`POST /multiagent/plans/{plan_id}/{run,control}`, `GET|POST /goals`,
`POST /goals/{goal_id}/{checkpoint,control}`, `GET /goals/{goal_id}/report`.

### 3.6 Execução / chat / aprovações (`agent.py`)

| Rota | Escopo | Contrato |
|---|---|---|
| `POST /task_simple` `{objetivo, max_passos=15, origem, task_id?}` | execute | executa tarefa registada na fonte única desde o início (`origem` normalizada: chat/telegram/voz/widget/remoto/rotina/…; desconhecida → `sistema`) |
| `GET /task_status` · `GET /tasks/snapshot` | read | snapshot da execução atual |
| `GET /tasks/history?limite=30` · `GET /task_timeline/{task_id}` · `GET /task_detalhe/{task_id}` | read | histórico e timeline |
| `GET /task_events` | read | SSE: snapshot inicial + replay por `Last-Event-ID` + eventos ao vivo (fetch streaming com header, não `EventSource`) |
| `POST /tasks/{task_id}/control` `{acao}` · `POST /task_steer` `{task_id,…}` · `POST /task_pause` / `/task_cancel` `{task_id?}` · `POST /task_resume` `{task_id}` | execute | orientar sem parar, pausar, cancelar, retomar |
| `GET /approvals` · `POST /approvals` · `POST /approvals/{approval_id}/decide` | read/write | aprovações de ações sensíveis |
| `GET /notifications` · `POST /notifications/read` | read/write | notificações |
| `GET /code/panel?task_id=` · `GET /code/preview` | read | painel código/preview ao vivo (preview = HTML autenticado) |
| `POST /v1/chat/completions` · `GET /v1/models` | execute/read | formato OpenAI (é assim que o Open WebUI conversa com o backend) |
| `GET /hey-myra/status` · `POST /hey-myra/turn`, `/hey-myra/stream` | read/execute | chamada de voz Hey Myra |

### 3.7 Identidade / configurações / atualização

| Rota | Escopo | Contrato |
|---|---|---|
| `GET /identity?lang=pt-BR` | read | nome, versão, apresentação, capacidades, limites, privacidade |
| `GET /welcome?lang=` · `GET /welcome/popup` · `POST /welcome/popup/seen` | read/write | boas-vindas e pop-up de versão |
| `GET /terms?lang=` · `POST /terms/accept` `{version}` | read/write | termos e consentimento |
| `POST /settings` `{…}` | write | guardar definições da plataforma (**não existe `GET /settings`** — não inventar) |
| `GET|POST /widget/preferences` `{widget_autostart}` | read/write | preferência do widget (configurações separadas: widget ≠ plataforma) |
| `GET /update/status` · `POST /update/check` · `POST /update/apply` | read/write | atualização pelo GitHub |
| `GET /onboarding/status` · `POST /onboarding/complete` | read/write | primeira execução |

**Rotas que NÃO existem** (se a plataforma as chama, recebe 404):
`/biblioteca`, `/library`, `/platform`, `/desktop`, `/chat`,
`/projects`, `/projetos`, `/atividades`, `/ferramentas`, `GET /settings`.

## 4. Por que "Biblioteca indisponível" pode acontecer + diagnóstico

A mensagem é da plataforma (não existe no repo), mas quase certamente
significa que a chamada ao catálogo falhou. Causas possíveis, por ordem
de probabilidade:

1. **Backend parado ou porta errada** — a plataforma aponta para
   `127.0.0.1:8000` mas o `agent.py` não está a correr (ou corre noutra
   porta via `MYRA_BIND_PORT`), ou aponta para a porta do Open WebUI
   (3000/8080) em vez do backend (8000). Sintoma: *connection refused*.
2. **Sem token / token errado** — a plataforma não lê
   `%LOCALAPPDATA%\Myra\local_token` (ou lê de outro utilizador/perfil,
   ou tem um token antigo hardcoded de antes de o arquivo ser
   regenerado). Sintoma: **401**. É a causa mais provável se a
   plataforma foi feita antes da auth local obrigatória.
3. **Rota errada** — chama `/biblioteca`, `/library` ou similar em vez
   de `GET /plugins/catalog`. Sintoma: **404**.
4. **CORS** — a origem da plataforma não está na lista (§3.1); o browser
   bloqueia e o JS só vê "Failed to fetch". Sintoma: erro de CORS na
   consola, sem status HTTP.
5. **Escopo insuficiente** — token só de leitura a tentar instalar.
   Sintoma: **403** (afeta instalar, não listar).
6. **Mixed content / esquema** — página `https://` a chamar
   `http://127.0.0.1:8000`, ou app a chamar `localhost` resolvendo
   para IPv6 `::1` com backend só em `127.0.0.1`.

### Checklist de diagnóstico (na máquina do Gabriel, Windows)

```powershell
# 1) Backend vivo? (única rota sem auth)
Invoke-RestMethod http://127.0.0.1:8000/
#    Falhou/refused  -> backend parado ou porta errada. Arrancar com
#    ATUALIZAR-E-ABRIR.bat / start.ps1 e repetir.

# 2) Catálogo com o token local (sem imprimir o token)
$token = (Get-Content "$env:LOCALAPPDATA\Myra\local_token" -Raw).Trim()
Invoke-RestMethod http://127.0.0.1:8000/plugins/catalog `
  -Headers @{ Authorization = "Bearer $token" }
#    200 com catalog -> backend e Biblioteca OK; o problema está na
#                       plataforma (token/rota/CORS que ela usa).
#    401             -> token do arquivo não é o que o backend espera
#                       (outro perfil? MYRA_LOCAL_TOKEN definido?).
#    404             -> backend antigo/sem a rota: fazer pull + reiniciar.

# 3) Sem token tem de dar 401 (confirma que a auth está ativa)
try { Invoke-RestMethod http://127.0.0.1:8000/plugins/catalog } catch { $_.Exception.Response.StatusCode }
```

Depois, na plataforma: abrir a consola de rede (DevTools) na tela da
Biblioteca e registar **URL exata, status HTTP e erro de consola** da
chamada que falha. Com esses três dados, a causa sai da tabela acima
sem adivinhar. Comparar com o widget: se a Biblioteca do widget
(engrenagem → Plataforma → Biblioteca) carrega, backend+catálogo estão
bons e a falha é só da plataforma.

## 5. O que subir para integrarmos a plataforma

Para a identidade P&B, as configurações separadas (Widget | Plataforma)
e as funções chegarem à "MYRA Desktop", precisamos da **fonte dela**.
Gabriel ou o outro agente devem subir, numa **branch própria**
(ex.: `plataforma-desktop`), sem merge direto na `main`:

- [ ] A pasta-fonte completa da plataforma (ex.: `clients/desktop/` ou
      `platform/`), incluindo `package.json` + lockfile (ou
      `Cargo.toml`/`tauri.conf.json` se for Tauri) e o comando exato
      para correr/buildar.
- [ ] Como ela arranca hoje: porta/origem onde é servida, como abre
      (atalho, `.exe`, dev server), e onde guarda configurações.
- [ ] Onde e como ela chama o backend hoje (URLs hardcoded, se envia
      `Authorization`, de onde lê o token) — ou confirmar que não chama.
- [ ] Screenshots das telas (sidebar, Biblioteca com o erro, configurações).
- [ ] **Sem segredos nem dados**: nada de `.env`, tokens, `local_token`,
      chaves, dados pessoais, histórico de chat, `node_modules/`,
      `dist/`/builds nem binários — só fonte. Se houver segredo já
      commitado localmente, rodar o segredo antes de subir.

Com a fonte no repo, o trabalho seguinte é: aplicar a identidade
preto-e-branco premium (logo M, Michroma/Sora, claro/escuro),
separar configurações Widget | Plataforma como no widget, ligar
Biblioteca/Conectores/Documentos/Planejador/Execução às rotas reais
do §3 (com token local e origem CORS correta), e cobrir com testes —
sem remover nenhuma função existente da plataforma (paridade total).

Enquanto a fonte não subir, o estado honesto é: **backend e widget
atualizados; plataforma "MYRA Desktop" não atualizada e não
atualizável a partir deste repositório.**

## 5. Atualização 2026-12-09 — fonte publicada, integração pendente

A fonte foi publicada na branch `plataforma-myra-desktop`
(commit `61ae3b0`, `platform/myra-desktop/`, base `main` c1d7203).
A integração na `main` (unificar janelas Tauri widget+desktop sem
duplicar app, biblioteca/conectores ligados ao backend, configurações
da plataforma nela) está **pendente de confirmação expressa** para
processar esse conteúdo, porque a verificação de segurança do
ambiente sinalizou risco de execução ao lê-lo. Sem essa confirmação,
não declaramos a plataforma atualizada.

### Code Studio — melhorias pedidas (contrato, nada simulado)

Backend já existente: `GET /code/panel`, `GET /code/preview`
(`tasks/routes_media.py`, `tasks/code_preview.py`) e ferramentas de
código do planner. Ao integrar a plataforma, o Code Studio deve ter:

- Código nasce na conversa: painel ao vivo com arquivos, diff,
  terminal, testes e preview interativo, sem sair do chat.
- Edição calma no Code Studio: árvore de arquivos, abas, editor com
  syntax highlight e busca, executar/testar com saída real.
- Git: diff, commit e PR só com aprovação; navegador/preview
  responsivo; orientar/pausar/aprovar durante a execução.
- Erros clicáveis que levam à linha e propõem correção; histórico de
  versões com desfazer; abrir pasta/projeto real com permissões
  explícitas e confinamento.
- Qualquer estado simulado tem de estar rotulado como simulação;
  função sem backend real não aparece como pronta.

### Aba Multiagentes e toggle do widget (pedidos 2026-12-09)

- **Aba Multiagentes** na sidebar da plataforma, ligada ao backend
  real (`/multiagent*`, executor por papel pesquisa/código/desktop/
  revisão): criar objetivo, dependências, estado ao vivo por agente,
  ferramentas/permissões, aprovar/pausar/cancelar/orientar,
  resultados/evidências e histórico. Backend existe; a aba depende
  da integração da fonte da plataforma (acima).
- **Botão na barra do topo** para ocultar/ativar o widget: toggle com
  estado real, sem fechar backend nem plataforma, preferência
  persistida e sincronizada com autostart/configurações do widget
  (`/widget/preferences`, comando Tauri `set_widget_visible` já
  existem no widget), ícone/tooltip pt-BR/en.
- **Prompt da plataforma** ligado ao backend real (roteador/
  ferramentas, streaming ou polling, anexos, steering, estados/erro,
  histórico), sincronizado com widget/atividades; botão de chamada
  só com ícone de telefone, sem texto "Hey Myra" visível (widget já
  ajustado; plataforma ao integrar).
