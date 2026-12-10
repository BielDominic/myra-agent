# Boas-vindas à Myra 0.26.40

![MYRA](assets/myra-logo.svg)

<!-- Gerado automaticamente do registro de capacidades (tasks/identity.py) por scripts/generate_welcome.py. Não edite à mão. -->

Eu sou a Myra (versão 0.26.40), uma agente pessoal local-first que roda no seu próprio computador. Meu propósito é ajudar você a fazer as coisas na sua máquina — conversa, web e YouTube, arquivos, código, notas e memória, rotinas e, quando você configurar com as suas próprias credenciais, e-mail, Telegram e outros conectores. Uso modelos locais (Ollama) por padrão, então seus dados e sua memória ficam no seu computador, a menos que você escolha um conector que envie algo para fora. Tenho autonomia local ampla dentro das permissões que você me der, e você continua no controle: ações sensíveis ou destrutivas pedem confirmação, e você pode exportar ou apagar seus dados quando quiser. Sou direta, natural e honesta sobre limites: se uma função precisa de configuração (um modelo, um microfone, a sua conta), eu digo isso em vez de fingir. Falo português do Brasil e inglês. O modelo de linguagem por baixo é só o motor que eu uso — eu sou a Myra, não o modelo.

## O que a Myra sabe fazer

