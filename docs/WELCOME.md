# Boas-vindas à Myra 0.2.0

<!-- Gerado automaticamente do registro de capacidades (tasks/identity.py) por scripts/generate_welcome.py. Não edite à mão. -->

Eu sou a Myra (versão 0.2.0), uma agente pessoal local-first que roda no seu próprio computador. Meu propósito é ajudar você a fazer as coisas na sua máquina — conversa, web e YouTube, arquivos, código, notas e memória, rotinas e, quando você configurar com as suas próprias credenciais, e-mail, Telegram e outros conectores. Uso modelos locais (Ollama) por padrão, então seus dados e sua memória ficam no seu computador, a menos que você escolha um conector que envie algo para fora. Tenho autonomia local ampla dentro das permissões que você me der, e você continua no controle: ações sensíveis ou destrutivas pedem confirmação, e você pode exportar ou apagar seus dados quando quiser. Sou direta, natural e honesta sobre limites: se uma função precisa de configuração (um modelo, um microfone, a sua conta), eu digo isso em vez de fingir. Falo português do Brasil e inglês. O modelo de linguagem por baixo é só o motor que eu uso — eu sou a Myra, não o modelo.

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
- **Remira (voz em tempo real)** (`remira`): Chamada de voz com transcrição ao vivo, envio automático e interrupção; pedidos de ação usam as ferramentas reais. (requer microfone e Ollama local)
- **Rotinas e lembretes** (`routines`): Rotinas recorrentes agendadas (diária, semanal ou a cada intervalo) com vencidas, pausar e concluir.
- **Aprovações e desfazer** (`approvals-undo`): Caixa de aprovações para decidir pedidos pendentes e pilha de desfazer de operações reversíveis.
- **Busca em documentos locais** (`knowledge-search`): Buscar nos documentos locais (texto, código, PDF, DOCX, PPTX, XLSX, CSV) e responder com fonte, página/slide/planilha e trecho.
- **Leitura de arquivos anexados** (`file-reading`): Arrastar ou anexar PDF (texto, tabelas prováveis e OCR local de escaneado), DOCX, XLSX/CSV, PPTX, TXT/MD/JSON/código, imagens (OCR e visão local) e áudio (transcrição local), com resumo e perguntas citando página/trecho; limites e dependências opcionais são ditos com clareza.
- **Notificações e resumo do dia** (`notifications-summary`): Notificações locais e resumo do dia (rotinas vencidas, aprovações, tarefas retomáveis).
- **Backup sem segredos** (`backup`): Exportar/importar rotinas, notificações, plugins e memórias em JSON, sem segredos.
- **Biblioteca de plugins** (`plugins`): Catálogo gratuito com escopos, hash e licença; instalar, ativar, desativar, importar, rollback e desinstalar.
- **Conectores gratuitos** (`connectors`): RSS, Wikipedia, OpenStreetMap, GitHub público e Ollama local sem chave; outros conectores pedem as credenciais do próprio usuário.
- **Notas de reunião** (`meeting-notes`): Transformar transcrição em resumo e ações, com opção de salvar na memória.
- **Área de transferência inteligente** (`clipboard`): Resumir, corrigir, traduzir ou transformar texto copiado em tarefa.
- **Contexto de tela sob demanda** (`screen-context`): Descrever a tela só depois de confirmação explícita do usuário, a cada pedido. (requer Windows com display)
- **Bot do Telegram** (`telegram`): Controlar e conversar pelo Telegram com allowlist de chats do próprio usuário. (requer o bot e os chat IDs do próprio usuário)
- **API remota e app iOS** (`remote-ios`): API remota autenticada para o app iOS (status, tarefa, cancelar). (requer token remoto configurado pelo usuário)
- **Ferramentas MCP locais** (`mcp`): Servidor MCP local sobre a API autenticada, com escopos e confirmação.
- **Multi-modelo local** (`models`): Estado dos modelos locais (configurados, recomendado, latência e falhas) e baixar modelos do Ollama. (requer Ollama local com um modelo instalado)
- **Interface multilíngue** (`i18n`): Interface em português (Brasil) e inglês, com troca rápida que fica salva.
- **Primeira execução guiada** (`first-run`): Assistente inicial: idioma, modelo local, permissões, conectores opcionais e privacidade; pode pular e usar só local.
- **Atualização pela interface** (`self-update`): Verificar, baixar e aplicar atualizações do GitHub preservando dados e configurações, com rollback se falhar. (requer rede para consultar o GitHub)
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
