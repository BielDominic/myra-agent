# DeepSeek Harness — auditoria de integração com a MYRA

Status: auditoria inicial baseada na branch `main` consultada em 2026-12-13.
Branch de trabalho: `feat/deepseek-harness-integration`.

## Decisão arquitetural

A MYRA permanece o produto, a interface e o runtime principal. O DeepSeek Harness
não será instalado como uma segunda aplicação nem será executado como serviço
paralelo obrigatório. A integração deve ser seletiva e incremental.

O Harness está em Developer Preview e declara mudanças incompatíveis. A sua
licença é MIT, mas dependências de terceiros têm avisos/licenças próprios.
Não importar código ou dependências sem inventário de licenças, revisão de
segurança e teste de compatibilidade.

## O que já existe na MYRA (não duplicar)

A documentação e os módulos consultados mostram que a MYRA já possui:

- Planner multi-passo com observar → agir → verificar → recuperar.
- Persistência SQLite, pausa/retomada, timeline e auditoria de tarefas.
- Multiagentes locais por papéis (pesquisa, código, desktop, revisão), com
  executor real, dependências, escopos default-deny e aprovações vinculadas
  à ferramenta e aos argumentos.
- Memória estruturada local, objetivos de longo prazo e aprendizado opt-in.
- Endpoint local OpenAI-compatible `/v1/chat/completions`.
- Modelos locais via Ollama, monitorização de modelos e fallback de geração
  de texto; a documentação do changelog 0.26.42 declara fallback sem repetir
  ações/ferramentas.
- Caixa de aprovações, undo, autenticação local e escopos separados.
- Interface própria Tauri/Desktop, widget e identidade visual oficial.

Referências internas: `docs/ARCHITECTURE.md`, `docs/MYRA-COMPLETE-TRAIL.md`,
`docs/TOOLS.md`, `docs/SECURITY.md`, `tasks/multiagent.py`,
`tasks/multiagent_executor.py`, `agent.py`, `tasks/version.py`.

## Capacidades do Harness que merecem adaptação

1. **Catálogo/adaptadores de provedores:** estudar o modelo de providers
   configuráveis, incluindo API customizada, URL base, protocolo, modelos e
   credenciais referenciadas. Prioridade alta, mas primeiro mapear o roteamento
   atual da MYRA para evitar criar um segundo router.
2. **Abstração de plugins:** adotar apenas interfaces/contratos úteis para
   provedores e ferramentas. Não substituir o registro de ferramentas nem
   os escopos/aprovações atuais.
3. **Configuração por perfil:** avaliar perfis de modelos para tarefas
   (chat, código, visão) sem quebrar a configuração existente nem misturar
   credenciais entre utilizadores.
4. **Resiliência de chamadas:** comparar políticas de retry, timeouts e erros
   transitórios. Nunca repetir automaticamente uma ação com efeitos externos.
5. **Observabilidade:** avaliar eventos estruturados de chamadas de modelo,
   custo/latência e falhas, mantendo logs sem segredos.

## Não importar

- Web UI, Desktop UI ou servidor web do Harness.
- Runtime Cordis inteiro como dependência obrigatória.
- Segunda camada de multiagentes, memória ou sessões.
- Ferramentas com permissões mais amplas que os escopos atuais.
- Qualquer execução de código/comandos do Harness sem sandbox e aprovação.

## Plano de implementação seguro

### Fase A — inventário do runtime de modelos (parcial)

A inspeção inicial confirmou que o planner usa `tasks.simple_task._llm` com
Ollama direto, enquanto o changelog documenta fallback para outras rotas.
A auditoria completa de chat, voz, visão e configurações ainda é necessária.

### Fase B — adaptador compatível e opt-in (primeira entrega)

Implementado nesta branch: `tasks/model_provider.py` adiciona um adaptador
stdlib para Ollama e APIs OpenAI-compatible; `tasks.simple_task._llm` passa
pelo adaptador, preservando Ollama como padrão. A configuração usa variáveis
`MYRA_LLM_*`, sem UI nova nem segredos no repositório. Há testes unitários
para seleção de provider, DeepSeek URL, payload JSON, validação de URL e
respostas vazias. Endpoints HTTP remotos são recusados; HTTP só é permitido
para loopback. Consulte `docs/MODEL-PROVIDERS.md`.

