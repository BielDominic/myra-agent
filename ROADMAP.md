# MYRA - Roadmap

[![Progress](https://img.shields.io/badge/Progress-Tracked_by_phase-blue?style=flat-square)]()
[![Active Phase](https://img.shields.io/badge/Active_Phase-35-blue?style=flat-square)]()
[![Phases](https://img.shields.io/badge/Phases-36-purple?style=flat-square)]()
[![Updated](https://img.shields.io/badge/Updated-2026-12-04-lightgrey?style=flat-square)]()
[![Language](https://img.shields.io/badge/Language-PT--BR_%7C_EN-green?style=flat-square)]()

**Documentacao disponivel em:** [Portugues](#portugues) | [English](#english)

---

<a id="portugues"></a>

## Portugues (PT-BR)

### Legenda

| Badge | Significado |
|-------|-------------|
| ![Concluida](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square) | Fase 100% pronta |
| ![Em progresso](https://img.shields.io/badge/-EM_PROGRESSO-yellow?style=flat-square) | Sendo trabalhada |
| ![Pendente](https://img.shields.io/badge/-PENDENTE-lightgrey?style=flat-square) | Planejada, nao iniciada |
| ![Bloqueada](https://img.shields.io/badge/-BLOQUEADA-red?style=flat-square) | Depende de outra fase |
| ![Cancelada](https://img.shields.io/badge/-CANCELADA-red?style=flat-square) | Descartada |

### Indice

- [Fases concluidas](#pt-fases-concluidas)
- [Proximas fases](#pt-proximas-fases)
- [Medio prazo](#pt-medio-prazo)
- [Longo prazo](#pt-longo-prazo)
- [Canceladas](#pt-canceladas)
- [Resumo por area](#pt-resumo)

---

<a id="pt-fases-concluidas"></a>

### Fases concluidas

#### FASE 25 - Visao com Coordenadas
![Concluida](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square)

**Meta:** vision_locate(descricao) retorna coordenadas X/Y

- [x] `/vision_locate(descricao)` - retorna dict com x, y, confidence
- [x] `/vision_click(descricao)` - localiza + clica
- [x] `/vision_type(campo_desc, texto)` - localiza + digita
- [x] Normalizacao de coordenadas (DPI, resolucao)
- [x] Fallback: OCR via Tesseract
- [x] Integracao no planner

**Ferramentas free:** llm-eyes (ja tem), Tesseract, OmniParser, UI-TARS

#### Base (FASES 0-10, 15-19)
![Concluida](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square)

- [x] Servidor FastAPI (`agent.py`) com ~90 rotas
- [x] Navegador (Playwright): 10 rotas
- [x] Visao (`see_image` via llama-server)
- [x] Email (IMAP/SMTP Gmail): 10 rotas
- [x] Utilitarias: hora, notas, clima, run_python
- [x] Arquivos (workspace): 7 rotas
- [x] Web search (DuckDuckGo)
- [x] Automacao PC (FASE 16): 12 rotas
- [x] Chats (FASE 10): 5 rotas
- [x] CodeAgent (FASE 17): 21 tools
- [x] Sistema de confirmacao de acoes destrutivas

#### YouTube (FASE 20)
![Concluida](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square)

- [x] 6 rotas: transcript, summarize, ask, save, list, read
- [x] FASE 20.1 - Deteccao automatica de idioma
- [x] Fix de encoding de VTT

#### Agente autonomo (FASE 22-light)
![Concluida](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square)

- [x] `tasks/simple_task.py` - planner + loop + retry
- [x] Rota `/task_simple`
- [x] Integracao com Open WebUI (`task_run`)
- [x] Fix do bug multilingue

#### Autonomia real (FASE 24.1-24.3)
![Concluida](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square)

- [x] **24.1** - Loop adaptativo (LLM decide 1 passo por vez)
- [x] **24.2** - Ferramentas estruturadas (6)
- [x] **24.3** - Cancelamento real via flag compartilhada

#### Bridge + Widget (FASE 24.4)
![Concluida](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square)

- [x] Extensao Chrome MV3 com 12 ferramentas
- [x] Polling serializado (setTimeout recursivo)
- [x] Widget Tauri com modo pilula/quadrado
- [x] Balao de fala, boca animada, olhos seguindo mouse
- [x] Travar posicao + sempre no topo (separados)
- [x] Configuracoes: tema, compacto, som, DND

#### Infraestrutura
![Concluida](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square)

- [x] Ollama com CUDA v12
- [x] Open WebUI em Docker
- [x] nginx proxy com sub_filter
- [x] Scripts `abrir_tudo.ps1`
- [x] Chrome com perfil dedicado
- [x] `OPENWEBUI_API_KEY` em env var

#### Documentacao
![Concluida](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square)

- [x] README.md profissional com badges
- [x] HANDOFF.md
- [x] ROADMAP.md (este arquivo)
- [x] .gitignore robusto

---

<a id="pt-proximas-fases"></a>

### Proximas fases

### FASE 32 - MYRA Workspace Nativo, Plugins e Code Studio
![Em progresso](https://img.shields.io/badge/-EM_PROGRESSO-yellow?style=flat-square)

**Objetivo:** trazer para a interface própria as experiências centrais do Open WebUI e criar um ambiente de programação completo.

- [x] Seleção individual e múltipla de conversas com exclusão por conversa e em massa; confirmação própria da interface.
- [x] Respostas com blocos HTML/CSS/JS convertidos em projeto local e preview dentro do chat.
- [x] Importação de imagens no Code Studio e suporte a arrastar/soltar assets para o preview.
- [x] Skills rápidas no composer: Programar, Pesquisar, Design e Revisar.
- [x] Ditado e leitura de respostas usando as APIs de voz disponíveis no WebView.
- [x] Encerrar widget e overlay quando a janela principal é fechada.
- [x] Instalador NSIS com Python 3.14.10, 50 wheels principais offline e Chromium do Playwright incluídos; setup do backend sem downloads do PyPI.
- [x] Primeira biblioteca de referências e fila local de fontes de plugins para avaliação.
- [x] Contrato de arquitetura de plugins documentado em docs/PLUGIN_ARCHITECTURE.md.
- [x] FASE 32-A inicial: API local de catálogo/validação/instalação/listagem/remoção de plugins declarativos (`GET /plugins`, `POST /plugins/validate`, `POST /plugins/install`, `DELETE /plugins/{plugin_id}`).
- [x] Validação estrita de manifesto, SemVer, IDs, entry point, licença, README, limites de ZIP, caminhos, symlinks, duplicados, SHA-256 e conteúdo UTF-8.
- [x] Apenas Skills/Prompts Markdown e texto; plugins executáveis, permissões/capacidades e scripts de instalação são recusados; instalação permanece desativada por padrão.
- [x] Instalação em staging com troca atômica e registro local em JSON; remoção bloqueada se registro indicar plugin ativo.
- [x] 13 testes de plugin passaram, incluindo API HTTP, traversal, tipo executável, permissões e duplicidade.
- [x] UI nativa de plugins conectada à API: importar ZIP, revisar manifesto/hash, confirmar, listar e remover pacotes desativados; smoke test Chromium com API simulada aprovado.
- [x] Corrigido `id="workbench"` ausente no Code Studio, que interrompia o registro de listeners no carregamento; smoke test sem erros JavaScript passou.
- [ ] Smoke test da interface contra o backend instalado após a próxima release; runtime de plugins ainda não existe.
- [ ] Runtime seguro de plugins executáveis, permissões por capacidade, ativação real, sandbox e rollback.
- [ ] Migrar as ferramentas e skills já existentes do Open WebUI para a interface nativa, preservando BrowserAgent e integrações atuais.
- [ ] Code Studio com editor de linguagem completo, console, logs, testes, árvore de projeto e preview responsivo.
- [x] Telegram: geracao/edicao local de imagens via ComfyUI, entrega real por `sendPhoto`, recebimento de fotos/documentos e analise visual; parser natural PT/EN ampliado e testado (79 testes).
- [ ] Interface nativa: anexos multimodais, geracao/edicao inline, galeria de resultados e sincronizacao com historico local.
- [x] STT/TTS locais com Whisper Small + Kokoro ONNX, selecao de modelos/vozes e transcricao de audio.
- [ ] Memória de projeto, sumarização contextual, busca semântica e controles de retenção.
- [x] Reorganizar backups, notas de contexto, relatórios de fase e scripts de patch em pastas dedicadas, preservando os arquivos locais.


#### FASE 33 - Runtime Local, Docker e Servidores
![Em progresso](https://img.shields.io/badge/-EM_PROGRESSO-yellow?style=flat-square)

**Objetivo:** administrar servicos locais e canais sem exigir infraestrutura hospedada.

- [x] API local de configuracao (`GET/PUT /runtime/config`) com persistencia por usuario.
- [x] Status do Docker Engine/Compose e inventario de containers MYRA (`GET /runtime/status`, `/runtime/containers`).
- [x] Compose gerenciado com Ollama e SearXNG opcional, volumes persistentes e portas limitadas a `127.0.0.1`.
- [x] Tela nativa para modo nativo/Docker/hibrido, endpoints, canais, provedores externos opcionais e acoes de container.
- [x] Acoes Docker limitadas a servicos/acoes allowlisted; segredo SearXNG aleatorio em arquivo por usuario; protecao contra conflito com portas de servicos nativos.
- [x] Teste de conectividade de endpoints locais e validacao de loopback.
- [x] Botoes de teste Whisper/Kokoro reportam prontidao real do modelo e do motor local.
- [x] 5 testes focados de runtime passaram; Compose `config -q` validado com Docker 29.8.0 / Compose 5.5.1.
- [ ] Healthchecks visuais continuos, recuperacao automatica, limites de CPU/RAM/VRAM e configuracao GPU apos teste de hardware.
- [ ] Container opcional do backend e servicos de dados, preservando o worker Windows no host para automacao de desktop.
- [ ] Cofre de credenciais, adaptadores reais de provedores externos, consentimento e limites de gastos.
- [ ] Conectar switches de canais ao estado real de Telegram, Browser Bridge e API remota; atualmente sao preferencias/configuracao.
- [ ] Teste de instalacao limpa, reinicio do Windows, offline cold-start e upgrade do instalador.

#### FASE 34 - Conversacao por Voz Local
![Em progresso](https://img.shields.io/badge/-EM_PROGRESSO-yellow?style=flat-square)

**Objetivo:** comandos falados e respostas naturais, sem enviar audio a servicos hospedados.

- [x] Captura de microfone pelo `MediaRecorder`; sem dependencia do `SpeechRecognition` hospedado.
- [x] Endpoint `/voice/transcribe` com faster-whisper, CPU INT8 e `local_files_only=True`; sem fallback para nuvem.
- [x] Kokoro TTS CPU/ONNX fixado no pacote core obrigatorio do instalador.
- [x] Modelo Kokoro v1.0 ONNX e pacote de vozes incluidos no payload do instalador; sem download no primeiro uso.
- [x] Vozes femininas/masculinas em portugues brasileiro, ingles americano e britanico.
- [x] Endpoint `/voice/speak` usa Kokoro local; fallback apenas para voz instalada no Windows/WebView, nunca para API hospedada.
- [x] Modelo multilingual faster-whisper-small CPU INT8 incluido no instalador para comandos offline.
- [x] Dicionarios Lexphon en-US/en-GB incluidos; politica `installed-only`, sem download de dicionario em runtime.
- [x] Deteccao automatica de idioma, escolha de voz, velocidade, envio automatico, leitura automatica e conversa continua configuraveis.
- [x] Comando de voz enviado automaticamente recebe resposta falada mesmo com leitura global desativada.
- [x] WAV gerado e validado para pt-BR, en-US e en-GB; selecao de vozes validada.
- [x] Round-trip TTS -> STT testado em portugues e ingles com modelo local small.
- [x] VAD local por RMS no Web Audio, segmentacao por silencio (850 ms), limite de trecho (8 s), cancelamento de eco e supressao de ruido do microfone.
- [x] Prototipo de ativacao "Hey MYRA" via Whisper local, com variantes de transcricao, som de confirmacao e indicador visual (desligado/escutando/processando/ativado/erro); preferencia persistida em `/runtime/config`.
- [x] Cancelamento da requisicao de transcricao ao desativar a escuta, evitando que um resultado atrasado envie um comando depois de desligar o microfone.
- [ ] Teste real de microfone/alto-falante no Tauri/WebView com dispositivo fisico; ainda nao homologado.
- [ ] Detector KWS dedicado para "Hey MYRA" (o prototipo atual segmenta fala e usa Whisper; nao e um detector de palavra-chave em tempo real).
- [ ] Testes de falsas ativacoes, ruido ambiente, distancia, sotaques e limiar configuravel.
- [ ] Selecao de microfone/saida, controle de volume e interrupcao de fala.
- [ ] Validar instalacao limpa, primeiro arranque sem internet e reinicio do Windows sem baixar modelos.

#### FASE 26 - Ciclo Autonomo Completo
![Em progresso](https://img.shields.io/badge/-EM_PROGRESSO-yellow?style=flat-square)

**Meta:** LLM age, observa, verifica, corrige

- [x] _observar() - avalia cada acao com resultado + LLM; screenshot enviado ao modelo visual local, com fallback textual (`computer/observer.py`).
- [x] _verificar(objetivo) - `tasks/autonomy.py::verificar`: so declara sucesso com evidencia do observer (acao ok + objetivo atingido); nunca declara sucesso sem evidencia.
- [x] _recuperar(erro) - `tasks/autonomy.py::recuperar`: nova estrategia sugerida por ferramenta, acoes bloqueadas por assinatura e limites explicitos (`MAX_TENTATIVAS_POR_ACAO`, `LIMITE_RECUPERACOES`).
- [x] Task persistence (retomar apos crash) - `tasks/task_store.py` (SQLite, `%LOCALAPPDATA%\MYRA\myra_tasks.sqlite3`) grava objetivo, passo, historico, estado e eventos; tasks de um processo morto viram `interrompido` no startup e sao retomadas por `/task_resume`.
- [x] Pausa/continua sem perder contexto - `POST /task_pause` interrompe no proximo ponto seguro e persiste o estado; `POST /task_resume` continua do passo seguinte com historico, observacoes, verificacoes e recuperacoes preservados.
- [x] Rotas de apoio: `GET /task_pendentes`, `GET /task_detalhe/{task_id}` (historico + eventos de auditoria).
- [x] Testes do ciclo: `tests/` com 43 testes (`python -m unittest discover -s tests -t .`) cobrindo verificacao, recuperacao, pausa/retomada, retomada apos crash, erros e rotas HTTP.
- [x] Validacao end-to-end com Ollama real (`qwen2.5:7b`): criacao de arquivo concluida por evidencia do observer, falha com motivo explicito e pausa/retomada com contexto preservado (executada em 2026-10-15).
- [x] Observacao com screenshot dedicado no observer, fallback textual se captura/modelo visual falhar.
- [x] Corrigir Unicode/encoding no `computer/vision_locate.py` standalone: a saida de stdout/stderr usa `backslashreplace` para caracteres fora da code page ativa.
- [x] Corrigir falso sucesso de `vision_locate`/`vision_click`/`vision_type`: alvo ausente, resposta incompleta ou coordenadas ausentes retornam `status: erro` e nao executam clique/digitacao.
- [x] Validar limites das coordenadas visuais antes de acionar o mouse, inclusive respostas antigas sem metadados de resolucao.
- [x] Rejeitar tipos invalidos em descricao e caminho do screenshot com erros estruturados, sem excecoes de tipo escaparem para o executor.
- [x] Verificacao deterministica de objetivos web: navegar nao satisfaz pedido de leitura, ler nao satisfaz pedido de clique, e extracao exige texto do corpo da pagina.
- [x] Validacao ao vivo do Chrome Browser Bridge (2026-10-24): `get_tabs`, nova aba `example.com`, leitura de DOM/texto e fechamento confirmado; abas preexistentes preservadas.
- [x] Validacao de `GET /task_pendentes`: rejeita limites negativos com HTTP 422 e normaliza inteiros acima de int64 sem perder tasks.
- [x] Revalidacao global em 2026-10-25 apos hardening do Browser Bridge: suite completa pytest passou com 1.148 passed, 9 skipped, 12 xfailed, 3.244 subtests e 1 warning; suite Browser Bridge passou com 92 testes e 171 subtests; teste de token malformado passou com 6 subtests. Commit/push d008332c.

#### FASE 27 - Overlay Visual TARS
![Concluida](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square)

**Meta:** ver o cursor animado, highlight, borda ativa

- [x] Janela Tauri transparente fullscreen, inicialmente oculta e nativamente click-through
- [x] Canal SSE conectado a `/task_events`
- [x] Cursor visual animado nos alvos publicados pelo sistema de visao
- [x] Highlight do alvo antes de `vision_click` / `vision_type`
- [x] Estados visuais (observando/pensando/executando/concluido/erro)
- [x] Trajetoria visual entre alvos sucessivos publicados
- [x] Cancelamento refletido visualmente quando o estado da task muda

#### FASE 27.5 - Integracao REA
![Concluida](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square)

**Repo:** https://github.com/morluto/rea
**Descricao:** ferramenta opcional de analise local de apps JavaScript/Electron.
**Licenca:** MIT | **Requer:** Node.js 22.19+, 24.11+ ou 26+.

- [x] Criado tasks/rea_tools.py com rea_status, rea_catalog e rea_analyze_javascript.
- [x] Ferramentas registradas no planner e regras para uso autorizado.
- [x] Analise limitada a raizes configuradas; sem instalacao global nem execucao no startup.
- [x] Validado em 2026-10-22 com MYRA_REA_ALLOWED_ROOTS apontando para C:\\computer-agent e analise REA bem-sucedida de widget-tauri\\ui.
- [x] Configuracao persistente por usuario: raizes autorizadas limitadas a `workspace`, `widget-tauri\ui` e `src-tauri\target\release`; Ghidra 12.1.4 + JDK 21 configurados no ambiente do usuario.
- [x] Conexao MCP real via SDK oficial e descoberta de 207 ferramentas com esquemas JSON.
- [x] Ponte MCP integrada: `rea_mcp_list_tools` e `rea_mcp_call`, allowlist explicita de 15 ferramentas de leitura, validacao de caminhos autorizados, limites de payload/timeout e encaminhamento controlado de variaveis Ghidra ao processo REA.
- [x] Validada chamada MCP real de `analyze_javascript_application` em `widget-tauri\ui`: Evidence com `status=ok`, respeitando a raiz autorizada.
- [x] Ghidra 12.1.4 validado em PE x64 de teste: `inspect_native_instruction`, `address_name` e `resolve_native_call_targets` retornaram Evidence; `inspect_go_binary` e `inspect_rust_binary` passaram no `myra-widget.exe` real.
- [x] Validacao ponta a ponta pela API MYRA (2026-10-25): argumentos diretos do planner normalizados, `inspect_native_instruction` retornou Evidence real (`INT3`, bytes `cc`, 1 byte) no PE x64 de teste; timeout estendido e limitado para operacoes Ghidra demoradas; 18 testes REA passam.
- [x] `PHASE27_5_REA.md` atualizado com resultados e limites verificados. A analise Ghidra completa do `myra-widget.exe` excedeu o prazo do provedor; esse resultado continua explicitamente nao aprovado, embora a analise estatica Go/Rust do mesmo alvo tenha passado.
- [x] Smoke test de provedor concluido: Ghidra suporta inspecao de instrucao/endereco e resolucao de chamadas; `current_document/current_address/current_procedure` sao especificos do Hopper GUI e nao suportados no Windows.

**Aviso legal:** usar somente software proprio ou explicitamente autorizado. Detalhes em PHASE27_5_REA.md.

### FASE 28 - Controle Remoto (Tailscale + Telegram)
![Concluida](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square)

##### 28.1 - Infra de acesso remoto (Tailscale)
- [x] Diagnostico local implementado em tasks/remote_access.py e GET /remote_access/status; nao lista peers nem expoe a API.
- [x] Instalacao e passos de conexao documentados em PHASE28_1_TAILSCALE.md.
- [x] Cliente Tailscale 1.104.2 instalado no Windows; estado `Running` e IPv4 Tailscale atribuido.
- [x] Adicionar/autenticar o iPhone no mesmo tailnet. Validado em 2026-10-25: peer `iphone181` (iOS) online em `100.112.204.30`; `tailscale ping` respondeu via DERP(lhr) em ~106-129 ms.
- [x] Tailscale Serve HTTPS configurado para encaminhar exclusivamente `/remote/v1` a `http://127.0.0.1:8000/remote/v1`; validado em 2026-10-25: Bearer correto retorna HTTP 200, sem token retorna HTTP 401 e `/`, `/telegram/status`, `/remote_access/status`, `/openapi.json` e `/docs` retornam HTTP 404. Sem Funnel nem portas publicas.

##### 28.2 - Telegram Bot
- [x] Bot e allowlist configurados no ambiente do Windows sem expor segredos.
- [x] Long polling em tasks/telegram_bot.py; sem webhook, porta publica ou necessidade de expor FastAPI.
- [x] Comandos implementados: /task, /status, /cancel, /pause, /resume, /screenshot, /see, /tasks, /taskinfo, /ping, /models, /model, /newchat e /help.
- [x] Allowlist MYRA_TELEGRAM_ALLOWED_CHAT_IDS; bot desativado sem token/allowlist.
- [x] HTTP 409 interrompe polling local para evitar conflito repetitivo; start() evita threads concorrentes durante encerramento.
- [x] Poll bem-sucedido limpa erro transitorio antigo em `/telegram/status`; teste de regressao cobre recuperacao apos timeout.
- [x] Backend reiniciado apos a correcao; `/telegram/status` confirmou `running=true` e `last_error=null`; `/remote_access/status` confirmou Tailscale `connected` e `api_exposed=false`; a API segue limitada a 127.0.0.1.
- [x] API real do Telegram validada via `getMe`; `getWebhookInfo` confirmou ausencia de webhook (o transporte e long polling).
- [x] Upload real de screenshot para o chat autorizado validado em 2026-10-26; o Telegram aceitou a foto e o helper retornou `photo_uploaded=true`.
- [x] Falha de upload agora e reportada corretamente; a rotina retorna sucesso somente apos o Telegram aceitar `sendPhoto`, com teste de regressao.
- [x] Rotas locais /telegram/status, /telegram/start e /telegram/stop.
- [x] Validacao funcional confirmada pelo usuario (2026-10-26): Telegram funcionou; manter observacao operacional e revalidar se a falha voltar.
- [x] Regressao 2026-10-26: a ausencia de resposta foi associada a HTTP 409 por pollers duplicados. Mutex Windows por hash do token impede uma segunda instancia; apos reiniciar, `/telegram/status` confirmou `running=true` e `last_error=null`; teste real do mutex confirmou primeira instancia aceita e segunda bloqueada.
- [x] Ajuste de qualidade de pesquisa eleitoral (2026-10-26): perguntas sobre eleicoes brasileiras priorizam resultado final, TSE, candidato eleito, votos e percentuais; aumentada a coleta para 8 resultados e reforcado o prompt para nunca declarar ausencia de resultado sem evidencias. Testes Telegram: 42 passaram.
- [x] Pedidos diretos `Abra os meus arquivos` e `Abra o Chrome` agora usam `/pc_open_application`; perguntas sobre eleicoes/fatos atuais usam `/web_search`, com resposta ou erro explicito. Os 40 testes de `tests/test_telegram_bot.py` passaram; o endpoint real de busca retornou fontes do TSE.

#### FASE 30 - Distribuicao
![Em progresso](https://img.shields.io/badge/-EM_PROGRESSO-yellow?style=flat-square)

- [x] `npm install` reproduzivel com `package-lock.json`; `cargo tauri build` gerou `myra-widget.exe` (release)
- [x] Instalador NSIS gerado e smoke-testado: instalacao silenciosa em diretorio temporario, executavel `MYRA` abriu/respondia, desinstalacao concluiu; artefatos temporarios removidos
- [x] Auto-start no boot opt-in por usuario via HKCU Run; menu da bandeja consulta o registro como fonte da verdade e sincroniza a marcacao mesmo em caso de falha; teste real de reboot pendente
- [x] Bandeja do sistema (menu Mostrar MYRA/Sair implementado; smoke visual no Windows pendente)
- [x] Notificacao nativa Windows para conclusao/erro; respeita Nao Perturbe e usa texto generico para nao expor dados da tarefa; smoke test real do toast pendente
- [x] Indicador de conexao no widget (accent conectado; vermelho e tooltip quando API local offline)

#### BACKLOG FUTURO (APOS FASE 30) - App iOS Nativo
![Adiado](https://img.shields.io/badge/-ADIADO%20ATE%20POS%20DISTRIBUICAO-blue?style=flat-square)

**Decisao do usuario (2026-10-26):** nao concluir o iOS nas fases atuais. Preservar integralmente o codigo, projeto Xcode, API remota, Siri e WidgetKit; retomar somente depois da distribuicao da MYRA. Este backlog nao bloqueia a conclusao das fases atuais.

##### Integracao CarPlay (adiada para apos distribuicao)
![Pendente](https://img.shields.io/badge/-PENDENTE-lightgrey?style=flat-square)

**Caminho:** Audio App (aparece como player no CarPlay)

- [ ] Base iOS shell + Tailscale
- [x] TTS Kokoro + STT Whisper (offline)
- [ ] CarPlay Audio App framework
- [ ] MPNowPlayingInfoCenter
- [ ] Botoes do volante mapeados
- [ ] Publicacao (opcional: TestFlight)

##### App iOS Nativo e API remota (preservado)
- [x] API Bearer separada: GET /remote/v1/status, POST /remote/v1/task e POST /remote/v1/cancel.
- [x] Token ausente desativa API com HTTP 503; token ausente/invalido retorna HTTP 401; limites de tarefa e conflito cobertos por testes.
- [x] Servidor legado corrigido para escutar em 127.0.0.1, nunca 0.0.0.0 por padrao; verificado apos restart.
- [x] Script scripts/setup_remote_api.ps1 gera token aleatorio de 256 bits e salva no ambiente de usuario Windows.
- [x] App SwiftUI em mobile-ios/MyraMobile: status, envio/cancelamento, HTTPS remoto e token no Keychain.
- [x] AppIntents Siri para enviar tarefa e consultar estado; build CI macOS aprovado em 2026-10-25 (run 40198612123, commit bb87cb41), incluindo o target WidgetKit.
- [x] WidgetKit Home Screen/Lock Screen com estado/progresso, timestamp de atualizacao e sem texto de tarefa sensivel.
- [x] App e Siri rejeitam URLs com credenciais, query/fragmento ou caminho diferente de `/remote/v1`, evitando enviar o Bearer token a uma rota de API diferente.
- [x] Entitlements App Group group.com.myra.mobile incluidos no app e extensao; requerem registro Apple Developer para assinatura/dispositivo.
- [x] Projeto Xcode e workflow macOS de build sem assinatura em .github/workflows/ios-mobile-build.yml.
- [x] Testes direcionados: 41 passed, 1 warning (test_telegram_bot, test_remote_api_auth, test_remote_access); suite completa apos ajuste do fallback de sintese: 1.129 passed, 9 skipped, 31 xfailed, 1 warning e 3.231 subtests (261,91s).
- [x] Build CI do target WidgetKit confirmado no runner macOS (run 40198612123, sucesso).
- [ ] (Pos-distribuicao) Registrar App Group na conta Apple Developer e validar assinatura/instalacao no dispositivo.
- [x] Gerar token remoto aleatorio de 256 bits, salva-lo no ambiente de usuario e reiniciar o backend. Validado em 2026-10-25: `GET /remote/v1/status` retorna HTTP 200 com Bearer correto e HTTP 401 sem token; a API continua vinculada somente a `127.0.0.1:8000`.
- [x] Tailscale Serve HTTPS configurado exclusivamente para `/remote/v1`; testes negativos confirmam HTTP 401 sem Bearer e HTTP 404 para raiz, Telegram, diagnostico local, OpenAPI e docs. Nenhum Funnel ou porta publica foi habilitado.
- [ ] (Pos-distribuicao) Testar status, tarefa, cancelamento, Siri, widget e reconexao no iPhone real via Tailscale. Validacao PC-side via HTTPS/Tailscale: duas tarefas abriram Calculadora e Notepad e chegaram a `done` com UI Automation; tarefa concorrente recebeu HTTP 409 e `POST /remote/v1/cancel` retornou estado `idle`. Ollama foi reiniciado, geracao local validada e sintese LLM normal confirmada na segunda tarefa.
- [ ] (Pos-distribuicao) Implementar/validar APNs push; exige Team ID, chave APNs e registro do dispositivo, ainda nao configurados.

#### FASE 31 - Interface Propria
![Em progresso](https://img.shields.io/badge/-EM_PROGRESSO-yellow?style=flat-square)

**Estado real em 2026-11-21:** workspace desktop nativo HTML/CSS/JS em uso; nao e Svelte/SolidJS. A interface principal nao depende do Open WebUI para abrir o chat e executar as funcoes locais, mas ainda existem componentes de compatibilidade no repositorio.

- [ ] Design (Figma)
- [x] Frontend desktop nativo HTML/CSS/JavaScript (decisao arquitetural; migracao Svelte/SolidJS nao adotada)
- [ ] WebSocket com agent.py (estado e tarefas ainda usam polling em partes da interface)
- [ ] Chat com markdown completo (mensagens ainda nao oferecem renderizador Markdown completo)
- [x] Painel de tasks em execucao no widget flutuante, com etapas, pausa/retomada/cancelamento ligados ao backend
- [ ] Migracao e remocao integral de toda compatibilidade Open WebUI (chat desktop nativo ativo; compatibilidade residual documentada)


---

<a id="pt-medio-prazo"></a>

### Medio prazo

#### FASE 22.5+ - Polimento do agente
- [ ] Melhorar responder (respostas diretas)
- [ ] Mais ferramentas no task_run
- [ ] Logs estruturados
- [ ] Modo "vou perguntar antes de agir"

#### FASE 24.5 - Persistencia SQLite
![Concluida pela FASE 26](https://img.shields.io/badge/-CONCLUIDA-brightgreen?style=flat-square)

- [x] Tasks sobrevivem a restart - `tasks/task_store.py` + `/task_resume` (tasks de um processo morto ficam `interrompido` no startup)
- [x] Historico consultavel - `GET /task_detalhe/{task_id}` (historico + eventos) e `GET /task_pendentes`
- [x] Schema SQLite - tabelas `tasks` e `task_eventos` em `%LOCALAPPDATA%\MYRA\myra_tasks.sqlite3`

#### FASE 14 - Voz e Audio
- [ ] TTS + Whisper
- [ ] Wake word ("MYRA, ...")
- [ ] Conversa por voz continua
- [ ] Escolha de voz

#### FASE 20.5-20.11 - YouTube avancado
- [ ] Whisper pra videos sem legenda
- [ ] Vimeo, outros sites
- [ ] Extrair MP3
- [ ] Baixar video
- [ ] Playlists
- [ ] Cache de transcricoes
- [ ] Vision sobre frames

#### FASE 12 - Geracao de midia
- [ ] Geracao de imagem (API free)
- [ ] Edicao (crop, resize, filtro)
- [ ] Remocao de fundo
- [ ] Upscale
- [ ] OCR

#### FASE 15 - Arquivos avancados
- [ ] Ler PDFs
- [ ] Ler Excel/CSV
- [ ] Ler Word/DOCX
- [ ] Ler PowerPoint
- [ ] Converter formatos
- [ ] Acesso fora do workspace
- [ ] Compactar/descompactar
- [ ] Hash, diff
- [ ] Monitorar pastas

#### Web avancado
- [ ] Baixar arquivos via navegador
- [ ] Formularios multi-step
- [ ] Login automatico
- [ ] Screenshot de elemento
- [ ] Extrair tabelas
- [ ] Detectar CAPTCHA
- [ ] iFrames e shadow DOM
- [ ] Cookies e localStorage
- [ ] Bloquear ads/trackers

#### Computer Use avancado
- [ ] Drag and drop
- [ ] Clipboard
- [ ] Maximizar/minimizar janelas
- [ ] Abrir/fechar apps
- [ ] Processos
- [ ] Popups inesperados
- [ ] Multiplos monitores

#### Vision avancado
- [ ] Modelo maior (Qwen2.5-VL-7B)
- [ ] Identificar botoes
- [ ] Coordenadas de elemento (coberto pela FASE 25)
- [ ] Comparar antes/depois
- [ ] Detectar erro visual
- [ ] OCR embutido
- [ ] Deteccao de CAPTCHA

#### Coding Agent avancado
- [ ] Corrigir bugs automaticamente
- [ ] Rodar projeto inteiro
- [ ] Git via tool
- [ ] Criar projeto completo
- [ ] Analisar projeto
- [ ] Instalar dependencias
- [ ] Rodar testes + interpretar
- [ ] Loop: rodar -> ver erro -> corrigir -> rodar

#### Email avancado
- [ ] Baixar anexos
- [ ] Analisar anexos
- [ ] Encaminhar
- [ ] Criar rascunho
- [ ] Arquivar
- [ ] Detectar prazos
- [ ] Resumir thread

#### Info do mundo
- [ ] Noticias (RSS)
- [ ] Precos (acoes, cripto)
- [ ] Mapas / rotas
- [ ] Traducao
- [ ] Cotacao de moedas
- [ ] Google Calendar
- [ ] Google Contacts
- [ ] RAG em PDFs locais

#### Windows / Sistema
- [ ] Instalar software (winget)
- [ ] Atualizar software
- [ ] Configurar apps
- [ ] Diagnostico
- [ ] Monitorar recursos
- [ ] Backup automatico

#### Terminal
- [ ] Interpretar output
- [ ] PowerShell estruturado
- [ ] CMD estruturado
- [ ] npm/yarn/pnpm
- [ ] pip/poetry/uv
- [ ] Docker
- [ ] Ollama
- [ ] Git
- [ ] Timeout adaptativo
- [ ] Background + polling

#### Agendamento / Notificacoes
- [ ] Scheduler (tarefas em horarios)
- [ ] Tarefas recorrentes
- [ ] Tarefas com delay
- [ ] Notificacoes Windows (toast)
- [ ] Notificacoes por voz
- [ ] Notificacoes email
- [ ] Notificacoes Telegram/Discord

#### Memoria
- [ ] Preferencias
- [ ] Contexto de projetos
- [ ] Historico de tarefas
- [ ] Memoria episodica
- [ ] Busca semantica
- [ ] Esquecer/apagar

#### Memoria de ferramentas
- [ ] Router inteligente
- [ ] Nao repetir erro
- [ ] Preferir solucao que funcionou
- [ ] Historico de sessoes
- [ ] Sumarizacao periodica

#### Seguranca
- [ ] Cofre de senhas
- [ ] 2FA para acoes criticas
- [ ] Log de tudo
- [ ] Reverter acao destrutiva
- [ ] Sandbox para codigo
- [ ] Limites de gasto

#### Testes / Qualidade
- [ ] Testes automatizados
- [ ] CI/CD
- [ ] Health check
- [ ] Metricas de uso
- [ ] Teste de carga

---

<a id="pt-longo-prazo"></a>

### Longo prazo

#### FASE 40 - UI propria (bloqueada)
![Bloqueada](https://img.shields.io/badge/-BLOQUEADA-red?style=flat-square)

**Bloqueada por:** FASE 27 + FASE 30 + FASE 31

- [ ] Design (Figma)
- [ ] Frontend do zero
- [ ] WebSocket
- [ ] Sidebar de conversas
- [ ] Painel de tasks
- [ ] Overlay visual integrado
- [ ] Botoes de acao rapida
- [ ] Migracao do Open WebUI

#### Meta / Estrategico
- [ ] MYRA rodando 24/7 em background
- [ ] MYRA acorda sozinha e faz tarefas agendadas
- [ ] MYRA aprende preferencias
- [ ] MYRA proativa
- [ ] Multi-usuario (perfis)
- [ ] Auto-diagnostico
- [ ] Auto-recovery
- [ ] Multi-agent (Researcher, Coder, etc.)

---

<a id="pt-canceladas"></a>

### Canceladas

#### FASE 9 - Customizacao profunda do Open WebUI
![Cancelada](https://img.shields.io/badge/-CANCELADA-red?style=flat-square)

**Decisao (04/10/2026):** manter Open WebUI oficial + customizacoes minimas.

- ~~9.5 - Remover "(Open WebUI)" do titulo~~
- ~~9.6 - Trocar textos internos~~
- ~~9.7 - Logo e favicon custom~~
- ~~9.8 - CSS custom~~
- ~~9.9 - JS custom~~
- ~~9.10 - System prompt global~~
- ~~9.11 - Splash screen custom~~
- ~~9.12 - Modelo "MYRA" como padrao~~
- ~~9.13 - Fork do Open WebUI~~

---

<a id="pt-resumo"></a>

### Resumo por area

| Area | Estado atual registrado |
|------|-------------------------|
| Base, ferramentas e automacao | Implementadas em varias fases; cobertura e confiabilidade variam por ferramenta |
| Autonomia (FASES 22/24/26) | Nucleo implementado; validacao real e recuperacao continuam sendo criterios de aceite |
| Visao e overlay (FASES 25/27) | Coordenadas e overlay implementados; validar continuamente em apps reais |
| Controle remoto (FASE 28) | Escopo ativo Tailscale/Telegram validado; iOS/CarPlay adiados |
| Distribuicao (FASE 30) | Instalador e updater existentes; tray/toast visual e reboot real ainda pendentes |
| Interface nativa e plugins (FASE 32) | Workspace e catalogo declarativo implementados; runtime seguro de plugins e polimento pendentes |
| Runtime local (FASE 33) | Configuracao e gestao basica implementadas; healthchecks/recuperacao e instalacao limpa pendentes |
| Voz local (FASE 34) | STT/TTS locais e prototipo de ativacao implementados; teste fisico de microfone/alto-falante pendente |
| Arquivos e autorizacoes (FASE 35) | Prioridade ativa; leitura/listagem/busca/metadados sob politica comum; mutacoes exigem aprovacao |
| GitHub MCP (FASE 36) | Planejado; integrar internamente ao MYRA, sem produto separado |
| iOS, Siri, WidgetKit e CarPlay | Adiados para backlog final; codigo existente deve ser preservado |
| Testes e qualidade | Suites automatizadas existentes; homologacao real por fluxo continua obrigatoria |

**Progresso global:** sem percentual unico confiavel nesta revisao. Os percentuais antigos eram contagens simples de checkboxes e estavam desatualizados; nao representam complexidade nem prontidao para producao. Consultar os criterios de aceite de cada fase.

---
## Proxima acao — atualizacao de 2026-12-04

**Prioridade ativa: FASE 35 — acesso universal a arquivos com autorizacao por acao.** Leitura/listagem e busca textual limitada agora cobrem workspace, perfil atual e unidades locais fixas/removiveis, sem cadastro manual de cada pasta. Areas do Windows, credenciais, perfis de outros usuarios e caminhos UNC sao bloqueados. Escrita/sobrescrita, criacao de pasta, movimento e exclusao exigem aprovacao desktop. A auditoria JSONL persistente registra solicitacao, aprovacao, cancelamento, expiracao e resultado sem gravar conteudo dos arquivos. Metadados de arquivos/pastas estao implementados; o estado de aprovacao agora usa lock e bloqueia execucao duplicada/cancelamento durante execucao. Suite completa: 1343 passed, 9 skipped, 12 xfailed, 3296 subtests, 1 warning. Rebuild Tauri independente concluido e novo executavel copiado para target-fix; MYRA Desktop iniciado com a versao nova. Backend reiniciado para carregar o guard central de symlink/junction e respondeu HTTP 200. Testes automatizados agora cobrem symlink/junction nas rotas de leitura, listagem, metadados e pesquisa, bypass com .. e recuperacao apos falha. Validacao manual do fluxo real de aprovacao/cancelamento e teste em unidade removivel fisica continuam pendentes.

1. Validar descoberta, leitura, listagem, pesquisa e metadados em unidades/pastas acessiveis sem cadastro manual. Busca textual limitada a 5000 arquivos visitados, 2000 diretorios, 10 segundos, 1 MB por arquivo e 50 ocorrencias; preservar bloqueios de sistema, credenciais, outros perfis e symlinks/junctions.
2. Criar autorizacao antes de qualquer escrita, substituicao, criacao, movimento ou exclusao: mostrar caminho, operacao e impacto; permitir aprovar ou cancelar; registrar resultado. Leitura nao deve pedir confirmacao repetitiva.
3. Validar a politica com testes de traversal, symlinks, caminhos UNC, unidades removiveis, arquivos grandes, concorrencia e falhas; depois testar na interface nativa e no Windows real.
4. Em seguida, executar a FASE 36 — integrar o MCP GitHub ao MYRA como componente interno, reutilizando o que ja existir e mantendo uma unica experiencia/produto. Inspecionar ferramentas, permissoes, autenticacao, limites e isolamento antes de habilitar chamadas.
5. Retomar as pendencias de distribuicao, voz, instalacao limpa e testes end-to-end; nao declarar 100% apenas com testes unitarios.

**Estado confirmado nesta iteracao:** o guard central agora rejeita symlinks/junctions antes da normalizacao de caminhos e protege `/read_file`, `/list_dir`, `/file_info` e `/search_in_files`. Testes de falha simulada confirmam limpeza da pendencia e auditoria `execution_failed`. Suite completa: 1343 passed, 9 skipped, 12 xfailed, 3296 subtests, 1 warning. Backend reiniciado e respondeu HTTP 200; novo executavel em `target-fix` iniciado no Windows. Teste manual do fluxo real de aprovacao/cancelamento e teste em unidade removivel fisica continuam pendentes.

**Percentual global:** nao publicar um numero unico por enquanto. O antigo badge de 50% estava desatualizado e a contagem simples de checkboxes nao representa complexidade, validacao real ou prontidao de produto. Acompanhar por fase e criterio de aceite.

---
<a id="english"></a>

## English (EN)

### Legend

| Badge | Meaning |
|-------|---------|
| ![Done](https://img.shields.io/badge/-DONE-brightgreen?style=flat-square) | Phase 100% complete |
| ![In Progress](https://img.shields.io/badge/-IN_PROGRESS-yellow?style=flat-square) | Currently being worked on |
| ![Pending](https://img.shields.io/badge/-PENDING-lightgrey?style=flat-square) | Planned, not started |
| ![Blocked](https://img.shields.io/badge/-BLOCKED-red?style=flat-square) | Depends on another phase |
| ![Cancelled](https://img.shields.io/badge/-CANCELLED-red?style=flat-square) | Discarded |

### Contents

- [Completed phases](#en-completed)
- [Next phases](#en-next)
- [Mid-term](#en-mid)
- [Long-term](#en-long)
- [Cancelled](#en-cancelled)
- [Summary by area](#en-summary)

---

<a id="en-completed"></a>

### Completed phases

#### PHASE 25 - Vision with Coordinates
![Done](https://img.shields.io/badge/-DONE-brightgreen?style=flat-square)

**Goal:** vision_locate(description) returns X/Y coordinates

- [x] /vision_locate(description) - returns dict with x, y, confidence
- [x] /vision_click(description) - locates + clicks
- [x] /vision_type(field_desc, text) - locates + types
- [x] Coordinate normalization (DPI, resolution)
- [x] Fallback: OCR via Tesseract
- [x] Planner integration

**Free tools:** llm-eyes (already running), Tesseract, OmniParser, UI-TARS

#### Base (PHASES 0-10, 15-19)
![Done](https://img.shields.io/badge/-DONE-brightgreen?style=flat-square)

- [x] FastAPI server (agent.py) with ~90 routes
- [x] Browser (Playwright): 10 routes
- [x] Vision (see_image via llama-server)
- [x] Email (IMAP/SMTP Gmail): 10 routes
- [x] Utilities: time, notes, weather, run_python
- [x] Files (workspace): 7 routes
- [x] Web search (DuckDuckGo)
- [x] PC automation (PHASE 16): 12 routes
- [x] Chats (PHASE 10): 5 routes
- [x] CodeAgent (PHASE 17): 21 tools
- [x] Destructive-action confirmation system

#### YouTube (PHASE 20)
![Done](https://img.shields.io/badge/-DONE-brightgreen?style=flat-square)

- [x] 6 routes: transcript, summarize, ask, save, list, read
- [x] PHASE 20.1 - Automatic language detection
- [x] VTT encoding fix

#### Autonomous agent (PHASE 22-light)
![Done](https://img.shields.io/badge/-DONE-brightgreen?style=flat-square)

- [x] tasks/simple_task.py - planner + loop + retry
- [x] Route /task_simple
- [x] Open WebUI integration (task_run)
- [x] Multilingual bug fix

#### Real autonomy (PHASE 24.1-24.3)
![Done](https://img.shields.io/badge/-DONE-brightgreen?style=flat-square)

- [x] **24.1** - Adaptive loop (LLM decides one step at a time)
- [x] **24.2** - Structured tools (6)
- [x] **24.3** - Real cancellation via shared flag

#### Bridge + Widget (PHASE 24.4)
![Done](https://img.shields.io/badge/-DONE-brightgreen?style=flat-square)

- [x] Chrome MV3 extension with 12 tools
- [x] Serialized polling (recursive setTimeout)
- [x] Tauri widget with pill/square mode
- [x] Speech bubble, animated mouth, eyes following mouse
- [x] Lock position + always on top (separate)
- [x] Settings: theme, compact, sound, DND

#### Infrastructure
![Done](https://img.shields.io/badge/-DONE-brightgreen?style=flat-square)

- [x] Ollama with CUDA v12
- [x] Open WebUI in Docker
- [x] nginx proxy with sub_filter
- [x] Scripts abrir_tudo.ps1
- [x] Chrome with dedicated profile
- [x] OPENWEBUI_API_KEY in env var

#### Documentation
![Done](https://img.shields.io/badge/-DONE-brightgreen?style=flat-square)

- [x] Professional README.md with badges
- [x] HANDOFF.md
- [x] ROADMAP.md (this file)
- [x] Robust .gitignore

---

<a id="en-next"></a>

### Next phases

### PHASE 32 - Native MYRA Workspace, Plugins and Code Studio
![In progress](https://img.shields.io/badge/-IN_PROGRESS-yellow?style=flat-square)

**Goal:** bring core Open WebUI experiences into MYRA's own interface and build a complete coding workspace.

- [x] Individual and bulk conversation selection with per-chat and bulk deletion; native confirmation dialog.
- [x] Convert HTML/CSS/JS answer blocks into a local project with an inline chat preview.
- [x] Import images into Code Studio and drag/drop assets into the preview workspace.
- [x] Composer skill toggles: Code, Research, Design and Review.
- [x] Voice dictation and answer playback using WebView speech APIs.
- [x] Close the widget and overlay when the main desktop window closes.
- [x] Windows NSIS installer bundles Python 3.14.10, 50 core wheels, 47 CPU vision/ML wheels (PyTorch, TorchVision, OpenCV, ONNX Runtime, RapidOCR, Ultralytics) and Playwright Chromium; installs without PyPI.
- [x] First-run Ollama/model choice wizard with Qwen2.5 3B default, alternative model sizes, and skip/defer option.
- [x] Per-Windows-account profile/workspace directories for projects, downloads, artifacts and memory.
- [ ] macOS DMG builds for Apple Silicon and Intel; desktop shell only until native backend/automation port is complete.
- [x] Initial plugin reference library and local queue for source review.
- [x] Plugin architecture contract documented in docs/PLUGIN_ARCHITECTURE.md.
- [x] Declarative plugin lifecycle: manifest validation, ZIP safety checks, local install, enable/disable, uninstall, SHA-256 inventory, and bounded skill context in chat.
- [ ] Sandboxed executable plugin runtime, granular capability permissions, signature/trust policy, and rollback.
- [ ] Migrate existing Open WebUI tools and skills into the native interface while preserving BrowserAgent and current integrations.
- [ ] Full language editor, console, logs, tests, project tree and responsive preview in Code Studio.
- [ ] Chat image attachments, multimodal files and visual analysis.
- [x] Local Whisper Small STT + Kokoro ONNX TTS, voice/model selection and audio transcription.
- [ ] Project memory, contextual summarisation, semantic search and retention controls.
- [x] Reorganise backups, context notes, phase reports and patch scripts into dedicated folders while preserving local files.


#### PHASE 33 - Local Runtime, Docker and Servers
![In progress](https://img.shields.io/badge/-IN_PROGRESS-yellow?style=flat-square)

**Goal:** manage local services and channels without requiring hosted infrastructure.

- [x] Local runtime configuration API (`GET/PUT /runtime/config`) with per-user persistence.
- [x] Docker Engine/Compose status and MYRA container inventory (`GET /runtime/status`, `/runtime/containers`).
- [x] Managed Compose project with Ollama and optional SearXNG, persistent volumes and loopback-only ports.
- [x] Native UI for native/Docker/hybrid mode, server endpoints, channels, optional external providers and container actions.
- [x] Docker actions restricted to allowlisted services/actions; per-user random SearXNG secret; native-port collision protection.
- [x] Local endpoint health probes and loopback validation.
- [x] Whisper/Kokoro probe buttons report actual local engine and model readiness.
- [x] Five focused runtime tests passed; Compose `config -q` validated with Docker 29.8.0 / Compose 5.5.1.
- [ ] Continuous visual healthchecks, automatic recovery, CPU/RAM/VRAM limits and GPU configuration after hardware validation.
- [ ] Optional backend/data-service containers while retaining the Windows host worker for desktop automation.
- [ ] Credential vault, real external-provider adapters, consent and spending limits.
- [ ] Connect channel switches to actual Telegram, Browser Bridge and Remote API state; current switches are configuration preferences.
- [ ] Clean install, Windows restart, offline cold-start and installer-upgrade validation.

#### PHASE 34 - Local Voice Conversation
![In progress](https://img.shields.io/badge/-IN_PROGRESS-yellow?style=flat-square)

**Goal:** spoken commands and natural spoken replies without sending audio to hosted services.

- [x] Local microphone capture through `MediaRecorder`; no hosted `SpeechRecognition` dependency.
- [x] `/voice/transcribe` uses faster-whisper CPU INT8 and `local_files_only=True`; no cloud fallback.
- [x] Kokoro TTS CPU/ONNX pinned in the mandatory installer core package.
- [x] Kokoro v1.0 ONNX model and voice pack bundled in the installer payload; no first-run model download.
- [x] Female/male voices for Brazilian Portuguese, US English and UK English.
- [x] `/voice/speak` uses local Kokoro; fallback only to installed Windows/WebView speech, never a hosted API.
- [x] Multilingual faster-whisper-small CPU INT8 model bundled for offline voice commands.
- [x] en-US/en-GB Lexphon dictionaries bundled; `installed-only` policy prevents runtime dictionary downloads.
- [x] Automatic language detection, voice selection, speaking speed, auto-send, auto-speak and continuous conversation settings.
- [x] A voice-submitted command receives a spoken reply even when global auto-speak is disabled.
- [x] WAV synthesis validated for pt-BR, en-US and en-GB; voice selection validated.
- [x] TTS -> STT round-trip tested in Portuguese and English with the local small model.
- [ ] Real microphone/speaker test in Tauri/WebView with a physical audio device.
- [ ] Validate clean install, first launch without internet and Windows restart without model downloads.
- [ ] VAD/silence segmentation, echo handling, interruption, microphone/output selection and volume.
- [ ] Local "MYRA" wake word with configurable threshold and false-activation tests; remains disabled.

#### PHASE 26 - Complete Autonomous Loop
![In progress](https://img.shields.io/badge/-IN_PROGRESS-yellow?style=flat-square)

**Goal:** LLM acts, observes, verifies, recovers

- [x] _observe() - evaluates each action with tool result + LLM; screenshot is sent to the local vision model, with text fallback (`computer/observer.py`).
- [x] _verify(goal) - `tasks/autonomy.py::verificar`: success is only declared with observer evidence (action ok + goal achieved); never claims success without evidence.
- [x] _recover(error) - `tasks/autonomy.py::recuperar`: per-tool alternative strategy, blocked action signatures and explicit limits (`MAX_TENTATIVAS_POR_ACAO`, `LIMITE_RECUPERACOES`).
- [x] Task persistence (resume after crash) - `tasks/task_store.py` (SQLite) stores goal, step, history, state and events; tasks from a dead process become `interrompido` at startup and are resumed by `/task_resume`.
- [x] Pause/resume without losing context - `POST /task_pause` stops at the next safe point and persists state; `POST /task_resume` continues from the next step with history, observations, verifications and recoveries preserved.
- [x] Support routes: `GET /task_pendentes`, `GET /task_detalhe/{task_id}` (history + audit events).
- [x] Loop tests: `tests/` with 43 tests (`python -m unittest discover -s tests -t .`).
- [x] End-to-end validation with real Ollama (`qwen2.5:7b`): file creation concluded by observer evidence, failure with explicit reason, and pause/resume with preserved context (run on 2026-10-15).
- [x] Dedicated screenshot observation in the observer, with text fallback if capture/vision inference fails.
- [x] Standalone Unicode-safe console output in `computer/vision_locate.py`; unencodable OCR characters are escaped rather than crashing on legacy Windows code pages.
- [x] Vision tools return explicit errors when no target is found or coordinates are missing; click/type do not execute without a validated target.
- [x] Validate visual coordinate bounds before mouse actions, including legacy results without resolution metadata.
- [x] Reject invalid description and screenshot-path types with structured errors rather than leaking type exceptions to the executor.

#### PHASE 27 - TARS Visual Overlay
![Completed](https://img.shields.io/badge/-COMPLETED-brightgreen?style=flat-square)

**Goal:** see animated cursor, highlight, active border

- [x] Transparent fullscreen Tauri window, initially hidden and natively click-through
- [x] SSE channel connected to `/task_events`
- [x] Animated visual cursor at targets published by vision tools
- [x] Target highlight before `vision_click` / `vision_type`
- [x] Visual states (observing/thinking/executing/done/error)
- [x] Visible trajectory between successive published targets
- [x] Cancellation reflected visually when task state changes

#### PHASE 28 - Remote Control (Tailscale + Telegram)
![Complete](https://img.shields.io/badge/-COMPLETE-brightgreen?style=flat-square)

Detailed status and validation evidence: `PHASE28_MOBILE.md`.

##### 28.1 - Remote access infrastructure (Tailscale)
- [x] Local diagnostic and Windows Tailscale 1.104.2 installed; PC is Running with a Tailscale IPv4.
- [x] Add/authenticate the iPhone in the same tailnet; peer `iphone181` is online at `100.112.204.30` and `tailscale ping` succeeded.
- [x] Validate tailnet connectivity and Serve restricted exclusively to `/remote/v1`; HTTPS status returns HTTP 200 with Bearer, HTTP 401 without it, and root returns HTTP 404. No Funnel/public ports.

##### 28.2 - Telegram Bot
- [x] Long polling, allowlist authentication and commands implemented in `tasks/telegram_bot.py`; no webhook/public API required.
- [x] HTTP 409 polling conflict stops the local poller rather than retrying indefinitely.
- [x] API remains bound to `127.0.0.1`; after the duplicate-poller fix, `/telegram/status` confirmed `running=true` and `last_error=null`.
- [x] User confirmed Telegram is working for now (2026-10-26); monitor operationally and revalidate if the issue returns.
- [x] Regression on 2026-10-26 traced missing replies to HTTP 409 from duplicate polling processes. A Windows mutex keyed by bot-token hash blocks a second instance; after restart `/telegram/status` showed `running=true` and `last_error=null`. A real mutex check confirmed the first instance acquires the lock and the second is blocked.
- [x] `Open my files` and `Open Chrome` route directly to `/pc_open_application`; current-fact/election questions use `/web_search`. On 2026-10-26, fixed a demonstrated synthesis failure where the local model denied a completed election despite matching current-year sources: Brazil 2026 election coverage now triggers a verified TSE-backed deterministic answer, and a regression test proves the model cannot override it. Telegram tests: 43 passed; `py_compile` and `git diff --check` passed. Real Telegram end-to-end response still needs user-side confirmation after service restart.
- [x] General web-research routing (2026-10-26): explicit research intent, current-fact questions and voting-related questions route through web search instead of receiving a generic local-model answer. Replaced election-only synthesis guidance with general evidence-first synthesis: direct answer, cross-checking, source quality, date/context checks, uncertainty disclosure and links. Voting questions get neutral, source-oriented comparison of proposals rather than candidate persuasion. Added routing/synthesis regressions; Telegram tests: 46 passed.

#### PHASE 30 - Distribution
![In progress](https://img.shields.io/badge/-IN_PROGRESS-yellow?style=flat-square)

- [x] Reproducible `npm install` with `package-lock.json`; `cargo tauri build` generated the release `myra-widget.exe`
- [x] NSIS installer generated and smoke-tested: silent install to a temporary directory, `MYRA` executable launched/responded, uninstall succeeded; temporary artifacts removed
- [x] Per-user opt-in auto-start via HKCU Run; toggle in tray menu; state is read from the registry as source of truth and the checkmark is resynchronized after success/failure; real reboot test pending
- [x] System tray (Show MYRA/Quit menu implemented; Windows visual smoke test pending)
- [x] Native Windows notifications on task completion/failure; respects Do Not Disturb and uses generic privacy-preserving text; real toast smoke test pending
- [x] Runtime smoke (2026-10-24): latest release executable launched and remained alive after 5 seconds; UI Automation observed the MYRA window. A real `task_simple` request (`que horas sao`) reached `done` while the widget remained open. Toast appearance is still not visually confirmed; tray-menu visual test and reboot test remain pending.
- [x] Connection indicator in widget (green/accent when connected; red when local API is offline)


#### FUTURE BACKLOG (AFTER PHASE 30) - Native iOS App
![Deferred](https://img.shields.io/badge/-DEFERRED%20UNTIL%20AFTER%20DISTRIBUTION-blue?style=flat-square)

**User decision (2026-10-26):** do not complete iOS in the current phases. Preserve all existing code, Xcode project, remote API, Siri and WidgetKit; resume only after MYRA distribution. This backlog does not block completion of current phases.

##### CarPlay Integration (deferred until after distribution)
![Pending](https://img.shields.io/badge/-PENDING-lightgrey?style=flat-square)

**Path:** Audio App (appears as player in CarPlay)

- [ ] iOS shell base + Tailscale
- [x] TTS Kokoro + STT Whisper (offline)
- [ ] CarPlay Audio App framework
- [ ] MPNowPlayingInfoCenter
- [ ] Steering wheel buttons mapped
- [ ] Publishing (optional: TestFlight)

##### Native iOS App and protected API (preserved)
- [x] Bearer-authenticated API: `GET /remote/v1/status`, `POST /remote/v1/task`, `POST /remote/v1/cancel`.
- [x] API disabled without `MYRA_REMOTE_API_TOKEN`; invalid/missing bearer is rejected; task limits and duplicate-task conflict tested.
- [x] Legacy API binds to `127.0.0.1`, not `0.0.0.0` by default.
- [x] SwiftUI app with HTTPS enforcement and token stored in iOS Keychain.
- [x] Siri AppIntents for task submission and status query; app + Siri build passed on macOS CI (run 40197053453).
- [x] WidgetKit Home/Lock Screen extension added; shows state/progress and last-update time without task text.
- [x] Shared App Group entitlements added for app/widget; Apple Developer registration is required for signed device use.
- [x] `scripts/setup_remote_api.ps1` creates a random 256-bit token and stores it in the Windows user environment.
- [x] Focused tests: 40 passed, 1 warning; full Python suite: 1,127 passed, 9 skipped, 31 xfailed.
- [x] Confirm CI build for the WidgetKit extension (run 40198612123, successful).
- [ ] (Post-distribution) Register the App Group in Apple Developer and validate signed installation on device.
- [x] Configure the remote token and restart the backend; HTTPS/Tailscale status returns HTTP 200 with the correct Bearer token and HTTP 401 without it.
- [x] Add iPhone to tailnet and configure Serve restricted to `/remote/v1`; tested that root returns HTTP 404 and protected status returns HTTP 401 without a token.
- [ ] (Post-distribution) Test status/task/cancel/Siri/widget/reconnect on a real iPhone through Tailscale. PC-side HTTPS/Tailscale validation: two tasks opened Calculator and Notepad and reached `done` with UI Automation; a concurrent task was rejected with HTTP 409 and `POST /remote/v1/cancel` returned the state to `idle`. Ollama was restarted, local generation passed, and the second task completed with normal LLM synthesis.
- [ ] (Post-distribution) Implement/validate APNs push; requires Apple Team ID, APNs key and device registration, not yet configured.

#### PHASE 31 - Custom Interface
![Blocked](https://img.shields.io/badge/-BLOCKED-red?style=flat-square)

**Blocked by:** PHASE 27 (overlay) + PHASE 30 (distribution)

- [ ] Design (Figma)
- [ ] Svelte/SolidJS frontend
- [ ] WebSocket with agent.py
- [ ] Chat with markdown
- [ ] Running tasks panel
- [ ] Open WebUI migration

---

<a id="en-mid"></a>

### Mid-term

#### PHASE 22.5+ - Agent polish
- [ ] Improve respond (direct answers)
- [ ] More tools in task_run
- [ ] Structured logs
- [ ] "I'll ask before acting" mode

#### PHASE 24.5 - SQLite persistence
![Completed by PHASE 26](https://img.shields.io/badge/-COMPLETED-brightgreen?style=flat-square)

- [x] Tasks survive restart - `tasks/task_store.py` + `/task_resume`
- [x] Queryable history - `GET /task_detalhe/{task_id}` and `GET /task_pendentes`
- [x] SQLite schema - `tasks` and `task_eventos` tables

#### PHASE 14 - Voice and Audio
- [ ] TTS + Whisper
- [ ] Wake word ("MYRA, ...")
- [ ] Continuous voice conversation
- [ ] Voice selection

#### PHASE 20.5-20.11 - Advanced YouTube
- [ ] Whisper for videos without captions
- [ ] Vimeo, other sites
- [ ] Extract MP3
- [ ] Download video
- [ ] Playlists
- [ ] Transcript cache
- [ ] Vision on frames

#### PHASE 12 - Media generation
- [ ] Image generation (free API)
- [ ] Editing (crop, resize, filter)
- [ ] Background removal
- [ ] Upscale
- [ ] OCR

#### PHASE 15 - Advanced files
- [ ] Read PDFs
- [ ] Read Excel/CSV
- [ ] Read Word/DOCX
- [ ] Read PowerPoint
- [ ] Convert formats
- [ ] Access outside workspace
- [ ] Compress/decompress
- [ ] Hash, diff
- [ ] Watch folders

#### Advanced web
- [ ] Download files via browser
- [ ] Multi-step forms
- [ ] Auto-login
- [ ] Element screenshot
- [ ] Extract tables
- [ ] Detect CAPTCHA
- [ ] iFrames and shadow DOM
- [ ] Cookies and localStorage
- [ ] Block ads/trackers

#### Advanced Computer Use
- [ ] Drag and drop
- [ ] Clipboard
- [ ] Maximize/minimize windows
- [ ] Open/close apps
- [ ] Processes
- [ ] Unexpected popups
- [ ] Multiple monitors

#### Advanced Vision
- [ ] Larger model (Qwen2.5-VL-7B)
- [ ] Identify buttons
- [ ] Element coordinates (covered by PHASE 25)
- [ ] Compare before/after
- [ ] Detect visual errors
- [ ] Embedded OCR
- [ ] CAPTCHA detection

#### Advanced Coding Agent
- [ ] Auto-fix bugs
- [ ] Run entire project
- [ ] Git via tool
- [ ] Create complete project
- [ ] Analyze project
- [ ] Install dependencies
- [ ] Run tests + interpret
- [ ] Loop: run -> see error -> fix -> run

#### Advanced Email
- [ ] Download attachments
- [ ] Analyze attachments
- [ ] Forward
- [ ] Create draft
- [ ] Archive
- [ ] Detect deadlines
- [ ] Summarize thread

#### World info
- [ ] News (RSS)
- [ ] Prices (stocks, crypto)
- [ ] Maps / routes
- [ ] Translation
- [ ] Currency rates
- [ ] Google Calendar
- [ ] Google Contacts
- [ ] RAG on local PDFs

#### Windows / System
- [ ] Install software (winget)
- [ ] Update software
- [ ] Configure apps
- [ ] Diagnosis
- [ ] Monitor resources
- [ ] Auto backup

#### Terminal
- [ ] Interpret output
- [ ] Structured PowerShell
- [ ] Structured CMD
- [ ] npm/yarn/pnpm
- [ ] pip/poetry/uv
- [ ] Docker
- [ ] Ollama
- [ ] Git
- [ ] Adaptive timeout
- [ ] Background + polling

#### Scheduling / Notifications
- [ ] Scheduler (tasks at times)
- [ ] Recurring tasks
- [ ] Delayed tasks
- [ ] Windows notifications (toast)
- [ ] Voice notifications
- [ ] Email notifications
- [ ] Telegram/Discord notifications

#### Memory
- [ ] Preferences
- [ ] Project context
- [ ] Task history
- [ ] Episodic memory
- [ ] Semantic search
- [ ] Forget/delete

#### Tool memory
- [ ] Smart router
- [ ] Don't repeat errors
- [ ] Prefer solutions that worked
- [ ] Session history
- [ ] Periodic summarization

#### Security
- [ ] Password vault
- [ ] 2FA for critical actions
- [ ] Full audit log
- [ ] Revert destructive action
- [ ] Sandbox for code execution
- [ ] Spending limits

#### Testing / Quality
- [ ] Automated tests
- [ ] CI/CD
- [ ] Health check
- [ ] Usage metrics
- [ ] Load testing

---

<a id="en-long"></a>

### Long-term

#### PHASE 40 - Custom UI (blocked)
![Blocked](https://img.shields.io/badge/-BLOCKED-red?style=flat-square)

**Blocked by:** PHASE 27 + PHASE 30 + PHASE 31

- [ ] Design (Figma)
- [ ] Frontend from scratch
- [ ] WebSocket
- [ ] Conversation sidebar
- [ ] Tasks panel
- [ ] Integrated visual overlay
- [ ] Quick action buttons
- [ ] Open WebUI migration

#### Strategic / Meta
- [ ] MYRA running 24/7 in background
- [ ] MYRA wakes up alone and does scheduled tasks
- [ ] MYRA learns preferences
- [ ] Proactive MYRA
- [ ] Multi-user (profiles)
- [ ] Self-diagnosis
- [ ] Self-recovery
- [ ] Multi-agent (Researcher, Coder, etc.)

---

<a id="en-cancelled"></a>

### Cancelled

#### PHASE 9 - Deep Open WebUI customization
![Cancelled](https://img.shields.io/badge/-CANCELLED-red?style=flat-square)

**Decision (2026-10-04):** keep official Open WebUI + minimal customizations.

- ~~9.5 - Remove "(Open WebUI)" from title~~
- ~~9.6 - Change internal texts~~
- ~~9.7 - Custom logo and favicon~~
- ~~9.8 - Custom CSS~~
- ~~9.9 - Custom JS~~
- ~~9.10 - Global system prompt~~
- ~~9.11 - Custom splash screen~~
- ~~9.12 - "MYRA" as default model~~
- ~~9.13 - Open WebUI fork~~

---

<a id="en-summary"></a>

### Summary by area

| Area | Current recorded state |
|------|------------------------|
| Core tools and automation | Implemented across several phases; coverage and reliability vary by tool |
| Autonomy (PHASES 22/24/26) | Core implemented; real-world validation and recovery remain acceptance criteria |
| Vision and overlay (PHASES 25/27) | Coordinate vision and overlay implemented; keep validating against real applications |
| Remote control (PHASE 28) | Active Tailscale/Telegram scope validated; iOS/CarPlay deferred |
| Distribution (PHASE 30) | Installer and updater exist; visual tray/toast and real reboot tests remain |
| Native interface and plugins (PHASE 32) | Workspace and declarative catalogue implemented; secure executable plugin runtime and polish remain |
| Local runtime (PHASE 33) | Basic configuration/management implemented; health checks/recovery and clean-install validation remain |
| Local voice (PHASE 34) | Local STT/TTS and wake-phrase prototype implemented; physical microphone/speaker test remains |
| Files and approvals (PHASE 35) | Active priority; shared read/list/search/metadata path policy and per-action mutation approval |
| GitHub MCP (PHASE 36) | Planned; integrate internally into MYRA, not as a separate product |
| iOS, Siri, WidgetKit and CarPlay | Deferred to final backlog; preserve existing code |
| Testing and quality | Automated suites exist; real workflow acceptance remains required |

**Overall progress:** no reliable single percentage is published in this review. Previous percentages were raw checkbox counts and are stale; they do not represent complexity or production readiness. Use each phase's acceptance criteria.

---
## Next action — updated 2026-12-04

**Active priority: PHASE 35 — universal file access with per-action approval.** Read/list and bounded text search now cover the workspace, current user profile and local fixed/removable drives without manual per-folder registration. Windows system areas, credential files/folders, other user profiles and UNC paths are blocked. Writes/overwrites, directory creation, moves and deletion require desktop approval. A persistent JSONL audit records request, approval, cancellation, expiration and outcome without storing file contents. File metadata is implemented; approval state now uses a lock and blocks duplicate execution/cancellation while executing. Automated concurrency and simulated failure recovery are covered; physical removable-drive and manual installed acceptance remain outstanding.

1. Validate discovery, listing, reading, bounded content search and metadata across user-accessible drives/folders without manual registration. Search is capped at 5,000 visited files, 2,000 directories, 10 seconds, 1 MB per file and 50 matches; keep safeguards for Windows areas, credentials, other profiles and symlinks/junctions.
2. Require approval before writes, overwrites, creation, moves or deletion. Present the exact path, operation and impact; allow approve/cancel; record the outcome. Ordinary reads should not trigger repetitive prompts.
3. Continue the security matrix: automated tests now cover traversal, symlinks/junctions, UNC, large files, concurrency and simulated failure; validate a physical removable drive and extended stress, then complete native UI acceptance.
4. Next, deliver PHASE 36 — integrate the GitHub MCP project into MYRA as an internal component, reusing existing code where appropriate and keeping one MYRA product/experience. Inspect tools, permissions, authentication, limits and isolation before enabling calls.
5. Resume distribution, voice, clean-install and end-to-end validation. Do not declare 100% based on unit tests alone.

**Confirmed in this iteration:** the central path guard now rejects symlinks/junctions before path normalisation and protects `/read_file`, `/list_dir`, `/file_info` and `/search_in_files`. Simulated execution-failure tests confirm pending approval cleanup and `execution_failed` audit. Full suite: 1,343 passed, 9 skipped, 12 xfailed, 3,296 subtests, 1 warning. Backend restarted and returned HTTP 200; the new executable in `target-fix` was launched on Windows. Manual approval/cancel flow and physical removable-drive validation remain open.

**Overall percentage:** do not publish a single number yet. The old 50% badge was stale, and raw checkbox counts do not represent complexity, real-world validation or product readiness. Track progress by phase and acceptance criteria.

---
## PHASE 32 - Universal Windows Application Access

- [x] 32.1 - Discover app shortcuts from per-user/all-users Start Menu and Desktop.
- [x] 32.2 - Expose app inventory through FastAPI (`POST /pc_list_applications`) and open-app API (`POST /pc_open_application`).
- [x] 32.3 - Register app inventory/open actions as planner tools.
- [x] 32.4 - Open a known shortcut by exact/unique name; reject ambiguous matches.
  - Input validation (2026-10-24): app-open and app-uninstall entry points reject non-string names with a structured error before inventory, registry or PowerShell work; regression tests cover null/list/dict/number inputs.
- [x] 32.5 - Add UI Automation (UIA) control listing with name/type/AutomationId.
- [x] 32.6 - Add controlled UIA actions: click, set text, focus, toggle and select; reject ambiguous/disabled controls.
- [x] 32.7 - Add controlled window actions (minimize/maximize/restore/close) with state verification.
  - Robustness regression (2026-10-24): UIA control/window actions reject non-string action values (including list/dict) with a structured error instead of raising TypeError; tests cover malformed arguments.
- [ ] 32.8 - Validate multi-application workflows with observe-act-verify and recovery.
  - Progress (2026-10-24): deterministic 2-3 app launch flow now requires `pc_open_application` to return `status=ok` before proceeding to the next app.
  - Added post-launch observation through Windows UI Automation: opening is `ok` only when a matching visible window title is observed; otherwise returns `unverified` and explicitly avoids automatic repeat attempts.
  - Automated tests cover verified visible-window success and unverified launch outcomes. Real Windows validation (2026-10-24): the MYRA task opened Notepad and Calculator in sequence, and UI Automation confirmed both visible windows; a separate single-app task opened Calculator and confirmed its visible window. Added Portuguese aliases for "Calculadora do Windows" and "Bloco de Notas do Windows", and stripped a trailing "confirme/verifique..." clause from simple app-opening requests instead of treating it as part of the app name. Remaining: extend post-action observation to click/type/window workflows and validate additional real desktop application types.
  - Window-title matching hardened (2026-10-24): normalizes accents/punctuation and recognizes localized/dynamic titles for Calculator, Notepad, Task Manager, File Explorer and Command Prompt; removed the overly broad raw `cmd` substring match. Six unittest regressions cover localized titles, document suffixes, explicit `cmd.exe`, false-positive rejection and invalid names; all pass.
  - Live Windows UIA smoke test (2026-10-24): matched the actual visible Chrome and PowerShell windows; a background WhatsApp process with no visible window was correctly not treated as a confirmed open window.
  - Additional UI Automation guard: `set_text` and `focus` return success only when their resulting value/focus can be read back; generic click/toggle/select responses explicitly state that the downstream effect still needs observation.
  - UIA state verification extended (2026-10-24): `toggle` returns success only when a readable binary toggle state demonstrably changes; `select` returns success only when the control reports selected. Missing/unreadable state yields `unverified`, so the executor does not repeat the action. Regression tests cover confirmed and unconfirmed state transitions.
  - Click evidence extended (2026-10-24): UIA now returns bounded snapshots of readable control properties before/after a click and a `mudanca_observavel` comparison. A click remains `verified=false` until a downstream observer confirms the actual goal; evidence changes alone are not treated as success. Regression tests cover both unchanged evidence and a changed readable value.
  - Observer evidence handoff (2026-10-24): structured UIA evidence (`mudanca_observavel`, before/after snapshots, `verified`, and status) is now extracted separately into the observer prompt, so long tool results cannot truncate the click-state evidence. The prompt explicitly warns that a state change is not proof of task completion; regression tests cover nested results and long-result truncation.
  - Microsoft Store false-positive guard (2026-10-24): the Telegram Desktop install flow no longer accepts an arbitrary `Open` button as proof when the final control tree does not identify Telegram Desktop. Confirmation requires both a visible/enabled Telegram Desktop identity and a visible/enabled Open/Launch button. Regression tests cover unrelated apps and hidden controls.
  - Store localization hardening (2026-10-24): Telegram identity matching now normalizes accents/case and accepts the package-style `TelegramMessengerLLP.TelegramDesktop` identifier; confirmation recognizes common localized Open labels (including German and French), including the Store's `AcquisitionBlock` Text representation, while still requiring visible/enabled target-specific evidence. Regression tests cover localized labels, package IDs, and non-confirming Install labels.
  - Real Windows Store validation (2026-10-24): live UI Automation showed the exact Telegram Desktop product page, publisher, `OpenInstalledProduct` button and `AcquisitionBlock=Open`. Fixed a control-flow bug where the step-8 result-card click was interpreted as a fresh control list, and allowed one bounded UIA observation after a click even if that listing action was used earlier. Added deterministic synthesis so the LLM cannot contradict the exact product-page evidence. End-to-end MYRA task now completes in 7 steps and reports Telegram Desktop already installed; no extra install was attempted. Targeted regression suite: 213 passed, 3 xfailed, 976 subtests. Fase 32.8 remains open for validation across multiple real desktop app types and other post-action workflows.
  - Safety fix (2026-10-24): `_executar_passo` now immediately stops on `unverified` or `ambiguous` tool results instead of retrying a potentially applied UI action. Regression tests prove that uncertain/ambiguous clicks are executed at most once.
- [x] 32.9 - Expand inventory to installed-app registry entries; only expose a launch target when a concrete existing executable is identified.
  - Safety: never execute registry UninstallString; Start Menu entries remain preferred and duplicate display names are skipped.
  - Validation on 2026-10-24: inventory grew from 333 to 360 entries; 27 registry-only entries were added, 17 with verified executable paths. Entries without safe targets are discoverable but not launchable.

**Security boundary:** no arbitrary command-line execution, no implicit elevation, and no bypass of existing confirmations for consequential actions. Shortcut discovery and launching run as the logged-in Windows user.

---

## FASE FUTURA - Cloud Deployment (24/7)
- [ ] **Objetivo:** Migrar o backend (FastAPI + Telegram Bot) para um VPS (Virtual Private Server).
- [ ] **Motivo:** Permitir que o cérebro do MYRA e o bot do Telegram fiquem online 24/7, independentemente do PC local estar ligado ou desligado.
- [ ] **Arquitetura:** O PC local continuará sendo o 'worker' que executa as ações no navegador (Chrome + Extensão). O VPS receberá os comandos e os enfileirará. Quando o PC ligar, ele puxa a fila e executa.
- [ ] **Status:** Aguardando conclusão das fases locais e validação total do app iOS/API Remota.


## Atualização: pesquisa e respostas com evidências (2026-10-26)

- [x] Reforçada a instrução conversacional para evitar recusas genéricas e priorizar a resolução do pedido concreto.
- [x] Perguntas factuais diretas em português e inglês agora acionam pesquisa web sem exigir a palavra “pesquise”.
- [x] Síntese web orientada a cruzar evidências, priorizar fontes primárias, distinguir fatos de incertezas e responder o que for possível.
- [x] Neutralidade mantida em questões eleitorais: comparar propostas e evidências sem escolher pelo usuário.
- [x] 47 testes do Telegram aprovados; compilação Python e `git diff --check` sem erros. A qualidade do modelo em uma conversa real do Telegram ainda precisa de validação prática.


## Correção — troca de modelo no Telegram (2026-10-26)

- [x] Adicionado fallback conversacional: se o modelo escolhido falhar ao carregar ou gerar resposta, MYRA tenta o modelo padrão configurado e informa claramente que usou contingência, evitando silêncio após a troca.
- [x] Teste de regressão cobre falha do modelo selecionado e confirma que o fallback responde.
- [x] Testes Telegram: 48 aprovados; `py_compile` e `git diff --check` concluídos sem erros.


### Correção — pesquisa de alegações eleitorais no Telegram (2026-10-26)
- A busca não deve converter pedidos de evidências sobre suposto golpe/fraude em consultas genéricas sobre o resultado eleitoral.
- Preserva a pergunta original na consulta web e acrescenta termos de checagem factual, evidências verificáveis e fontes oficiais/primárias.
- Adicionado teste de regressão para a pergunta sobre alegação de golpe no segundo turno atribuída ao PT.
- Validação: `tests/test_telegram_bot.py` — 49 testes aprovados.


### Pesquisa investigativa imparcial e cruzamento de fontes (2026-10-26)
- Alegações de fraude, golpe, corrupção, irregularidade ou conspiração acionam três buscas com ângulos distintos: documentos oficiais/judiciais, checagem independente e cobertura jornalística.
- A pergunta original é preservada nas consultas; alegações eleitorais brasileiras acrescentam fontes pertinentes como TSE, auditorias e Ministério Público.
- A síntese deve procurar evidências favoráveis e contrárias, distinguir alegação de fato comprovado, verificar independência entre fontes, datas e contexto, e explicitar incertezas.
- O atalho de resposta pronta sobre resultados eleitorais não pode substituir a investigação quando a pergunta contém uma alegação de fraude/golpe.
- Validação: `tests/test_telegram_bot.py` — 49 testes aprovados; compilação Python e `git diff --check` aprovados.


### Corre??o de evid?ncias, parser de busca e respostas incompletas (2026-10-26)
- Removida a resposta eleitoral pr?-fabricada que inseria nome, votos, percentuais e URL sem deriv?-los da pesquisa real.
- A s?ntese agora instrui explicitamente a usar somente fatos/URLs presentes nos resultados e a rejeitar fontes de outro ano, pa?s, turno ou pleito.
- Aumentado o limite de gera??o da pesquisa para reduzir truncamentos em relat?rios com v?rias se??es; o envio ao Telegram j? divide mensagens longas.
- Substitu?do o parser r?gido de resultados do Google por extra??o HTML que aceita URLs diretas e links intermedi?rios, ignorando markup dentro de scripts.
- A rota `/web_search` tenta o Google como provedor alternativo quando o DuckDuckGo devolve uma p?gina de desafio em vez de resultados.
- Valida??o: `tests/test_telegram_bot.py` e `tests/test_tools_structured.py` ? 189 testes aprovados e 62 subtestes aprovados; `py_compile` e `git diff --check` aprovados.
- Limita??o ainda aberta: teste real em 2026-10-26 mostrou que DuckDuckGo devolve desafio HTTP 202 e Google n?o retorna resultados parse?veis neste ambiente. A rota agora reporta a falha de ambos sem fabricar fontes; o acesso real a um provedor de pesquisa utiliz?vel precisa ser resolvido antes de declarar a investiga??o web conclu?da.


### Pesquisa web: fallback RSS validado no backend (2026-10-26)
- [x] Adicionado fallback estruturado via Google News RSS após falha do DuckDuckGo e do parser HTML do Google.
- [x] Validado no ambiente real: a rota `POST /web_search` retorna HTTP 200 e cinco resultados com título, link e descrição para consulta sobre testes de integridade das urnas no segundo turno de 2022.
- [x] Reiniciado o backend MYRA com segurança para carregar o novo código.
- [x] Regressão: `tests/test_tools_structured.py` e `tests/test_telegram_bot.py` — 190 testes e 62 subtestes aprovados; `py_compile` e `git diff --check` aprovados.
- [x] Corrigido o contexto de perguntas curtas: a pesquisa extrai o tema da primeira frase do pedido longo e o prompt final agora inclui explicitamente o contexto da investigação e a pergunta mais recente.
- [x] Adicionado teste de regressão para a sequência de investigação Covaxin seguida de `Quem é o principal apontado?`; verifica que as consultas continuam no tema e que o briefing inteiro não contamina a busca.
- [ ] Pendente: validar a resposta investigativa completa de ponta a ponta no Telegram, incluindo relevância das fontes, verificação de páginas, datas/contexto e ausência de truncamento. O backend e os testes automatizados passaram; isso ainda não equivale a declarar a resposta final do bot validada.


## 2026-11-19 — Welcome Setup e prompt engineering
- [x] Tela de boas-vindas na primeira abertura do desktop, com opção explícita de concluir ou adiar antes de enviar a primeira mensagem.
- [x] Aba persistente **Primeiros passos** para reconfigurar o ambiente posteriormente.
- [x] Separar dependências essenciais das opcionais: instalador mantém core e Chromium; wheelhouse de visão/ML é incluído, mas só instalado mediante opt-in.
- [x] Endpoint local de diagnóstico e ativação offline de PyTorch CPU, OpenCV, ONNX Runtime, RapidOCR e Ultralytics.
- [x] Escolha opcional de instalar Ollama via winget e baixar um modelo local, com alternativas de tamanho e confirmação explícita.
- [x] Melhorador de prompts no composer: usa o modelo local, preserva intenção/restrições e devolve texto editável sem enviar automaticamente.
- [x] Endpoints de setup restritos a loopback e modelos limitados a uma allowlist.
- [ ] Validar o novo fluxo completo em instalação limpa do Windows (core, opt-in ML, Ollama e primeiro modelo).
- [ ] Validar instalação e setup equivalentes no macOS; os endpoints de Ollama/winget são específicos do Windows nesta etapa.

## 2026-11-20 — Telegram image follow-up routing

- [x] Recognize short composition follow-ups such as “Corpo todo” only when the latest assistant turn is a generated image.
- [x] Reuse the original image prompt and add a full-body/head-to-toe/wider-framing instruction; route directly to local ComfyUI rather than the general chat model.
- [x] Avoid changing unrelated conversations; regression tests cover both positive and negative context.
- [x] Telegram test suite: 81 passed; installed backend and installer source synchronized; backend restarted and Telegram/ComfyUI health checked.

## 2026-11-20 — Desktop image generation UX repair

- [x] Removed the forced first-run setup screen from startup; setup remains available from the sidebar but no longer hides chat and its image tools.
- [x] Fixed the desktop image-generation request to use the tested 512×768, 25-step profile for the RTX A2000 4 GB GPU.
- [x] Added generator health checks, useful API errors, prompt retention on failure, and verification that the returned image loads before it is saved in conversation history.
- [x] Fixed eager loading for detached generated-image elements.
- [x] Playwright end-to-end test: clean first-run profile, visible composer and enabled image button, click Generate, real local ComfyUI generation, image visible in chat, no JS errors.
- [ ] Package and publish a new Windows installer/release after final acceptance.

## 2026-11-20 — Photorealistic image generation and prompt fidelity

- [x] Installed Realistic Vision V6.0 B1 fp16 SD 1.5 checkpoint and the recommended Stability AI VAE locally; DreamShaper remains available as fallback.
- [x] Added local CPU-only Qwen literal translation, preserving requested attributes (including explicit hair color and clothing/nudity state) without inventing settings or poses; Ollama failure falls back to the untouched original prompt.
- [x] Added prompt provenance fields to generation results: original prompt, processed prompt and enhancement status.
- [x] Tuned sampler to DPM++ 2M SDE / Karras, 25–30 steps, CFG 5.5; added conditional negative prompting so nudity is not suppressed when explicitly requested and is not introduced into unrelated portraits.
- [x] Verified model and VAE files by SHA-256, ComfyUI model availability, and real 512×768 generations on the RTX A2000 4 GB profile; confirmed the literal translator maps “Gere a imagem de uma loira pelada” to “A nude blonde woman” without adding a beach or tan.
- [x] Added regression coverage for prompt translation, fallback behavior, explicit nudity preservation, external VAE wiring and the photorealistic sampler.
- [ ] Validate real Telegram generation from the user's exact natural-language request and assess visual fidelity across multiple prompt types; no universal semantic image verifier is claimed.

## 2026-11-19 — Telegram image flow, Windows updater and plugin status clarity

- [x] Telegram accepts `/image`, `/imagine`, `/gerar`, `/image_status` and natural-language image requests; generation runs in a background worker so polling/chat can continue.
- [x] Telegram checks local ComfyUI availability before generation and reports setup instructions rather than silently failing.
- [x] Telegram image jobs are serialized through a single VRAM-safe worker lock; later requests wait in the background queue while polling and chat remain responsive.
- [x] Added Windows current-user update watcher at logon and every 15 minutes; it verifies the SHA-256 of the matching x64 NSIS release asset and defers while the desktop/backend is running.
- [x] Removed the misleading generic “Em expansão” plugin badge from Integrations; it now links to the actual library and states clearly that third-party installation/isolation is still in development.
- [x] Restricted local API CORS to Tauri and localhost development origins, and added an Origin guard that blocks untrusted browser requests before they can trigger local actions; added regression tests.
- [x] Added optional hidden ComfyUI start/stop scripts, low-VRAM/CPU-VAE launch settings for the 4 GB RTX A2000, startup registration and setup documentation.
- [x] Persisted validated generated images to the MYRA data directory; desktop image requests now omit Base64 responses and store only local image URLs, while Telegram retains photo bytes; added API regression tests.
- [x] Fixed the Windows release workflow so manual builds derive the version from Cargo.toml instead of using a branch name in artifact filenames.
- [x] Fixed the installed Windows launcher to reload Telegram, browser-bridge, remote API and CORS settings from the user's Windows environment before starting the backend; secrets are never printed.
- [x] Installed a hidden Windows startup watcher that checks stable GitHub Releases every 15 minutes, defers updates while the widget/backend is active, and uses the updater's SHA-256 verification before silent installation.
- [x] Frontend JavaScript syntax, updater/ComfyUI PowerShell parsing, release-workflow YAML and `git diff --check` passed; latest full Python suite: 1,237 passed, 9 skipped, 12 xfailed, 3,250 subtests passed.
- [ ] Publish a stable GitHub Release with the matching x64 NSIS installer and `SHA256SUMS.txt`; automatic updates cannot discover unpublished builds.
- [x] Installed MYRA 0.26.4 into the normal per-user path `%LOCALAPPDATA%\Programs\MYRA`, verified packaged updater/ComfyUI resources, launched the installed app, and confirmed the installed backend reports Telegram connected and ComfyUI online.
- [x] Exercised the installed image API end-to-end: it generated a PNG, returned a persistent local URL without Base64, served the image file, and rejected an untrusted browser Origin with HTTP 403.
- [x] Installed official ComfyUI portable v0.46.0 and DreamShaper 8, verified both SHA-256 hashes, confirmed CUDA 13.0 detects the RTX A2000, and generated a real 512×512 PNG locally in 37 seconds; `/images/status` now reports the checkpoint online.
- [x] Verified a real Telegram `sendPhoto` delivery to the configured authorized chat using a locally generated PNG (Telegram confirmed message ID 619); command routing, background queue, MIME handling and image upload also pass automated tests.
- [ ] Implement the real plugin manager lifecycle: signed manifests, permissions, provenance/hash verification, install/enable/disable/uninstall, isolated execution, logs and rollback. The current plugin library is a catalogue/request queue, not an executable plugin manager.


## 2026-11-20 ? Local Runtime and Voice

- [x] Added the local runtime/Docker settings page, Compose manager for Ollama and SearXNG, server health probes, channel preferences and local-first mode.
- [x] Added local-only voice capture/transcription/speech routes and continuous conversation controls.
- [ ] Actual local speech engines/models are not installed in the current environment; end-to-end audio remains pending.
- [ ] Full backend containerization, credential vault, real channel status integration and wake-word detection remain pending.
- [x] Five focused runtime tests passed; Python compilation, JavaScript syntax and Docker Compose configuration validation passed.


## 2026-11-20 ? Kokoro TTS + Whisper STT (mandatory offline installer)

- [x] Replaced Piper as the primary speech generator with Kokoro v1.0 ONNX on CPU; pinned `pykokoro==0.10.13` and `onnxruntime==1.31.0`.
- [x] Bundled Brazilian Portuguese, US English and UK English voices, plus the en-US/en-GB pronunciation dictionaries.
- [x] Added `faster-whisper==1.2.1`, pinned PyAV 18.1.0 for compatibility, and bundled the multilingual `Systran/faster-whisper-small` model for CPU INT8 recognition.
- [x] Installer preparation provisions and validates every model before packaging; setup refuses to continue if either offline speech model is missing.
- [x] Verified offline wheelhouse resolution in a fresh Python 3.14 environment; TTS WAV generation passed for three language profiles and STT round-trip passed for Portuguese and English.
- [ ] Physical microphone/speaker validation in the Tauri WebView and clean offline install/reboot test remain.



### Voice - local activation phrase (initial implementation)
- [x] Desktop activation flow using the local microphone and browser-side energy VAD.
- [x] Verify "Hey MYRA" with local Faster-Whisper; common ASR variants include "Hey Mira", "Ei MYRA" and "Oi MYRA".
- [x] After activation, capture the next speech segment, transcribe locally and submit according to auto_send.
- [x] Explicit enable/disable control; microphone tracks are released when disabled or when the window closes.
- [ ] Validate with a physical microphone, distance, ambient noise and false-trigger testing.
- [ ] Evaluate a dedicated low-latency keyword-spotting model if Whisper CPU/latency is excessive.
- [ ] Rebuild and package the Windows installer with the updated interface.

Technical note: this initial version uses browser voice-activity detection plus local Whisper transcription as the wake-phrase verifier. It is not yet a dedicated KWS model; audio is not sent to cloud services.

## FASE 35 — Acesso universal a arquivos e autorizacao por acao (2026-12-04)

**Status: em andamento / prioridade ativa.** Leitura/listagem, busca textual limitada e consulta de metadados agora usam a politica comum de caminhos para workspace, perfil atual e unidades locais fixas/removiveis, sem cadastro manual. Areas do Windows, credenciais, perfis de outros usuarios, UNC e symlink/junction traversal sao bloqueados. Busca limitada a 5000 arquivos visitados, 2000 diretorios, 10 segundos, 1 MB por arquivo e 50 ocorrencias. Escrita/sobrescrita, criacao de pasta, movimento e exclusao exigem confirmacao explicita pela interface desktop. Auditoria JSONL persistente cobre solicitacao, aprovacao, cancelamento, expiracao e resultado sem registrar conteudo. Concorrencia e recuperacao apos falha cobertas por testes; build independente concluido, novo executavel copiado para target-fix e iniciado no Windows. Homologacao manual do fluxo e teste em unidade removivel fisica continuam pendentes.

- [x] 35.1 — Definir e implementar leitura/listagem em workspace, perfil atual e unidades locais fixas/removiveis sem cadastro manual; busca textual limitada adicionada.
- [x] 35.2 — Bloquear areas protegidas do Windows, arquivos/pastas de credenciais, perfis de outros usuarios, UNC e symlink/junction traversal.
- [x] 35.3 — Unificar listar, pesquisar, ler e consultar metadados sob a politica nova; `/list_dir`, `/search_in_files`, `/read_file` e `/file_info` usam a mesma protecao de caminhos.
- [x] 35.4 — Interceptar escrita, sobrescrita, criacao de pasta, movimento e exclusao na API antes da execucao.
- [x] 35.5 — Conectar o cartao desktop de aprovacao com caminho/acao e opcoes aprovar/cancelar; teste automatizado do cartao passou. Build independente concluido e novo executavel iniciado no Windows; teste automatizado do cartao passou. Validacao manual no aplicativo continua pendente.
- [x] 35.6 — Registrar solicitacao, aprovacao, cancelamento, expiracao e resultado em JSONL sem conteudo dos arquivos; lock protege o estado, execucao duplicada e cancelamento durante execucao sao bloqueados. Suite completa aprovada; testes cobrem concorrencia de solicitacoes/execucao e recuperacao apos falha. Estresse prolongado e teste em unidade removivel fisica continuam pendentes.
- [ ] 35.7 - Em progresso: testes automatizados cobrem traversal, symlinks/junctions nas rotas de leitura/listagem/metadados/pesquisa, UNC, arquivos grandes, concorrencia e falha simulada; falta validar uma unidade removivel fisica e stress prolongado.
- [ ] 35.8 — Validar ponta a ponta na interface instalada e em Windows real.

## PHASE 35 — Universal file access and per-action approval (2026-12-04)

**Status: in progress / active priority.** Read/list, bounded text search and file metadata use the shared path policy for the workspace, current user profile and local fixed/removable drives without manual per-folder registration. Windows areas, credentials, other profiles, UNC paths and symlink/junction traversal are blocked. Search is capped at 5,000 visited files, 2,000 directories, 10 seconds, 1 MB per file and 50 matches. Drive discovery is exposed as `list_drives`. Writes/overwrites, directory creation, moves and deletion require explicit desktop approval. A persistent JSONL audit records request, approval, cancellation, expiration and outcome without file contents. Approval concurrency and recovery after simulated execution failure are covered by tests; the independent build was copied to target-fix and launched on Windows. Manual approval-flow acceptance and testing on a physical removable drive remain open.

- [x] 35.1 — Implement read/list access for the workspace, current profile and local fixed/removable drives without manual registration; bounded text search added.
- [x] 35.2 — Block protected Windows areas, credential files/folders, other user profiles, UNC paths and symlink/junction traversal.
- [x] 35.3 — Unify listing, search, reading and metadata under the new policy; `/list_dir`, `/search_in_files`, `/read_file` and `/file_info` share the path guard.
- [x] 35.4 — Intercept writes, overwrites, directory creation, moves and deletion in the API before execution.
- [x] 35.5 — Connect the desktop approval card with path/action and approve/cancel; independent build completed and the new executable was launched on Windows; automated approval-card test passed. Manual in-app validation remains open.
- [x] 35.6 — Persist request, approval, cancellation, expiration and outcome as JSONL metadata without file contents; a lock protects state and duplicate execution/cancellation during execution are blocked. The full suite passes; request/execution concurrency and simulated failure-recovery tests are included. Extended stress and physical removable-drive testing remain open.
- [ ] 35.7 - In progress: automated tests cover traversal, symlinks/junctions across read/list/metadata/search, UNC, large files, concurrency and simulated failure; physical removable-drive validation and extended stress remain open.
- [ ] 35.8 — Validate end-to-end in the installed UI on real Windows.

## FASE 36 — Integracao do GitHub MCP ao MYRA (backlog imediato)

**Status: planejada.** O objetivo e incorporar o MCP como componente interno do MYRA, nao manter um segundo produto ou experiencia separada.

- [ ] 36.1 — Identificar o repositorio MCP instalado e revisar origem, licenca, dependencias e estado local.
- [ ] 36.2 — Mapear ferramentas e esquemas; separar leitura de operacoes que alteram repositorios.
- [ ] 36.3 — Integrar descoberta/chamadas ao catalogo interno de ferramentas MYRA, sem duplicar o bridge REA existente.
- [ ] 36.4 — Aplicar permissoes por capacidade, confirmacao para escrita/merge/issue/PR e protecao de credenciais.
- [ ] 36.5 — Testar autenticacao, erros, limites, timeout, logs e isolamento; documentar o que exige rede.

## PHASE 36 — GitHub MCP integration into MYRA (near-term backlog)

**Status: planned.** The goal is to incorporate MCP as an internal MYRA component, not to maintain a second product or separate user experience.

- [ ] 36.1 — Identify the installed MCP repository and review origin, licence, dependencies and local state.
- [ ] 36.2 — Map tools and schemas; separate read operations from repository-changing actions.
- [ ] 36.3 — Integrate discovery/calls into MYRA internal tool catalogue without duplicating the existing REA bridge.
- [ ] 36.4 — Apply capability permissions, approval for writes/merges/issues/PRs and credential protection.
- [ ] 36.5 — Test authentication, errors, limits, timeouts, logs and isolation; document network requirements.
