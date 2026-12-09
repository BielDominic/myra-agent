// Myra i18n — pt-BR (fonte) / en. Troca rápida e persistente (localStorage
// "myra-lang" + backend /settings). Traduz telas estáticas, painéis
// dinâmicos, ações, estados e erros sem tocar no Orb/olho/overlay: o
// observer ignora .mascot/myra-orb e o overlay.
(function () {
  "use strict";
  var KEY = "myra-lang";
  var DICT = {
    "Pense além. Crie com a": "Think beyond. Create with",
    "SEU AMBIENTE DE INTELIGÊNCIA": "YOUR INTELLIGENCE WORKSPACE",
    "Uma IA local para explorar ideias, desenvolver projetos e transformar planos em ação.": "A local AI to explore ideas, build projects and turn plans into action.",
    "projetos e transformar planos em ação.": "projects and turn plans into action.",
    "Explorar capacidades": "Explore capabilities",
    "Conheça o ecossistema MYRA": "Discover the MYRA ecosystem",
    "Criar um projeto": "Create a project",
    "Da ideia ao primeiro protótipo": "From idea to first prototype",
    "Desenvolver código": "Build code",
    "Escreva, analise e teste comigo": "Write, review and test with me",
    "Buscar conversa...": "Search chats...", "Conversas": "Chats",
    "CONVERSAS": "CHATS", "ECOSSISTEMA": "ECOSYSTEM", "HOJE": "TODAY", "PRINCIPAL": "MAIN", "SISTEMA E CONEXÕES": "SYSTEM & CONNECTIONS",
    "O que vamos construir hoje?": "What shall we build today?",
    "Enter para enviar": "Enter to send",
    "Shift + Enter para nova linha": "Shift + Enter for a new line",
    "Aguardando backend": "Waiting for backend",
    "Backend local indisponível": "Local backend unavailable",
    "Ambiente privado": "Private workspace",
    "Processamento local": "Local processing",
    "Atividades": "Activity", "Projetos": "Projects",
    "Pré-visualização": "Preview", "Multiagentes": "Multi-agents", "Automação": "Automation", "MULTIAGENTES": "MULTI-AGENTS",
    "Música": "Music", "Ferramentas": "Tools", "Integrações": "Integrations",
    "Credenciais": "Credentials", "Biblioteca de plugins": "Plugin library",
    "Servidores e Docker": "Servers & Docker", "Autonomia": "Autonomy",
    "Modelos": "Models", "Primeiros passos": "Getting started",
    "Nova conversa": "New chat", "Ocultar widget": "Hide widget",
    "Mostrar widget": "Show widget", "Abrir plataforma": "Open platform",
    "Salvar modelo": "Save model", "Modelo local": "Local model",
    "O que vamos construir hoje?": "What shall we build today?",
    "Enviar mensagem": "Send message", "Interromper tarefa atual": "Stop current task",
    "Nenhuma atividade em andamento": "No activity in progress",
    "Configurações": "Settings", "Buscar música ou artista": "Search music or artist",
    "Peça algo à Myra…": "Ask Myra something…",
    "Execução agora": "Running now", "Funções rápidas": "Quick actions",
    "Abrir funções rápidas": "Open quick actions", "Ligando…": "Connecting…",
    "Sua resposta": "Your reply", "Responder": "Reply",
    "Nenhuma tarefa agora. Peça algo no chat, no Telegram, por voz ou aqui — acompanhe e controle tudo neste painel.":
      "No tasks right now. Ask in chat, Telegram, by voice or here — follow and control everything in this panel.",
    "Do backend: chat, Telegram, voz e widget": "From the backend: chat, Telegram, voice and widget",
    "Um clique instala: a Myra baixa e configura o que falta, testa e só marca pronto quando funciona. Se algo falhar, ela explica em linguagem simples e desfaz a instalação.":
      "One click installs: Myra downloads and sets up what is missing, tests it, and only marks it ready when it works. If something fails, she explains in plain language and undoes the install.",
    "Avatar MYRA": "MYRA Avatar", "Pré-visualização ao vivo": "Live preview",
    "Modelo visual": "Visual model", "Estilo do avatar": "Avatar style",
    "Animação fluida ou visual sólido": "Fluid animation or solid look",
    "Orb animado": "Animated orb", "Orb sólido": "Solid orb",
    "Minimalista": "Minimal", "Cor principal": "Main color",
    "Cor do avatar sólido": "Solid avatar color", "Cor dos olhos": "Eye color",
    "Contraste dos olhos": "Eye contrast", "Gradiente 1": "Gradient 1",
    "Gradiente 2": "Gradient 2", "Gradiente 3": "Gradient 3",
    "Primeira cor do orb animado": "First animated orb color",
    "Segunda cor do orb animado": "Second animated orb color",
    "Terceira cor do orb animado": "Third animated orb color",
    "Restaurar padrão MYRA": "Restore MYRA default", "Salvar avatar": "Save avatar",
    "Instalar com um clique": "Install with one click",
    "Ativar e testar": "Enable and test", "✓ Pronto e testado": "✓ Ready and tested",
    "Continuar": "Continue", "Aguardando sua aprovação": "Waiting for your approval",
    "Aguardando sua resposta": "Waiting for your reply",
    "(sem mensagem)": "(no message)", "(sem resultado)": "(no result)",
    "0 passos": "0 steps", "A cada…": "Every…", "Abrir arquivo": "Open file",
    "Abrir configurações e funções": "Open settings and functions",
    "Agendadas no backend": "Scheduled in the backend", "Alternar": "Toggle",
    "Alternar modo": "Toggle mode", "Alternar modo da tarefa": "Toggle task mode",
    "Aparência": "Appearance", "Aprovações": "Approvals",
    "Atalho: Ctrl+Shift+M": "Shortcut: Ctrl+Shift+M",
    "Atalho: Ctrl+Shift+P": "Shortcut: Ctrl+Shift+P",
    "Atalho: Ctrl+Shift+S": "Shortcut: Ctrl+Shift+S",
    "Atalhos locais (salvos neste widget)": "Local shortcuts (saved in this widget)",
    "Ativado": "On", "Ativar ou desativar sons e efeitos": "Turn sounds and effects on or off",
    "Atualizar": "Refresh", "Atualizar aprovações": "Refresh approvals",
    "Atualizar estado": "Refresh status", "Atualizar lista": "Refresh list",
    "Atualizar resumo do dia": "Refresh daily summary",
    "Avisos gerados pela Myra (rotinas concluídas, plugins instalados…).": "Notices generated by Myra (finished routines, installed plugins…).",
    "Ação": "Action", "Backup em JSON (exportado ou para importar)": "Backup as JSON (exported or to import)",
    "Baixar": "Download", "Baixar .json": "Download .json", "Biblioteca": "Library",
    "Busca local nos documentos do workspace (.md, .txt, .py), com fonte e trecho.": "Local search in workspace documents (.md, .txt, .py), with source and excerpt.",
    "Busca local nos documentos do workspace (texto, código, PDF, DOCX, PPTX, XLSX, CSV), com fonte e trecho. Também pode arrastar ou anexar um arquivo para a Myra ler, resumir e responder perguntas citando a página/trecho.": "Local search in workspace documents (text, code, PDF, DOCX, PPTX, XLSX, CSV), with source and excerpt. You can also drag or attach a file for Myra to read, summarize and answer questions citing the page/excerpt.",
    "Arraste um arquivo aqui ou clique para anexar": "Drag a file here or click to attach",
    "Arrastar arquivo aqui ou clicar para anexar": "Drag a file here or click to attach",
    "PDF, DOCX, XLSX/CSV, PPTX, TXT/MD/JSON/código, imagem (OCR/visão) e áudio (transcrição local)": "PDF, DOCX, XLSX/CSV, PPTX, TXT/MD/JSON/code, image (OCR/vision) and audio (local transcription)",
    "Perguntar sobre o arquivo anexado": "Ask about the attached file",
    "Ex.: qual é o prazo do contrato?": "E.g.: what is the contract deadline?",
    "Perguntar": "Ask",
    "Anexe um arquivo primeiro.": "Attach a file first.",
    "Digite a pergunta sobre o arquivo.": "Type your question about the file.",
    "Procurando a resposta no arquivo…": "Looking for the answer in the file…",
    "Resposta com fontes do arquivo.": "Answer with sources from the file.",
    "Arquivo lido, mas sem texto extraível — veja o aviso.": "File read, but with no extractable text — see the warning.",
    "Buscar": "Search", "Buscar na memória": "Search memory",
    "Buscar na memória (vazio = recentes)": "Search memory (empty = recent)",
    "Buscar nos documentos": "Search documents", "Buscar plugin": "Search plugins",
    "Buscar plugin (ex.: rss, mapas, modelos)": "Search plugins (e.g. rss, maps, models)",
    "Caminho da pasta ou do .zip": "Folder or .zip path", "Caminho do plugin": "Plugin path",
    "Cancelar": "Cancel", "Cancelar tarefa": "Cancel task", "Cancelar task": "Cancel task",
    "Categoria": "Category", "Claro ou escuro": "Light or dark",
    "Colar da área de transferência": "Paste from clipboard",
    "Cole a transcrição: a Myra resume e extrai as ações mencionadas.": "Paste the transcript: Myra summarizes it and extracts the mentioned actions.",
    "Cole aqui o que foi dito…": "Paste what was said here…",
    "Cole o texto aqui ou use o botão abaixo.": "Paste the text here or use the button below.",
    "Comportamento": "Behavior", "Concluido": "Done", "Conectores": "Connectors",
    "Configurações e funções": "Settings and functions",
    "Confirmo: pode olhar minha tela agora": "I confirm: you may look at my screen now",
    "Contexto de tela é privado: a Myra só captura e descreve a tela depois da sua confirmação explícita, a cada pedido.": "Screen context is private: Myra only captures and describes the screen after your explicit confirmation, on every request.",
    "Conteúdo da memória": "Memory content", "Copiar": "Copy",
    "Copiar detalhes do erro": "Copy error details", "Copiar erro": "Copy error",
    "Copiar notas": "Copy notes", "Copiar resultado": "Copy result",
    "Cor de destaque": "Accent color", "Cor do mascote e dos detalhes": "Mascot and detail color",
    "Corrigir": "Fix",
    "Código importado não é executado: fica inativo até você ativar com os escopos concedidos.": "Imported code is not executed: it stays inactive until you enable it with the granted scopes.",
    "Decisão": "Decision", "Desativado": "Off", "Desativar sons e efeitos": "Turn off sounds and effects",
    "Descrever minha tela": "Describe my screen", "Desempenho": "Performance",
    "Desfazer": "Undo", "Desligada": "Off", "Destravado": "Unlocked", "Dia": "Day",
    "Documentos": "Documents", "Domingo": "Sunday", "Ensinar algo à Myra": "Teach Myra something",
    "Erro": "Error", "Esc para voltar": "Esc to go back", "Escopos que você concede": "Scopes you grant",
    "Estado real de cada conector — desconectado aparece como desconectado, com o motivo.": "Real state of each connector — disconnected shows as disconnected, with the reason.",
    "Etapas recentes": "Recent steps", "Ex.: contrato aluguel": "E.g. rental contract",
    "Ex.: https://…/feed.xml ou Lisboa": "E.g. https://…/feed.xml or Lisbon",
    "Ex.: o que está aberto agora?": "E.g. what is open right now?",
    "Executando...": "Running...", "Executar como tarefa": "Run as task",
    "Execuções recentes": "Recent runs",
    "Exporta rotinas, notificações, plugins e memórias. Segredos nunca entram no backup.": "Exports routines, notifications, plugins and memories. Secrets never enter the backup.",
    "Exportar backup": "Export backup", "Fechar": "Close", "Fechar widget": "Close widget",
    "Funções da Myra": "Myra functions", "Gerar notas": "Generate notes",
    "Guardadas localmente neste widget": "Saved locally in this widget",
    "Guardar na memória": "Save to memory", "Histórico": "History", "Hora": "Time",
    "ID da tarefa": "Task ID", "ID da tarefa (task-…)": "Task ID (task-…)",
    "Impedir que seja arrastado": "Prevent dragging", "Importar": "Import",
    "Importar plugin": "Import plugin",
    "Importar plugin local (pasta ou .zip com manifest.json)": "Import local plugin (folder or .zip with manifest.json)",
    "Iniciar chamada Remira": "Start Remira call", "Intervalo": "Interval",
    "Ler RSS": "Read RSS", "Ligar": "Turn on", "Limpar": "Clear",
    "Linha do tempo completa de uma tarefa: passos, resultados e erros registrados.": "Full timeline of a task: recorded steps, results and errors.",
    "Listar modelos": "List models", "Mais sólido": "More solid", "Mais transparente": "More transparent",
    "Mapa (OSM)": "Map (OSM)", "Marcar todas como lidas": "Mark all as read", "Memória": "Memory",
    "Memória estruturada da Myra: busque o que ela guardou ou ensine algo novo.": "Myra's structured memory: search what she saved or teach something new.",
    "Modelo Ollama": "Ollama model", "Modelos Ollama (locais e gratuitos)": "Ollama models (local and free)",
    "Modelos, Remira, Telegram e acesso remoto — cada item com o estado real do backend.": "Models, Remira, Telegram and remote access — each item with the backend's real state.",
    "Modo compacto": "Compact mode", "Monitor de GPU": "GPU monitor",
    "Mostrar": "Show", "Mostrar consumo de VRAM na tela": "Show VRAM usage on screen",
    "Nome curto (ex.: Resumo diário)": "Short name (e.g. Daily summary)",
    "Nome do modelo p/ baixar": "Model name to download", "Nota": "Note",
    "Notificações": "Notifications",
    "Notificações, rotinas vencidas, aprovações e tarefas retomáveis, direto do backend.": "Notifications, due routines, approvals and resumable tasks, straight from the backend.",
    "Nova rotina agendada": "New scheduled routine", "Não perturbe": "Do not disturb",
    "O backup exportado aparece aqui; cole um backup para importar.": "The exported backup appears here; paste a backup to import it.",
    "O que a MYRA deve fazer quando executar esta rotina": "What MYRA should do when running this routine",
    "O que a Myra deve lembrar?": "What should Myra remember?",
    "O resultado aparece aqui.": "The result appears here.", "Objetivo atual": "Current goal",
    "Operações reversíveis registradas (ex.: escrita de arquivo). Desfazer restaura o conteúdo anterior.": "Recorded reversible operations (e.g. file writes). Undo restores the previous content.",
    "Pausar": "Pause",
    "Pedidos que aguardam a sua decisão. Aprovar ou rejeitar registra a decisão no backend.": "Requests waiting for your decision. Approving or rejecting records the decision in the backend.",
    "Pergunta sobre a tela (opcional)": "Question about the screen (optional)",
    "Personalize o widget": "Customize the widget",
    "Plugins gratuitos embutidos. Os escopos são mostrados antes de instalar e você confirma cada instalação.": "Built-in free plugins. Scopes are shown before installing and you confirm each install.",
    "Posição do widget": "Widget position", "Preferência": "Preference", "Preferências": "Preferences",
    "Planejador geral ao vivo": "Live general planner", "Planejar": "Plan",
    "Executar / retomar": "Run / resume", "Orientar": "Steer",
    "Interromper": "Interrupt", "Atualizar estado": "Refresh state",
    "Documentos locais": "Local documents",
    "Objetivo (ex.: criar relatório local e verificar)": "Goal (e.g. create a local report and verify it)",
    "Objetivo do planejador": "Planner goal",
    "Orientação sem parar (ex.: incluir também a verificação final)": "Steer without stopping (e.g. also include the final check)",
    "Orientação para o planejador": "Guidance for the planner",
    "Passos verificados": "Verified steps",
    "Nenhum plano carregado ainda. Planeje um objetivo ou atualize o estado.": "No plan loaded yet. Plan a goal or refresh the state.",
    "Descreva um objetivo livre: a Myra decompõe em passos verificáveis, executa com checkpoints e só conclui com evidência. Este painel mostra o estado real guardado no checkpoint — orientar e interromper funcionam durante a execução; interromper guarda o checkpoint para retomar (o planejador não tem cancelar). Passo sensível só avança com a sua aprovação.": "Describe a free-form goal: Myra breaks it into verifiable steps, runs with checkpoints and only finishes with evidence. This panel shows the real state stored in the checkpoint — steering and interrupting work during the run; interrupting saves the checkpoint to resume later (the planner has no cancel). A sensitive step only proceeds with your approval.",
    "Documentos locais têm preview na conversa.": "Local documents have a preview in the conversation.",
    "Preparando tarefa": "Preparing task", "Progresso da tarefa": "Task progress", "Projeto": "Project",
    "Quarta": "Wednesday", "Quinta": "Thursday", "Reduzir o tamanho do widget": "Shrink the widget",
    "Remira — chamada de voz": "Remira — voice call",
    "Remira — chamada de voz com a Myra": "Remira — voice call with Myra",
    "Repetir": "Repeat", "Repetição": "Repeat", "Resultado": "Result", "Resumir": "Summarize",
    "Resumo": "Summary", "Reunião": "Meeting", "Rotinas": "Routines",
    "Rotinas agendadas ficam no backend e vencem no horário escolhido. Atalhos locais antigos continuam abaixo, sem perda.": "Scheduled routines live in the backend and come due at the chosen time. Old local shortcuts stay below, nothing lost.",
    "Salvar o resumo na memória": "Save the summary to memory",
    "Salvar rotina agendada": "Save scheduled routine",
    "Salvar só como atalho local": "Save only as a local shortcut", "Saúde": "Health",
    "Segunda": "Monday", "Sexta": "Friday", "Sons": "Sounds", "Sons de interação": "Interaction sounds",
    "Sábado": "Saturday", "Tarefa": "Task", "Tarefa atual": "Current task", "Tela": "Screen",
    "Tema": "Theme", "Tentar novamente": "Try again", "Terça": "Tuesday", "Texto": "Text",
    "Tipo": "Type", "Tipo da nova memória": "New memory type", "Toda semana": "Every week",
    "Todas as categorias": "All categories", "Todo dia": "Every day", "Todos os tipos": "All types",
    "Traduzir p/ pt-BR": "Translate to pt-BR", "Transcrição da reunião": "Meeting transcript",
    "Transformar": "Transform",
    "Transforme um texto copiado: resumir, corrigir, traduzir ou virar tarefa.": "Transform copied text: summarize, fix, translate or turn it into a task.",
    "Transparência": "Transparency", "Transparência do widget": "Widget transparency",
    "Travar posição": "Lock position", "Título curto": "Short title", "Título da memória": "Memory title",
    "URL do feed RSS, termo da Wikipedia ou lugar no mapa": "RSS feed URL, Wikipedia term or place on the map",
    "Um toque inicia a chamada. Fale naturalmente; toque de novo para interromper ou encerrar.": "One tap starts the call. Speak naturally; tap again to interrupt or end.",
    "Usar um conector gratuito": "Use a free connector", "VRAM da GPU": "GPU VRAM",
    "Ver timeline": "View timeline", "Verificar saúde": "Check health", "Virar tarefa": "Turn into task",
    "Voltar": "Back", "Voltar (Esc)": "Back (Esc)", "horas": "hours", "minutos": "minutes",
    "📋 Copiar": "📋 Copy", "🔁 Repetir": "🔁 Repeat",
    // estados/ações/erros dinâmicos dos painéis e do widget
    "Carregando aprovações…": "Loading approvals…", "Carregando catálogo…": "Loading catalog…",
    "Carregando notificações…": "Loading notifications…",
    "Carregando operações reversíveis…": "Loading reversible operations…",
    "Carregando rotinas…": "Loading routines…", "Buscando na memória…": "Searching memory…",
    "Cole a transcrição da reunião primeiro.": "Paste the meeting transcript first.",
    "Desfazer a última operação": "Undo the last operation", "Excluir": "Delete",
    "Gerando notas da reunião…": "Generating meeting notes…", "GitHub público": "Public GitHub",
    "Guardado na memória.": "Saved to memory.", "Guardando na memória…": "Saving to memory…",
    "Importando plugin (sem executar código)…": "Importing plugin (without running code)…",
    "Importar este backup? Rotinas, notificações e plugins dele serão adicionados.": "Import this backup? Its routines, notifications and plugins will be added.",
    "Informe o lugar para buscar no mapa.": "Enter the place to look up on the map.",
    "Lendo a área de transferência…": "Reading the clipboard…",
    "Nada aguardando aprovação.": "Nothing waiting for approval.",
    "Nada na memória para essa busca.": "Nothing in memory for that search.",
    "Nenhum lugar encontrado.": "No place found.",
    "Nenhum modelo baixado no Ollama ainda.": "No model downloaded in Ollama yet.",
    "Nenhum plugin gratuito encontrado para esse filtro.": "No free plugin found for that filter.",
    "Nenhuma aprovação registrada.": "No approvals recorded.",
    "Nenhuma rotina agendada ainda. Crie a primeira acima.": "No scheduled routines yet. Create the first one above.",
    "Nenhuma tarefa atual registrada neste widget.": "No current task recorded in this widget.",
    "Notificações marcadas como lidas.": "Notifications marked as read.",
    "Não consegui carregar as rotinas.": "Could not load routines.",
    "Não consegui carregar o catálogo.": "Could not load the catalog.",
    "Preencha o nome e a instrução da rotina.": "Fill in the routine name and instruction.",
    "Preencha o título e o que a Myra deve lembrar.": "Fill in the title and what Myra should remember.",
    "Pronto. Você pode executar isso como tarefa.": "Done. You can run this as a task.",
    "Rollback concluído.": "Rollback complete.", "Rotina ativada.": "Routine enabled.",
    "Rotina concluída e reagendada.": "Routine completed and rescheduled.",
    "Rotina excluída.": "Routine deleted.", "Rotina pausada.": "Routine paused.",
    "Salvando rotina agendada…": "Saving scheduled routine…",
    "Sem descrição retornada.": "No description returned.",
    "Sem notificações.": "No notifications.", "Sem resumo disponível.": "No summary available.",
    "Tela descrita. A confirmação foi consumida: confirme de novo para outro olhar.": "Screen described. The confirmation was consumed: confirm again for another look.",
    "a área de transferência está vazia": "the clipboard is empty",
    "autenticação local indisponível no widget": "local authentication unavailable in the widget",
    "backend da Myra não respondeu — verifique se ele está ligado": "Myra's backend did not respond — check that it is running",
    "carregando": "loading", "erro": "error", "nenhum": "none",
    "leitura da área de transferência indisponível neste WebView — cole o texto manualmente (Ctrl+V)": "clipboard reading unavailable in this WebView — paste the text manually (Ctrl+V)",
    "o texto não é um JSON válido": "the text is not valid JSON",
    "Concluída": "Completed", "Erro na Remira": "Remira error",
    "Microfone bloqueado. Permita o microfone para a Myra nas configurações de privacidade do Windows e toque em Remira de novo.": "Microphone blocked. Allow the microphone for Myra in Windows privacy settings and tap Remira again.",
    "Microfone não autorizado. Permita o microfone para a Myra no Windows e toque em Remira de novo.": "Microphone not authorized. Allow the microphone for Myra in Windows and tap Remira again.",
    "Nenhuma execução concluída ainda.": "No completed runs yet.",
    "Não consegui iniciar a tarefa. Verifique se o backend da MYRA está ativo.": "Could not start the task. Check that MYRA's backend is running.",
    "O modelo não retornou resposta.": "The model returned no answer.",
    "Pausar no próximo ponto seguro (Ctrl+Shift+P)": "Pause at the next safe point (Ctrl+Shift+P)",
    "Reconhecimento de voz indisponível neste WebView. Verifique a permissão do microfone no Windows ou use o chat por texto.": "Speech recognition unavailable in this WebView. Check the microphone permission in Windows or use text chat.",
    "Remover rotina": "Remove routine",
    "Salve uma tarefa acima para criar sua primeira rotina.": "Save a task above to create your first routine.",
    "Tarefa sem descrição": "Task without description",
    "As etapas executadas aparecerão aqui.": "Executed steps will appear here.",
    "A tarefa pausada não apareceu na lista de retomada.": "The paused task did not appear in the resume list.",
    "Apagar todo o histórico local de tarefas? Esta ação não pode ser desfeita.": "Delete the whole local task history? This cannot be undone.",
    // primeira execução / boas-vindas / atualização / dados / idioma
    "Idioma": "Language", "Português (Brasil) / English": "Portuguese (Brazil) / English",
    "Primeiros passos": "First steps", "Boas-vindas": "Welcome", "Atualização": "Update",
    "Meus dados": "My data", "Verificar atualização": "Check for updates",
    "Atualizar agora": "Update now", "Exportar meus dados": "Export my data",
    "Apagar meus dados": "Erase my data", "Pular e usar só local": "Skip and use local only",
    "Concluir configuração": "Finish setup", "Seu nome (opcional)": "Your name (optional)",
    "Sua cidade (opcional, p/ clima)": "Your city (optional, for weather)",
    "Modelo local (Ollama)": "Local model (Ollama)",
    "Permissões e privacidade": "Permissions and privacy",
    "Conectores opcionais": "Optional connectors",
    "Ver boas-vindas": "View welcome guide"
  };
  // Frases dentro de textos dinâmicos concatenados (contagens, erros…).
  var PHRASES = [
    [" aprovação(ões) aguardando você.", " approval(s) waiting for you."],
    [" e resumo salvo na memória.", " and summary saved to memory."],
    [" item(ns) indisponível(is) — veja o motivo acima.", " item(s) unavailable — see the reason above."],
    [" memória(s) encontrada(s).", " memory item(s) found."],
    [" notificação(ões) não lida(s).", " unread notification(s)."],
    [" operação(ões) reversível(is).", " reversible operation(s)."],
    [" rotina(s) agendada(s)", " scheduled routine(s)"],
    [" · não lida", " · unread"], [" · próxima: ", " · next: "],
    [" · sem medições ainda", " · no measurements yet"],
    [" · é a próxima a desfazer", " · is the next to undo"],
    [" · erro: ", " · error: "], [" às ", " at "], [", próxima em ", ", next in "],
    ["? O código não será executado na importação.", "? The code will not run on import."],
    ["Desfazer a última operação (", "Undo the last operation ("],
    ["Download concluído: ", "Download complete: "],
    ["Erro: não consegui copiar — selecione o texto e copie manualmente.", "Error: could not copy — select the text and copy manually."],
    ["Erro: não consegui ler o arquivo.", "Error: could not read the file."],
    ["Excluir a rotina agendada “", "Delete the scheduled routine “"],
    ["Excluir rotina ", "Delete routine "],
    ["Marcar concluída e reagendar: ", "Mark complete and reschedule: "],
    ["Nenhum documento encontrado para “", "No document found for “"],
    ["Rotina agendada: ", "Routine scheduled: "],
    ["Voltar à versão anterior de ", "Go back to the previous version of "],
    ["” para a versão anterior importada?", "” to the previously imported version?"],
    ["… pode levar minutos; não feche o widget.", "… may take minutes; do not close the widget."],
    [" (rollback da versão anterior disponível).", " (rollback to the previous version available)."],
    ["backend da Myra não respondeu — verifique se ele está ligado", "Myra's backend did not respond — check that it is running"],
    ["indisponível: ", "unavailable: "], ["Erro: ", "Error: "],
    [" etapa(s) concluída(s)", " step(s) completed"],
    ["Não consegui ouvir (", "Could not hear ("],
    ["Remover rotina ", "Remove routine "], ["Você: ", "You: "],
    ["todo dia às ", "every day at "], ["sábado", "Saturday"], ["terça", "Tuesday"]
  ];

  function current() {
    try { return localStorage.getItem(KEY) === "en" ? "en" : "pt-BR"; }
    catch (_) { return "pt-BR"; }
  }
  function translateText(text) {
    if (current() !== "en" || !text) return text;
    var trimmed = text.trim();
    if (DICT[trimmed]) return text.replace(trimmed, DICT[trimmed]);
    var out = text;
    PHRASES.forEach(function (pair) { out = out.split(pair[0]).join(pair[1]); });
    return out;
  }

  var originals = new WeakMap();
  function isProtected(node) {
    var el = node.nodeType === 1 ? node : node.parentElement;
    return !!(el && el.closest && el.closest(".mascot, myra-orb, #particles, script, style, textarea, input"));
  }
  function translateNode(node) {
    if (isProtected(node)) return;
    if (node.nodeType === 3) {
      if (!originals.has(node)) originals.set(node, node.nodeValue);
      var original = originals.get(node);
      var next = current() === "en" ? translateText(original) : original;
      if (node.nodeValue !== next) node.nodeValue = next;
      return;
    }
    if (node.nodeType !== 1) return;
    ["title", "aria-label", "placeholder"].forEach(function (attr) {
      var value = node.getAttribute && node.getAttribute(attr);
      if (!value) return;
      var store = node.__myraI18nAttrs || (node.__myraI18nAttrs = {});
      if (!(attr in store)) store[attr] = value;
      var next = current() === "en" ? translateText(store[attr]) : store[attr];
      if (value !== next) node.setAttribute(attr, next);
    });
    node.childNodes.forEach(translateNode);
  }
  function apply() {
    document.documentElement.lang = current();
    if (document.body) translateNode(document.body);
    var btn = document.getElementById("btn-language");
    if (btn) btn.textContent = current() === "en" ? "English" : "Português (BR)";
    document.dispatchEvent(new CustomEvent("myra-language", { detail: { language: current() } }));
  }
  function setLanguage(lang, persistBackend) {
    var value = lang === "en" ? "en" : "pt-BR";
    try { localStorage.setItem(KEY, value); } catch (_) {}
    apply();
    if (persistBackend !== false && window.myraAuthFetch) {
      window.myraAuthFetch("/settings", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ language: value })
      }).catch(function () {});
    }
    return value;
  }

  window.MyraI18n = {
    current: current,
    setLanguage: setLanguage,
    toggle: function () { return setLanguage(current() === "en" ? "pt-BR" : "en"); },
    t: translateText,
    dict: DICT,
    greeting: function () {
      var name = "";
      try { name = localStorage.getItem("myra-user-name") || ""; } catch (_) {}
      if (current() === "en") return name ? "Hi, " + name + ". I'm listening." : "Hi. I'm listening.";
      return name ? "Oi, " + name + ". Estou ouvindo." : "Oi. Estou ouvindo.";
    }
  };

  if (window.addEventListener) window.addEventListener("storage", function (e) {
    if (e.key === KEY) apply();
  });
  document.addEventListener("DOMContentLoaded", function () {
    apply();
    var btn = document.getElementById("btn-language");
    if (btn) btn.addEventListener("click", function () { window.MyraI18n.toggle(); });
    if (window.MutationObserver && document.body) {
      var scheduled = false;
      new MutationObserver(function () {
        if (scheduled) return;
        scheduled = true;
        setTimeout(function () { scheduled = false; if (document.body) translateNode(document.body); }, 30);
      }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["placeholder", "title", "aria-label"] });
    }
  });
})();