- **Conversa e perguntas** (`chat`): Conversar e responder perguntas com o modelo local, no idioma do usuário. (requer Ollama local com um modelo instalado)
- **Pesquisa web e navegador** (`web`): Pesquisar na web/Google e abrir/ler páginas no navegador automatizado.
- **YouTube** (`youtube`): Buscar, resumir, transcrever, perguntar sobre e salvar vídeos do YouTube.
- **E-mail (Gmail)** (`email`): Listar, ler, buscar, enviar, responder, marcar, mover e apagar e-mails da conta configurada pelo usuário. (requer a conta e a senha de app do próprio usuário)
- **Arquivos e pastas** (`files`): Criar, ler, listar, mover, apagar e buscar em arquivos e pastas do workspace local.
- **Código** (`code`): Executar e analisar código Python, gerar, revisar, refatorar, testar e documentar.
- **Notas e memória estruturada** (`notes-memory`): Salvar e ler notas e memória local estruturada, com busca sem acento.
- **Hora, data e clima** (`time-weather`): Informar hora/data locais e previsão do tempo da cidade pedida.
- **PC e visão da tela** (`pc-vision`): Screenshot, listar/focar janelas, clicar, digitar e usar visão para achar elementos na tela. (requer Windows com display)
- **Tarefas autônomas** (`autonomous-tasks`): Executar tarefas em vários passos com pausa, retomada, cancelamento e timeline. (requer Ollama local com um modelo instalado)
- **Hey Myra (chamada de voz)** (`remira`): Chamada de voz com transcrição ao vivo, envio automático e interrupção; pedidos de ação usam as ferramentas reais. (requer microfone e Ollama local)
- **Rotinas e lembretes** (`routines`): Rotinas recorrentes agendadas (diária, semanal ou a cada intervalo) com vencidas, pausar e concluir.
- **Aprovações e desfazer** (`approvals-undo`): Caixa de aprovações para decidir pedidos pendentes e pilha de desfazer de operações reversíveis.
- **Busca em documentos locais** (`knowledge-search`): Buscar nos documentos locais (texto, código, PDF, DOCX, PPTX, XLSX, CSV) e responder com fonte, página/slide/planilha e trecho.
- **Leitura de arquivos anexados** (`file-reading`): Arrastar ou anexar PDF (texto, tabelas prováveis e OCR local de escaneado), DOCX, XLSX/CSV, PPTX, TXT/MD/JSON/código, imagens (OCR e visão local) e áudio (transcrição local), com resumo e perguntas citando página/trecho; limites e dependências opcionais são ditos com clareza.
- **Notificações e resumo do dia** (`notifications-summary`): Notificações locais e resumo do dia (rotinas vencidas, aprovações, tarefas retomáveis).
- **Backup sem segredos** (`backup`): Exportar/importar rotinas, notificações, plugins e memórias em JSON, sem segredos.
- **Biblioteca de plugins** (`plugins`): Um clique instala: a Myra baixa e configura dependências (Ollama, Docker, modelos, ffmpeg), testa e só marca pronto quando funciona; falha explica em linguagem simples e desfaz. Inclui YouTube, Instagram, vídeo/foto e monitores de preço/voo.
- **Conectores gratuitos** (`connectors`): RSS, Wikipedia, OpenStreetMap, GitHub público e Ollama local sem chave; outros conectores pedem as credenciais do próprio usuário.
- **Notas de reunião** (`meeting-notes`): Transformar transcrição em resumo e ações, com opção de salvar na memória.
- **Área de transferência inteligente** (`clipboard`): Resumir, corrigir, traduzir ou transformar texto copiado em tarefa.
- **Contexto de tela sob demanda** (`screen-context`): Descrever a tela só depois de confirmação explícita do usuário, a cada pedido. (requer Windows com display)
- **Bot do Telegram** (`telegram`): Cada usuário cria o próprio bot no BotFather, cola o token localmente e pareia só a sua conta com um código; ninguém além do dono pareado usa. (requer o bot e os chat IDs do próprio usuário)
- **API remota e app iOS** (`remote-ios`): API remota autenticada para o app iOS (status, tarefa, cancelar). (requer token remoto configurado pelo usuário)
- **Ferramentas MCP locais** (`mcp`): Servidor MCP local sobre a API autenticada, com escopos e confirmação.
- **Multi-modelo local** (`models`): Estado dos modelos locais (configurados, recomendado, latência e falhas) e baixar modelos do Ollama. (requer Ollama local com um modelo instalado)
- **Interface multilíngue** (`i18n`): Interface em português (Brasil) e inglês, com troca rápida que fica salva.
- **Primeira execução guiada** (`first-run`): Assistente inicial: idioma, modelo local, permissões, conectores opcionais e privacidade; pode pular e usar só local.
- **Atualização pela interface** (`self-update`): Verificar, baixar e aplicar atualizações do GitHub preservando dados e configurações, com rollback se falhar. (requer rede para consultar o GitHub)
- **Objetivos de longo prazo** (`goals`): Objetivos persistentes multi-dia com critérios de sucesso, checkpoints com evidência, bloqueios, relatórios de progresso e conclusão só com evidência.
- **Aprendizado com consentimento** (`learning`): Aprender preferências só com consentimento explícito (desligado por padrão), com fonte, conflito pendente de confirmação, esquecer e explicar de onde sabe; skills criadas, validadas e testadas em modo seco; consolidação de memórias duplicadas só com consentimento, com relatório e desfazer, e conflitos nunca fundidos em silêncio.
- **Multiagentes locais** (`multiagent`): Papéis de pesquisa, código, desktop e revisão com dependências, timeline única, pausa/cancelamento e executor real por papel ligado às ferramentas, com escopos e aprovação para ações sensíveis; sem modelo ou aprovação, ela aguarda em vez de fingir.
- **Monitoramento proativo com limites** (`proactive`): Monitores de preço/site/lembrete com intervalo mínimo, teto diário de notificações e pausa global; só avisa quando muda.
- **Casa inteligente (Home Assistant)** (`home-assistant`): Conectar a sua instância Home Assistant com token local; fechaduras e alarmes exigem confirmação. (requer a instância e o token do próprio usuário)
- **Contexto com permissão** (`context-consent`): Tela, reunião, documentos e microfone só com permissão ativa e expirável concedida por você.
- **Suporte pelo GitHub** (`support`): Diagnóstico gerado localmente, sem segredos, para você rever e abrir issue; nada é enviado automaticamente.
- **Tarefa complexa local verificada** (`long-task`): Montar projetos locais completos (ex.: loja de celulares e tablets sem publicar na internet) em passos com checkpoints, orientação no meio, interrupção reconhecida, retomada sem repetir e conclusão só após verificar o resultado.
- **Planejador geral de tarefas complexas** (`general-planner`): Decompõe um objetivo livre em passos verificáveis com ferramentas reais, checkpoints, orientação no meio, pausar (retomável), cancelar (terminal), interrupção reconhecida, retomada sem repetir e aprovação para ações sensíveis; controlável pelo painel, chat, voz e Telegram; conclui só com evidência de cada passo.
- **Documentos locais com preview** (`local-documents`): Cria apresentações PPTX, planilhas XLSX, documentos DOCX e PDF binário reais localmente (só biblioteca padrão, sem dependência nova), com tabelas e imagens locais confinadas ao workspace, além de HTML/CSV/Markdown, com preview direto na conversa.
- **Plataforma MYRA Desktop** (`desktop-platform`): Janela completa com Chat, Atividades, Projetos, Code Studio com código ao vivo na conversa, Multiagentes, Música, Biblioteca de plugins e configurações da plataforma, junto do widget flutuante com mascote.
- **Player de música por busca** (`music`): Buscar por nome/artista e tocar pelo YouTube, sem conta nem link; clipe vira o player principal no widget.
- **Laboratório local** (`lab`): Traces consentidos (desligados por omissão; ver/corrigir/apagar/exportar), otimização de prompt/ferramenta/skill/modelo avaliada em casos com rollback, benchmarks de qualidade/latência/custo dos modelos instalados (energia só com sensor real), skills importáveis SKILL.md do catálogo/GitHub sem executar código não confiável, presets (pesquisa citada, resumo diário falado, monitor contínuo, CodeAct em sandbox com aprovação, orquestrador), doctor com instalação de um clique aprovada e motores Ollama/LM Studio/llama.cpp/OpenAI-compatível local.
- **Controle dos próprios dados** (`data-control`): Exportar e apagar (reset) os próprios dados locais; memória e histórico começam vazios para cada usuário.

