# Evolução da Myra

## Remira — chamada de voz
Diagnóstico: no código disponível não existia botão Remira nem STT/TTS; só menção futura a Whisper/Piper no roadmap. Por isso a função não funcionava.

Agora: botão **Remira** no widget oficial (`src/`). Um toque pede permissão do microfone, cumprimenta em voz e entra em conversa contínua: ouvir (Web Speech API, pt-BR) → `POST /remira/stream` autenticado (SSE, fala por frases; `/remira/turn` continua disponível) → resposta falada (`speechSynthesis`, pt-BR) → ouvir de novo. Toque durante a fala interrompe (barge-in) e volta a ouvir; toque fora da fala encerra. Estados visuais: ouvindo/pensando/falando/erro, com transcrição nas configurações. Se STT/TTS/microfone não estiverem disponíveis no WebView/Windows, a Remira mostra o motivo e o restante da Myra continua igual. Modelo: `MYRA_REMIRA_MODEL` ou `MYRA_CHAT_MODEL`, via Ollama local.

Validação manual necessária no Windows: permissão de microfone, voz pt-BR instalada, Ollama rodando com o modelo, e teste de interrupção/encerramento.

## Timeline, memória e escopos
- `GET /task_timeline/{task_id}`: objetivo, passos, ferramenta, resultado/erro, tempos e eventos.
- `POST /memory/remember` e `POST /memory/search`: memória estruturada local (preferência/projeto/decisão/tarefa/nota) com fonte e datas; o planner e a Remira consultam memórias relevantes.
- Escopos de token: leitura/escrita/execução/PC (ver `docs/SECURITY.md`).

## MCP local
`python -m tasks.mcp_server` (stdio JSON-RPC). Leitura liberada; execução exige `MYRA_MCP_ALLOW_EXECUTE=1` e `confirm=true`; PC exige `MYRA_MCP_ALLOW_PC=1` e confirmação. Configuração típica do cliente MCP: comando `python`, args `["-m","tasks.mcp_server"]`, cwd na raiz do repo.

## Navegador e widget
Caminho principal: extensão MV3/Browser Bridge; Playwright é reserva/legado do planner. Widget oficial: `src/` + `src-tauri/`. Widgets antigos (`widget/`, `widget-tauri/`) foram mantidos e autenticados; só arquivar após provar cobertura funcional no Windows — ainda não provado aqui.

## Telegram e iOS
Telegram: código e testes automatizados existentes + cliente autenticado; validação com bot real depende de token/chat IDs de Gabriel. iOS: ver `mobile-ios/README.md` e `docs/archive/PHASE28_3_IOS.md`; validação em aparelho não foi feita aqui.

## Qualidade e instalação
- Evals: `python evals/run_evals.py --dry-run` (sem executar tarefas) ou sem flag contra a API local.
- Dependências: `requirements-core.txt`, `requirements-vision.txt`, `requirements-test.txt`.
- Setup: `.\setup.ps1` (ou `-Vision`); atualização com rollback: `.\update.ps1`.
- `agent.py` continua monolítico: extração em routers foi adiada por risco; paridade de rotas está travada por teste.

### Modelos de voz gratuitos
- STT atual: Web Speech API do WebView/sistema (gratuita, sem chave; qualidade e privacidade dependem do WebView/Windows). Transcrição parcial aparece enquanto Gabriel fala; silêncio de 1,2s ou resultado final envia automaticamente.
- TTS atual: `speechSynthesis` do sistema, preferindo voz pt-BR natural/neural (ex.: vozes Microsoft Francisca/Antônio quando instaladas no Windows), sem custo nem chave.
- Evolução local recomendada, ainda não baixada aqui: Whisper.cpp/faster-whisper (MIT) para STT local e Piper (MIT) com voz pt-BR para TTS local mais consistente. Requer download de modelos e validação de latência/qualidade no PC de Gabriel; nenhum serviço pago é usado.