O adaptador foi ligado também ao chat principal através do motor
`remote-openai-compatible`. Com provider remoto explicitamente selecionado,
ele é tentado antes da cadeia de modelos locais; falha/timeout cai para os
modelos locais sem repetir ferramentas. Mensagens com imagens não seguem para
a nuvem. Voz (STT/TTS) e visão permanecem locais. A configuração visual de
providers ainda não existe e a validação na máquina Windows continua pendente.

### Fase A — inventário do runtime de modelos (bloqueador)

Mapear o caminho real de configuração, cliente Ollama, fallback, chat,
planner, voz, visão e testes. Identificar os pontos de extensão existentes,
variáveis de ambiente, persistência de credenciais e migrações. Não alterar
o comportamento nesta fase.

### Fase C — perfis e roteamento

Adicionar perfis de modelo por capacidade apenas se não duplicar o router
atual. Fallback restrito a geração de texto; nunca repetir chamadas de
ferramentas ou ações. Manter compatibilidade com instalações existentes.

### Fase D — testes e validação

Cobrir provider local mockado, timeout, resposta vazia, indisponibilidade,
fallback, isolamento de credenciais, redaction de logs e garantia de que
nenhuma ferramenta é repetida. Executar suite relevante e evals.

### Fase E — validação na máquina

Validar no Windows do utilizador com Ollama e hardware real antes de marcar
como pronto. Não declarar teste local/hardware como concluído a partir de CI.

## Critérios de aceitação

- MYRA continua a abrir pela instalação/atalhos existentes; nenhuma UI nova.
- Ollama permanece funcional e padrão quando nenhuma configuração adicional
  é definida.
- Nenhuma credencial ou dado pessoal é versionado.
- Multiagentes, memória, histórico, tarefas, aprovações e undo existentes
  permanecem compatíveis.
- Nenhuma ação externa é repetida por retry/fallback.
- Testes automatizados passam; limitações de validação Windows são declaradas.
- Alterações são entregues por PR separado; não fazer merge automático.

## Fontes externas

- DeepSeek Harness: https://github.com/deepseek-ai/deepseek-harness
- Provider configuration guide:
  https://github.com/deepseek-ai/deepseek-harness/blob/main/docs/user/guide/providers.md
- Safety notice:
  https://github.com/deepseek-ai/deepseek-harness/blob/main/SAFETY.md
- License: https://github.com/deepseek-ai/deepseek-harness/blob/main/LICENSE


## Ronda 2026-12-13 — ferramentas de código (conceitos reimplementados)

Matriz completa (inventário, evidência, backlog): relatório da ronda
`MATRIZ-DEEPSEEK-HARNESS.md` entregue ao Gabriel. Nesta ronda, sem
copiar código do harness (MIT; conceitos reimplementados no estilo da
Myra, atribuição nos cabeçalhos dos módulos novos):

- `tasks/file_tools.py` — `edit_file` (trecho único, escrita atómica,
  guarda de versão por hash: conceito `tool-fs` + `fs-observation-policy`)
  e `glob_files` (conceito `tool-fs-search`), confinados ao workspace;
  rotas `POST /edit_file` e `POST /glob_files`, registo no planner e
  escopos por papel (`codigo`; `glob_files` também pesquisa/revisão).
- `tasks/todo_list.py` — `todo_write` (conceito `tool-todo`): lista
  inteira, um `em_progresso`, lembrete de lista parada no loop e
  reconstrução a partir do histórico ao retomar.
- Poda do histórico no prompt do planner (conceito
  `compaction-tool-result-pruner`/`spill`): args longos (o HTML inteiro
  de um `write_file`) deixam de ser repetidos em cada decisão e há
  orçamento total com poda dos resultados antigos.
- Lembrete anti-repetição (conceito `guard/repeat-tool-reminder`): a
  primeira chamada idêntica repetida não executa nem aborta — o modelo
  é avisado para mudar de abordagem; repetir depois disso aborta.
- Roteamento: "faça uma landing page…" / "crie um site…" / "monta um
  jogo…" são ação explícita e entram no loop de ferramentas (antes
  caíam no chat de uma só chamada e geravam tudo numa resposta —
  timeout de 120s). O prompt do planner manda decompor com
  `todo_write`, um `write_file` por ficheiro, `edit_file` para
  correções e verificação com `glob_files`/`read_file`.
- Testes: `tests/test_harness_tools.py` (12), incluindo landing page
  ponta a ponta com planner falso.
