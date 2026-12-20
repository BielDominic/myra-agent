# Evolução da Myra

> **Documento subordinado:** o roadmap/trilha canónico é [MYRA-COMPLETE-TRAIL.md](MYRA-COMPLETE-TRAIL.md). Em caso de divergência, vale a trilha.


## Hey Myra — chamada de voz (antes chamada "Remira")
Diagnóstico: no código disponível não existia botão Remira nem STT/TTS; só menção futura a Whisper/Piper no roadmap. Por isso a função não funcionava.

Agora: botão **Hey Myra** no widget oficial (`src/`). Um toque pede permissão do microfone, cumprimenta em voz e entra em conversa contínua: ouvir (Web Speech API, pt-BR) → `POST /remira/stream` autenticado (SSE, fala por frases; `/remira/turn` continua disponível) → resposta falada (`speechSynthesis`, pt-BR) → ouvir de novo. Toque durante a fala interrompe (barge-in) e volta a ouvir; toque fora da fala encerra. Estados visuais: ouvindo/pensando/falando/erro, com transcrição nas configurações. Se STT/TTS/microfone não estiverem disponíveis no WebView/Windows, a Remira mostra o motivo e o restante da Myra continua igual. Modelo: `MYRA_REMIRA_MODEL` ou `MYRA_CHAT_MODEL`, via Ollama local.

Validação manual necessária no Windows: permissão de microfone, voz pt-BR instalada, Ollama rodando com o modelo, e teste de interrupção/encerramento.

## Timeline, memória e escopos
- `GET /task_timeline/{task_id}`: objetivo, passos, ferramenta, resultado/erro, tempos e eventos.
- `POST /memory/remember` e `POST /memory/search`: memória estruturada local (preferência/projeto/decisão/tarefa/nota) com fonte e datas; o planner e a Remira consultam memórias relevantes.
- Escopos de token: leitura/escrita/execução/PC (ver `docs/SECURITY.md`).

## MCP local
`python -m tasks.mcp_server` (stdio JSON-RPC). Leitura liberada; execução exige `MYRA_MCP_ALLOW_EXECUTE=1` e `confirm=true`; PC exige `MYRA_MCP_ALLOW_PC=1` e confirmação. Configuração típica do cliente MCP: comando `python`, args `["-m","tasks.mcp_server"]`, cwd na raiz do repo.

## Navegador e widget
Caminho principal: Chrome via CDP sem extensão, perfil próprio persistente da Myra por padrão; perfil pessoal opcional com limitação do Chrome. Widget oficial: `src/` + `src-tauri/`. Widgets antigos (`widget/`, `clients/widget-tauri/`) foram mantidos e autenticados; só arquivar após provar cobertura funcional no Windows — ainda não provado aqui.

## Telegram e iOS
Telegram: código e testes automatizados existentes + cliente autenticado; validação com bot real depende de token/chat IDs de Gabriel. iOS: ver `clients/mobile-ios/README.md` e `docs/archive/PHASE28_3_IOS.md`; validação em aparelho não foi feita aqui.

## Qualidade e instalação
- Evals: `python evals/run_evals.py --dry-run` (sem executar tarefas) ou sem flag contra a API local.
- Dependências: `requirements/requirements-core.txt`, `requirements/requirements-vision.txt`, `requirements/requirements-test.txt`.
- Setup: `.\setup.ps1` (ou `-Vision`); atualização com rollback: `.\scripts\update.ps1`.
- `agent.py` continua monolítico: extração em routers foi adiada por risco; paridade de rotas está travada por teste.

### Modelos de voz gratuitos
- STT atual: Web Speech API do WebView/sistema (gratuita, sem chave; qualidade e privacidade dependem do WebView/Windows). Transcrição parcial aparece enquanto Gabriel fala; silêncio de 1,2s ou resultado final envia automaticamente.
- TTS atual: `speechSynthesis` do sistema, preferindo voz pt-BR natural/neural (ex.: vozes Microsoft Francisca/Antônio quando instaladas no Windows), sem custo nem chave.
- Evolução local recomendada, ainda não baixada aqui: Whisper.cpp/faster-whisper (MIT) para STT local e Piper (MIT) com voz pt-BR para TTS local mais consistente. Requer download de modelos e validação de latência/qualidade no PC de Gabriel; nenhum serviço pago é usado.

## Novas funções e biblioteca (2026-12-09)

- Rotinas/lembretes recorrentes (`/routines`), caixa de aprovações e undo
  de arquivo (`/approvals`, `/undo`), busca de conhecimento local com
  fontes (`/knowledge/search`), notificações e resumo do dia
  (`/notifications`, `/daily_summary`, botão Resumo no widget).
- Backup/restauração sem segredos (`/backup/export|import`), plugins com
  escopos (`/plugins`), notas de reunião (`/meeting/notes`), área de
  transferência inteligente (`/clipboard/transform`), contexto de tela
  sob demanda com confirmação (`/screen_context`) e roteamento
  multi-modelo com latência/qualidade (`/models/status|record`).
- Biblioteca real de plugins gratuitos (`/plugins/catalog|install|import`,
  desinstalar/rollback, hash SHA-256, escopos antes de instalar, importação
  de pasta/zip sem executar código) e conectores gratuitos
  (`/connectors/status|rss|wikipedia|osm`, `/ollama/models|pull`).
  Google Calendar/Drive exigem OAuth do usuário e aparecem como
  desconectados até configurar — nada de estado fingido.
- Widget: Orb intocado; configurações ganharam Biblioteca, Conectores,
  Aprovações, Notificações, Memória e Saúde com dados reais das rotas.