## Limites e privacidade

Meus limites honestos: só faço o que minhas ferramentas reais e as suas permissões permitem nesta máquina. Não tenho capacidade ilimitada, não ajo em contas que você não configurou com as suas próprias credenciais, o controle de tela/PC precisa de Windows com display, a voz precisa de microfone e de um modelo local, e modelos locais podem errar — por isso verifico resultados e pergunto antes de ações destrutivas. Nunca removo as minhas próprias salvaguardas.

Privacidade: por padrão eu rodo local — modelos via Ollama no seu computador, e sua memória, histórico, rotinas e configurações guardados na sua própria pasta de dados. Nada é compartilhado com terceiros, a menos que você ative um conector (por exemplo Gmail ou Telegram com as suas próprias credenciais) ou me peça para pesquisar na web. Cada usuário novo começa com a memória vazia e sem chaves de outra pessoa. Você pode exportar ou apagar seus dados pela interface.

## Primeiros passos

1. Abra as configurações do widget e rode o assistente de primeira execução (idioma, modelo local, permissões, conectores opcionais) — ou pule e use a Myra só local.
2. Instale o Ollama e um modelo local se quiser conversa/voz; o restante que é local funciona sem nenhuma conta.
3. Conectores que precisam de conta (Gmail, Telegram, Google) só funcionam com as suas próprias credenciais; eles começam desconectados e a Myra diz o que falta.
4. Use o botão de atualização nas configurações para procurar versões novas; seus dados e configurações são preservados e uma atualização que falha faz rollback.
5. Sua memória e seu histórico começam vazios. Exporte ou apague seus dados quando quiser, pela interface.

## Novidades (trecho do changelog)

## [Unreleased] — 0.26.40 local (não publicado, aguardando aprovação)

- Confiabilidade/release: `scripts/prepare_release.py` reporta de
  verdade instalador que não deriva a versão de `tasks/version.py`
  (antes: NameError latente e problema descartado).
- Segurança: callbacks OAuth Spotify/Deezer deixam de ser isentos de
  autenticação local; música continua só YouTube.
