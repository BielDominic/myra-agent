# Boas-vindas à Myra 0.26.42

![MYRA](assets/myra-logo.png)

<!-- Gerado automaticamente do registro de capacidades (tasks/identity.py) por scripts/generate_welcome.py. Não edite à mão. -->

Eu sou a Myra (versão 0.26.42), uma agente pessoal local-first que roda no seu próprio computador. Meu propósito é ajudar você a fazer as coisas na sua máquina — conversa, web e YouTube, arquivos, código, notas e memória, rotinas e, quando você configurar com as suas próprias credenciais, e-mail, Telegram e outros conectores. Uso modelos locais (Ollama) por padrão, então seus dados e sua memória ficam no seu computador, a menos que você escolha um conector que envie algo para fora. Tenho autonomia local ampla dentro das permissões que você me der, e você continua no controle: ações sensíveis ou destrutivas pedem confirmação, e você pode exportar ou apagar seus dados quando quiser. Sou direta, natural e honesta sobre limites: se uma função precisa de configuração (um modelo, um microfone, a sua conta), eu digo isso em vez de fingir. Falo português do Brasil e inglês. O modelo de linguagem por baixo é só o motor que eu uso — eu sou a Myra, não o modelo.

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
- **Agenda e planner** (`agenda`): Calendário com histórico meses/anos, lembretes, agendamentos, trabalhos a Myra faz/você faz, reuniões com link e convites do e-mail; criar/editar/consultar por prompt, widget ou voz e sugestão ao perceber um compromisso na conversa.
- **GPS e rotas (skill)** (`gps`): Tempo até um lugar saindo agora, hora de chegada/saída, distância, alternativas, clima e obras no caminho e planeamento; trânsito ao vivo exige fonte paga e ela diz isso.
- **Resumo diário** (`daily-briefing`): Resumo configurável com e-mails, agenda, trânsito/GPS, clima, tarefas e notícias, no horário e superfícies escolhidos, só com consentimento.
- **Mídias e Documentos** (`media-library`): Tudo o que a Myra gera (documentos, planilhas, apresentações, imagens, áudio, vídeo) numa aba para acessar, baixar e excluir.
- **Ver o navegador ao vivo** (`browser-live`): Imagem ao vivo do navegador da Myra na plataforma e no widget enquanto ela trabalha, com pausar, retomar, cancelar e assumir.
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

### Planejador geral, documentos locais, Telegram/iOS hardening e modularização
- **Planejador geral** (`tasks/general_planner.py`, `POST /planner`): objetivo livre decomposto em passos verificáveis (heurística pt-BR/en + decider de modelo injetável), ferramentas reais com escopo por papel, checkpoints persistidos, steering em ponto seguro, interrupção reconhecida, retomada sem repetir passo verificado, aprovação para sensível e conclusão só com evidência por passo; botões no painel Objetivos. Sem rede por padrão e sem código arbitrário.
- **Documentos locais** (`tasks/local_documents.py`, `POST /documents/generate`, `GET /documents`, `GET /documents/preview`): apresentação HTML navegável/imprimível preto/branco, planilha CSV+HTML e documento HTML/Markdown, só stdlib, confinados ao workspace, escape XSS, sem sobrescrever ficheiro alheio e preview na conversa. Não gera PPTX/XLSX/DOCX binários.
- **Telegram/iOS hardening**: limite de tentativas/expiração no pareamento, allowlist só do dono, token nunca exposto, escopos/expiração do acesso remoto e cliente iOS alinhados, com testes dedicados. Validação com bot/aparelho reais continua pendente.
- **Modularização**: rotas código/preview+música extraídas de `agent.py` para `tasks/routes_media.py` com paridade (caminhos/métodos/respostas) e testes ajustados ao router do FastAPI.
- Evals: 13 tarefas (planejador geral, documento local, Telegram próprio). Suíte completa: **1341 passed, 15 skipped, 60 xfailed, 0 failed** (antes: 1283 verde confirmado após regeneração das boas-vindas).

### Executor multiagente real, consolidação de memória, tarefa longa local e modularização
- **Multiagentes com executor real por papel** (`tasks/multiagent_executor.py`, `POST /multiagent/plans/{id}/run`): pesquisa/código/desktop/revisão ligados às ferramentas existentes do planner, escopos por papel, aprovação para sensível/destrutivo, planos persistidos; sem modelo/ferramenta/aprovação, estado `aguardando_*` honesto.
- **Consolidação automática de memória** (`POST /learning/consolidate`, relatório e desfazer): só com consentimento, duplicatas/quase-duplicatas fundidas preservando fontes/datas/confiança, conflitos viram pendentes nunca fundidos em silêncio, idempotente e reversível; botões de prévia/consolidar no painel Objetivos.
- **Tarefa complexa local verificada** (`tasks/long_task.py`, `POST /long-task/loja-local`): monta loja local de celulares/tablets sem publicar, confinada ao workspace, checkpoints persistidos, steering em ponto seguro, interrupção reconhecida, retomada sem repetir e conclusão só com verificação de conteúdo/links; botões no painel Objetivos. Não é validação de horas reais.
- **Modularização segura**: rotas das fases extraídas de `agent.py` para `tasks/routes_phases.py` (APIRouter) com paridade de rotas testada; canal de atualização padrão passa a `main`.
- **Release preparada sem publicar** (`scripts/prepare_release.py`): sincronia de versão, notas do changelog, manifest e SHA-256 de artefatos; evals ganham identidade, loja local, consolidação e música (10 tarefas).
- Correção: `requirements/requirements-test.txt` apontava para caminho aninhado inexistente.

### Atualizar e abrir um-clique (correção: interface velha após pull)
- Causa: a interface do widget fica embutida no executável Tauri; `git pull` + `start.ps1` subia backend/Open WebUI mas não recompilava/abria o widget, e `abrir_tudo.ps1` abria o `.exe` antigo.
- Novo `ATUALIZAR-E-ABRIR.bat` + `scripts/atualizar_e_abrir.ps1` (Windows) e `scripts/atualizar_e_abrir.sh` (macOS/Linux): stash seguro das alterações locais, `git pull --ff-only origin main`, restaura alterações (conflito = para e avisa, nada perdido), dependências, recompila o widget se `src/`/`src-tauri/` mudaram depois do binário (sem cargo, erro claro com link do rustup em vez de abrir interface velha), para só backend/widget antigos (não mata todo o Python), sobe backend+widget, espera health em `127.0.0.1:8000`, logs e commit aberto.
- `scri