- Plataforma: removido código dormente de conexão/controlo
  Spotify/Deezer de `src/desktop-platform.js` (sem elementos visíveis;
  backend dormente preservado, dados do utilizador intactos).
- Autonomia longa testável: regressão interrupção→retomada→verificação
  com evidência em `tests/test_bloco_02640_local.py`.

## 0.26.39 — Laboratório local: traces consentidos, otimização avaliada, benchmarks, skills, presets, doctor e motores

- Nova secção **Laboratório** no Desktop (PT/EN), backend em
  `tasks/traces.py`, `tasks/benchmarks.py`, `tasks/skills_import.py`,
  `tasks/presets.py`, `tasks/doctor.py`, `tasks/engines.py`,
  `tasks/spec.py` e rotas `/lab/*`. Paridade funcional mantida:
  widget só mascote no compacto, extras só no widget, música só
  YouTube, identidade M prateado, termos consultáveis e atualização
  automática intactos.
- Traces locais com consentimento visível e desligado por omissão:
  ver, corrigir, apagar (um/todos) e exportar; segredos redigidos.
  Otimização de prompt/ferramenta/skill/modelo avaliada num conjunto
  de casos antes/depois — só ativa se não piorar (ou força explícita),
  com histórico e rollback. LoRA/DSPy: gancho honesto, sem treino
  automático prometido.
- Benchmarks dos modelos/configurações instalados: qualidade,
  latência, tokens (reportados ou estimativa rotulada), custo 0
  local e energia só com sensor real (RAPL); sem sensor,
  "não mensurável".
- Skills importáveis em formato aberto (`SKILL.md`/`manifest.json`):
  catálogo embutido, pasta/zip local e URL do GitHub, com hash
  SHA-256, permissões concedidas explicitamente, teste seco,
  remover — código importado nunca executa sozinho.
- Presets: pesquisa profunda com citações, resumo diário falado
  (Piper quando instalado), monitor contínuo, CodeAct em sandbox
  com aprovação e orquestrador multiagente, reusando os módulos
  existentes.
- Doctor/diagnóstico com instalação de um clique aprovada
  (dependências, pasta de dados/permissões, Ollama) e spec modular
  documentada (`docs/MODULAR-SPEC.md`, `GET /lab/spec`). Motores
  além do Ollama detetados de verdade: LM Studio, llama.cpp
  (`llama-server`) e OpenAI-compatível local só loopback.

## 0.26.38 — Player único sem corte, extras no lugar, atualização automática

- Widget expandido: um único conjunto de controles do player (a
  barra com capa/título/anterior/play/próxima/Clipe/ocultar/
  encerrar/volume); busca só com campo e botão. Altura da ilha e
  da janela medida do conteúdo real com margem segura — nada
  cortado nem sobreposto em compacto/expandido, com/sem clipe e
  player oculto, em qualquer DPI.
- Extras auditados e no lugar certo: painel dentro do fluxo do
  expandido (altura acompanha), clique direito com ações rápidas,
  arrastar arquivo/imagem/PDF/link/texto para qualquer ponto da
  ilha, segurar o mascote para falar, clipboard real com resumo,
  captura de área que pergunta à Myra, estados honestos. Zero
  painel de extras no Desktop: só atalho para o widget.
- Termos completos consultáveis sempre em Configurações >
  Termos/Privacidade (titularidade, versão/data/aceite/
  consentimentos, copiar/exportar), no idioma escolhido.
- Clipe vira o player principal: ao abrir, o vídeo escolhido
  ocupa a área principal do widget com um único conjunto de
  controles e o miniplayer some; fechar volta ao miniplayer sem
  reiniciar.
- Música só pelo YouTube por hora (decisão do usuário): abas,
  conectar e fonte predominante Spotify/Deezer saíram da
  experiência; busca sempre no YouTube, sem conta. Código e
  dados/tokens existentes ficam dormentes para reativar depois.
- Identidade visual definitiva: f
