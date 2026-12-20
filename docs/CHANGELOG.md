# Changelog

## 0.26.52 — navegador sem extensão, fila sequencial, cartas de permissão e fallback por modelo

- Navegador sem extensão: a Myra usa o Chrome via CDP no perfil
  próprio persistente dela por padrão (login uma vez fica salvo só
  nesse perfil). Configurações → Navegador permite escolher o perfil
  pessoal do Chrome, com aviso honesto de que o Chrome pode recusar
  o controle no perfil principal; sem troca escondida de perfil.
- Fila sequencial real em todos os caminhos (chat, widget, voz,
  Telegram, remoto e imagem): uma mensagem de cada vez, a segunda
  espera e executa logo depois, sem erro de tarefa em execução e
  sem interromper a primeira.
- Cartas de permissão no chat e no widget quando a Myra precisa de
  acesso (tela, microfone, documentos, reunião, controle do PC,
  localização): permitir uma vez, permitir sempre revogável nas
  configurações, ou recusar.
- Fallback automático ligável/desligável por modelo nas
  configurações e na aba Modelos; desligado, ela nunca troca para
  outro modelo.
- Sem faixa "MYRA executando" no topo: o widget é o único a mostrar
  o estado.
- Backup da atualização ignora a pasta build-target sem apagá-la,
  para a atualização não travar em milhares de arquivos de build.

## 0.26.51 — widget sem M, só mascote, e atualização sem travar em temporário de teste

- Widget: removido o M/label de todos os estados; só o mascote
  representa a Myra no widget, como combinado.
- Atualizador ignora pastas temporárias de teste (pytest-*) sem
  permissão em vez de falhar a atualização inteira; erro vira
  mensagem simples.
- Ajustes de voz funcionam de verdade: cada controle guarda
  sozinho com confirmação do servidor, a amostra ouve no idioma
  e voz escolhidos, transcrição usa idioma/modelo guardados e o
  widget respeita voz/velocidade/estilo/tom guardados.

## 0.26.50 — relógio sem sobrepor, resposta longa, fila sequencial e atualização só por release oficial

- Compacto: relógio centrado sem sobrepor o estado (a pílula alarga
  conforme o estado; "Pronta" intocada) e, com música, capa e
  título sempre visíveis na estrutura aprovada 356x58.
- Resposta numa superfície só também no chat simples e em
  streaming: pedido na interface não expande o widget.
- Busca de música no expandido mantendo a estrutura completa:
  botão inteiro, resultados sem corte à direita, lista rolando
  por dentro.
- Resposta longa sem corte no limite: teto maior e continuação
  automática; sugestões só quando a Myra pergunta e lista
  escolhas curtas.
- Fila sequencial real: uma mensagem de cada vez, a segunda
  executa quando a primeira termina, sem falhar por concorrência.
- Atualização só para release oficial versionada maior que a
  instalada; commit, função ou pasta ainda sem release não gera
  aviso nem reparação. Mensagem simples, status uma vez só.
- Rolagem da resposta respeitada enquanto ela escreve, com
  botão para voltar ao fim.

## 0.26.49 — YouTube contido, resposta numa superfície, idioma do usuário e compacto travado

- YouTube só aparece na aba Música (ou onde o usuário abriu o
  clipe): trocar de aba esconde a página sem parar a música nem
  reiniciar; voltar mostra a mesma página.
- Widget com música e tarefa ao mesmo tempo sem cortar nem piscar:
  pintura idempotente e altura estável.
- Resposta numa superfície só: pediu na interface, responde na
  interface e o widget mostra só o estado; pediu no widget/voz,
  responde no widget. Aprovação continua sincronizada nos dois.
- A Myra responde na língua do usuário (detecção ampliada para
  espanhol, francês, alemão, italiano e várias outras, incluindo
  alfabetos não latinos); a interface continua PT/EN.
- Compacto com música travado na estrutura aprovada 356x58:
  vidro opaco mesmo sem capa, título pequeno e engrenagem discreta
  na curva, sem esticar nem sobrepor.
- Fallback por recusa sem classificador de pedido: se um modelo
  local recusar de forma genérica, tenta o próximo e avisa.

## 0.26.48 — widget inteiro, voz/aparelhos, desempenho e correções da auditoria

- Boas-vindas únicas na plataforma, logo oficial embutida e cartão
  centrado/responsivo; mascote reage à brincadeira sem deformar ou
  duplicar os olhos e sem boca.
- Resposta do widget uma vez só, sugestões/campo livre sem duplicar,
  idioma inteiro PT/EN, X discreto para voltar ao compacto, logo
  oficial na sidebar e conversa normal fora da Automação.
- Estrutura aprovada do widget restaurada nos estados compacto e
  completo opção 5, com e sem música; atualizador limpa versões e
  caches antigos silenciosamente após validar, sem tocar em dados.
- WhatsApp por voz com contatos guardados, desambiguação e
  confirmação, abrindo o link oficial para o usuário enviar; ponte
  de aparelhos com pareamento persistente, permissões, revogação,
  fila por polling e agente no outro aparelho.
- Resumo automático 1x/dia no horário configurado ou manual,
  imagem ComfyUI real quando há checkpoint, inglês de Agenda/GPS/
  Mídias, Testar de plugins com sondas reais e URL do Ollama
  configurada valendo no chat.
- Modelos respondem direto, sem moralizar temas legais/controversos;
  recusa indevida cai para outro modelo local com aviso.
- Desempenho: menos polling ocioso, scripts com defer, logo leve e
  blur com teto, sem remover funções.
## 0.26.47 — resumo ligado à Agenda + Google Calendar, plugins com deteção e engrenagem, sem corte

- Integra o bloco do PR #52 sobre a 0.26.46 (sem downgrade): o
  calendário do resumo diário é a Agenda interna (eventos,
  lembretes, reuniões) e há botão Conectar Google Calendar
  (OAuth da própria conta, só leitura, sincroniza sem duplicar;
  requer o app Google do projeto registado uma vez).
- Resumo diário 1x/dia ou manual, permissões com autosave e
  leitura de confirmação: ficam até o usuário desativar.
- Plugins: deteção automática do que já está na máquina
  (Docker/Obsidian/Ollama), estado real, Testar no cartão e
  engrenagem de configuração por plugin (chave/conta/pasta,
  permissões, remover), segredo nunca exibido.
- Widget expandido sem corte ao carregar/executar/responder;
  nome da música no compacto rola calmo sem cortar.

## 0.26.46 — selo/brilho que expiram, clipe compacto, fundo da capa, autoplay sem repetir

- Widget: selo "Concluído"/"Erro" na pílula compacta expira sozinho
  após 6s sem ação pendente (aprovação/resposta nunca expira); o
  brilho/cor de estado atrás do mascote apaga junto, com fade suave.
  Resposta e música intactas.
- Assistir clipe: controlos logo abaixo do vídeo, sem vão vazio;
  altura do widget segue o conteúdo.
- Fundo do widget segue as cores da capa que está a tocar, no
  compacto e no expandido, com transição suave; sem música volta
  ao tema normal.
- Reprodução automática sem repetições: o que já tocou na sessão
  fica fora das próximas escolhas; no fim da sequência entram
  relacionadas novas da faixa atual, sem voltar à lista inicial
  da pesquisa nem loop entre sugestões (widget e plataforma).

## 0.26.45 — pós-release: widget/plataforma funcionais, updater 100%, DeepSeek harness e logo fixa

- Widget: sem resumo diário; cabeçalho sempre completo (mascote com
  cores da capa, MYRA/estado, relógio, telefone, minimizar,
  engrenagem), incluindo voltar das configurações; cores/fundo/
  mascote aplicados e persistidos; sem setas nativas.
- Plataforma: resumo só a pedido; degradê contínuo em toda a vista;
  sem setas nativas; Biblioteca preto/branco; encoding pt-BR
  ("Não"); estados limpos após erro/timeout com tentar novamente;
  código ao vivo só codando de facto com conteúdo.
- Chat/tarefas: streaming real com timeout de inatividade (pedido de
  landing page já não morre aos 120s); ferramentas do harness
  DeepSeek reimplementadas: edit_file, glob_files, todo_write, poda
  do histórico e lembrete anti-repetição.
- Providers (PR #54): escopo execute, chave amarrada a provider+host,
  sem redirects que vazem a chave, planner com fallback local e
  divulgação de envio à nuvem, teste honesto.
- Updater: traz literalmente 100% do código alvo (manifest/hash, SHA
  fixo, apaga obsoletos, reparação na mesma versão, cache invalidada,
  verificação pós-atualização, rollback real), preservando só
  dados/config/segredos.
- Logo fixa do Gabriel sem bordas brancas em todo o lado; gerador de
  logotipo removido do repositório.

## 0.26.44 — auditoria Windows: widget, plataforma, GitHub, GPS e integrações

- Widget: boas-vindas/resumo sem sobreposição nem repetição, botões
  sempre visíveis, expandido segue o conteúdo, mascote expressivo,
  alvos de clique ≥32px, compacto sem cortes, Preferências legíveis.
- Plataforma: sidebar mobile só ícones, Agenda sem rodapé sobreposto,
  Code Studio com estado inicial, perfil do onboarding carregado,
  estados vazios úteis, EN/PT consistente, offline honesto com
  backoff, erro de idade visível no onboarding.
- Código ao vivo só aparece quando a Myra está a programar de facto;
  planear um projeto de software não dispara a barra.
- GitHub real: ligar conta com token pessoal guiado, ver utilizador e
  repositórios, testar/desconectar; projeto Git local separado.
  Gmail/Telegram guiados passo a passo; integrações mais fáceis.
- GPS: aba centrada no mapa OpenStreetMap, pesquisa com sugestões e
  auto-complete de endereços (Photon/OSM), rota desenhada, passo a
  passo, localização do aparelho, favoritos/recentes e estados
  honestos (sem trânsito ao vivo fingido). A Myra interage no mapa
  por pedido no chat/widget/voz: mostrar lugar, traçar/mudar rota,
  alternativas, zoom/centrar, favoritos, o que há perto, clima/obras,
  limpar e estado — a aba atualiza ao vivo.
- Testes: caminho do README funciona em venv limpo, isolamento de
  autenticação entre testes, ciclo autónomo recusa finalização sem
  evidência, volume do sistema sem crash.

## 0.26.43 — compacto música vidro desfocado e correções do widget

- Novo compacto com música em vidro desfocado: a capa da faixa vira o
  fundo colorido da pílula, mascote dançando com olhos visíveis, capa,
  título/artista, anterior/play/próxima, progresso fino embaixo,
  engrenagem discreta e menu por clique com buscar, clipe, esconder,
  encerrar e volume real do computador. Menor e sem perder funções.
- Sem música, o compacto continua simples: mascote, horário no centro,
  estado e engrenagem. Passar o mouse por cima não abre mais nada;
  avisos só aparecem quando algo acontece de verdade.
- Corrigido: resultados de música no widget expandido agora aparecem
  inteiros e clicáveis; trabalhando/pensando e cronômetro não ficam
  mais cortados nem sobrepostos no compacto, que alarga conforme o
  conteúdo; mensagens e o indicador de trabalho não ficam mais atrás
  da barra de prompt na plataforma.
- Cronômetro pedido por texto ou voz começa na hora, sem planejar:
  pausar, retomar, reiniciar e cancelar também diretos.
- Chamada de voz: falar enquanto a Myra fala interrompe e o novo
  pedido entra na fila sem ser descartado; pedir para abrir o Google
  (ou outro site) foca o navegador já aberto e abre a aba mesmo com
  outra tarefa em andamento.

## 0.26.42 — design vidro, widget relógio/timer/música, índice de modelos

- Índice por modelo local baixado na lista de modelos: nota geral
  transparente (metadados reais — parâmetros, quantização, tamanho,
  contexto reportado, visão detetada — mais o benchmark local guardado
  quando existir; sem dados, "sem dados", nunca número inventado),
  habilidades conversa/código/visão/ferramentas/contexto/velocidade/
  memória, forças e fraquezas em PT/EN e selo de recomendado por tarefa
  (geral, conversa, código, visão, ferramentas, contexto longo, rápido,
  pouca memória). Um modelo com menos contexto pode vencer em código.
- Fallback automático: se o modelo em uso não responder (erro, timeout
  ou resposta vazia) no chat, na leitura de imagem ou na voz, a Myra
  tenta o próximo modelo compatível e informa o utilizador da troca.
  Só geração de texto entra no fallback — nenhuma ação/ferramenta é
  repetida.

- Design aprovado aplicado: sidebar flutuante de vidro (expandida e
  recolhida, conteúdo recentrando), home centrada com título maior,
  abas redesenhadas no mesmo padrão, claro com degradê contínuo e logo
  oficial invertida (M preto em fundo branco); sem M genérico.
- Widget: compacto em pílula maior (mascote afastado da borda, horário
  no centro com opção de esconder, estado menor, engrenagem), expandido
  maior e legível sem espaço preto, cronômetro substituindo o horário
  nos dois modos (verde → amarelo/laranja/vermelho, pausar/reiniciar/
  encerrar discretos), atividade do navegador/manual refletida com
  cores, música pedida por texto/voz pesquisada e tocada no YouTube do
  widget, volume dentro da pílula sincronizado com o volume real do
  computador e telefone vermelho em chamada.
- Mascote sem boca, só olhos, com todas as expressões do quadro
  aprovado (ociosa/pronta, ouvindo, pensando, executando, aguardando
  aprovação, pausada, sucesso, erro, dormindo, dançando música e
  atenção) em claro/escuro, personalização de forma/olhos/cor/tamanho
  e reações/brincadeiras quando ocioso, sem quebrar o widget.
- Corrigido: boas-vindas com a lista real de mudanças visível e aceite
  de termos/boas-vindas persistido fora do código (só primeira vez,
  atualização ou termos mudados); updater reconstrói o frontend
  embutido (Tauri) e valida os assets antes de dizer aplicado, para a
  interface nova aparecer sem terminal.

- Agenda premium/planner com calendário histórico, Lembretes próprios,
  agendamentos, divisão Myra/utilizador, cidade manual e localização,
  Editar visível em tudo, convites de reunião do e-mail com link, criar
  reuniões/links e criar/editar/consultar por prompt, widget e voz;
  eventos percebidos na conversa são sugeridos para a Agenda.
- Resumo diário configurável: e-mails resumidos, trânsito da região,
  clima, agenda, tarefas e notícias, com opções ligáveis/desligáveis.
- GPS como skill própria (fora da Agenda): tempo saindo agora, rotas
  alternativas, trânsito típico/eventos/obras, clima no caminho,
  distâncias, hora de sair e planeamento, com limite honesto de
  trânsito ao vivo sem fonte paga.
- Aba Mídias e Documentos: tudo o que a Myra gerar acessível para
  abrir, baixar ou excluir. Navegador ao vivo visível durante tarefas.
- Voz Kokoro local mais humana, padrão masculino grave, prosódia e
  pausas naturais, estilo/tom configuráveis e barge-in real: falar
  enquanto ela fala para o áudio e transcreve a nova fala, com
  cancelamento de eco para não se autointerromper.
- Resultados de música do YouTube no widget com capa/título/artista e
  seleção direta; ação nova durante tarefa entra como steering sem
  bloquear; auditoria completa de UI/chat e segurança das novas
  implementações, sem Spotify/Deezer e sem terminais visíveis.

## 0.26.41 — sugestões de resposta + campo livre + auditoria

- Sugestões de resposta clicáveis na plataforma e no widget expandido,
  derivadas da última fala da Myra: opções explícitas, escolha entre
  alternativas, sim/não, aprovação, erro e próximo passo evidente.
  Sem pergunta nem próximo passo claro, nenhuma sugestão aparece.
  Clique envia; resposta incompleta (nome, idade) só preenche o campo.
- Campo de comentário livre sempre junto às sugestões (plataforma e widget
  expandido), placeholder PT/EN e envio pelo caminho real. Escrever não
  esconde os chips: clicar num chip com texto escrito combina sugestão +
  comentário para rever antes de enviar. Na pergunta pendente do widget o
  campo livre já existente é reutilizado, sem duplicar.
  PT/EN, acessível por teclado e leitor de ecrã.
- Auditoria pré-publicação (evitar versões seguidas): corrigida sintaxe
  JS quebrada em modal, bloqueio local, fluxo de instalação e
  boas-vindas (aspas no fallback da logo); versão sincronizada em
  README/changelog/roadmap/trilha/boas-vindas e testes sem versão
  hardcoded; callbacks/auth OAuth de música exigem escopo write;
  release notes e boas-vindas só com a secção da versão atual.

## 0.26.40 — release confiável, callbacks sem isenção de auth, só YouTube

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
- Identidade visual definitiva: fonte unica oficial versionada
  (assets/brand/, imagem enviada por Gabriel + manifesto/hash);
  gerador central deriva PNG/ICO/ICNS/favicon/logo so dela, sem
  redesenho; build/update/instalador/CI falham claro se a fonte
  estiver ausente ou o hash divergir — nunca placeholder, Tauri,
  Python ou identidade antiga. Mascote continua no widget.
- Atualização automática (toggle nas Configurações > Geral e no
  rodapé): ligada verifica, baixa, aplica e reinicia sozinha
  preservando dados/configurações/alterações locais, com
  rollback; desligada só avisa. Escolha persistida.

## 0.26.37 — Termos primeiro, perfil, login local, player e separação

- Primeiro acesso: idioma mínimo, termos na frente de tudo com
  propriedade intelectual de GABRIEL ENRIQUE S.C. em destaque,
  consentimentos obrigatórios/opcionais separados em PT-BR/EN,
  setup com nome e idade obrigatórios, login local opcional e só
  então boas-vindas/plataforma. Novo aceite quando termos mudam.
- Myra chama o usuário pelo nome definido; idade guardada só
  localmente, editável/apagável, usada para relevância e
  adequação de conteúdo.
- Login local PIN/senha, logout/bloqueio, biometria opcional do
  sistema quando disponível.
- Widget: clipe YouTube pequeno abaixo do player sem reiniciar,
  ocultar/mostrar player óbvio, encerrar separado, fontes e
  ações sem sobreposição nos modos compacto e expandido.
- Sem aba Atividades: pedidos/aprovações no widget expandido e
  histórico/execuções completo em Automação, com redirecionamento
  interno do caminho antigo.
- Separação rigorosa: vida diária, personalidade, aprendizagem,
  aparência e comportamento do mascote só nas configurações do
  widget; Desktop só plataforma, com atalho para o widget.

## 0.26.36 — Música, volume, clipe, layout e boas-vindas

- Título/artista no miniplayer rola devagar (~5px/s), com pausa no
  início e no fim, sem reiniciar a cada sincronização.
- Volume: fonte única é o volume real do sistema; o player fica em
  100% sem mute (aplicar nos dois atenuava o som duas vezes e podia
  zerar). Leitura do Windows com erro não vira zero; sincroniza a
  cada 1,5s nos dois sentidos.
- Clipe do YouTube aparece pequeno abaixo do player e fica aberto
  até minimizar, fechar ou encerrar a música — sem aparecer/sumir
  sozinho e sem reiniciar a faixa.
- Layout do widget sem sobreposição: extras no fluxo, em telas
  estreitas volume e capa somem antes de cortar qualquer controle.
- Esconder player no compacto corrigido: o clique no olho caía no
  desenho (SVG) e se perdia, e a janela não encolhia — ficava a
  pílula larga vazia. Agora fica só o mascote, música tocando.
- Ícones do player trocados por conjunto SVG premium consistente
  (anterior, play/pausa, próxima, busca, clipe, olho, volume/mudo,
  minimizar, encerrar) no widget e na plataforma, sem emoji.
- Extras do widget descobrível: botão de grade visível no widget,
  seção Extras nas configurações do widget e item Extras no menu
  de botão direito do mascote (no compacto a janela expande antes,
  o menu nascia fora da janela 56x56 e sumia).
- Arrastar arquivo, imagem, texto ou link para o mascote corrigido:
  o Tauri interceptava o drop e o widget nunca recebia; agora o
  drop HTML5 funciona, com ações ler/resumir/guardar/abrir link.
- Configurações locais do widget sobrevivem à atualização: tema,
  compacto, fundo, música, idioma e demais preferências são
  espelhadas na pasta de dados (que o updater não toca), com
  migração automática do que já existia e restauração ao abrir.
- Atualização pela release: o canal automático agora consulta a
  release oficial, baixa o pacote, verifica, substitui o programa
  (restos da versão antiga saem) e preserva dados, configurações
  locais, workspace, logs e ambiente — com backup e rollback.
- Boas-vindas redesenhado na plataforma grande: hero com logo e
  versão, cards Novidades/Corrigido/Implementado, rodapé fixo,
  responsivo e legível no claro e no escuro.

## 0.26.35 — Botão de atualização ponta a ponta

- Causa do "não foi possível atualizar (revertido)": ícones gerados/
  Cargo.lock sujavam arquivos rastreados e o updater abortava. Agora
  preserva alterações locais em stash nomeado + patch e aplica.
- Divergiu/sem git: cai para o zip oficial com backup/rollback.
- Erro mostra o motivo real e botão "Tentar de novo" sempre ativo;
  timeout e confirmação pelo status se o backend reiniciar no meio.
- 8 extras: segurar para falar, retorno de ausência, modo reunião,
  clipboard inteligente (opt-in, desligar apaga), dormir/resumo do
  dia, reagir ao contexto, personalidade e posição por tela.
- Aprendizagem de comportamento diário com consentimento visível,
  corrigir/esquecer por item, no widget e na plataforma.
- Ícone Python na barra de tarefas: scripts não recopiam mais o
  pythonw por cima do ícone oficial embutido no MyraBackend.exe.

## 0.26.34 — Compacto só mascote, balão, histórico e cards sincronizados

- Compacto sem player: só o mascote (corpo mostra o estado); hover
  abre balão temporário com estado real + engrenagem, sair fecha.
- Expandido: histórico de pedidos recentes, clicar repete, limpar.
- Cards de aprovação/pergunta sincronizados widget expandido e
  plataforma: responder em qualquer um some dos dois.

## 0.26.33 — Esconder player no compacto e encerrar música

- Compacto: opção Player no compacto (sempre / só tocando / nunca —
  só mascote+engrenagem) nas configurações do widget e botão de olho
  riscado no miniplayer; janela encolhe de verdade ao esconder.
- Encerrar música no widget e na plataforma: player some até tocar
  outra; clipe pequeno abaixo dos controles, sem reiniciar.

## 0.26.32 — Resposta real no widget, janela pelo conteúdo

- Widget mostra a resposta real da plataforma (não "Resposta enviada
  na plataforma") e a janela encolhe pela altura do conteúdo.

## 0.26.31 — Update detecta e link do YouTube

- Update: comparação de versão dinâmica, fonte reserva da versão
  remota e diagnóstico (repo/branch/canal/versão embutida).
- Link do YouTube: watch, youtu.be, shorts, live, embed, Music e
  playlist, com erro claro quando não é vídeo/playlist.

## 0.26.30 — Modal destravado, versão no widget, boas-vindas da release

- Modal confirmar/cancelar clicável: overlay com pointer-events e
  z-index acima de tudo (antes os cliques atravessavam e travava).
- Versão identificável no widget (Extras · MYRA vX e título).
- Popup grande de boas-vindas na plataforma na primeira vez e a cada
  atualização, com Novidades / Corrigido / Implementado da versão.

## 0.26.29 — Marquee calmo

- Título/artista rolam bem mais devagar (15px/s, proporcional ao
  comprimento, mínimo 11s) com pausa de 20% no início e no fim.

## 0.26.28 — 10 extras do widget

- Logo nunca volta a Python: AppUserModelID próprio no app e nos
  atalhos, ícone oficial embutido no MyraBackend.exe, updater
  regenera ícones/repara atalhos e refresca o cache do Explorer.
- Catálogo de plugins expandido: 25 reais/grátis/sem chave em 16
  categorias (clima, câmbio, feriados, notícias, livros, CEP,
  terremotos, ISS, cripto, receitas, tradutor, QR) com instalar,
  remover e testar.
- Fundo do widget personalizável: preto/branco/cor/gradiente/vidro
  com blur/textura/imagem, opacidade, contraste automático e prévia.
- Drop em toda a ilha, captura de área (arrastar no mini-mapa), atalho
  global Ctrl+Shift+M / Ctrl+Shift+Espaço, letra da faixa (LRCLIB),
  timer/lembrete, não perturbe, pomodoro 25/5, menu direito com
  Extras, download com progresso real e encostar na borda (metade
  escondido, hover revela).

## 0.26.27 — Marquee no miniplayer

- Volume real do sistema Windows (Core Audio) e Mac (osascript),
  sincronizado nos dois sentidos com mute no widget e na plataforma.
- Título/artista longos rolam suaves em loop no miniplayer (só quando
  não cabem), pausam ao passar o mouse e respeitam reduced motion.

## 0.26.26 — Clipe grande, player não some, update sem HTTPError, imagem lida

- Clipe expande grande (até 1100px/72vh) acima dos botões; faixa nova
  nunca nasce minimizada/escondida.
- Fim da música (YouTube/Deezer): player e faixa continuam visíveis
  com ▶ para ouvir de novo, sem precisar reativar o widget.
- Update não usa mais a API pública do GitHub (limite de 60 req/h
  devolvia HTTPError 403): versão pelo raw, SHA por git ls-remote,
  zip pelo codeload e fetch com fallback de remote.
- Imagem anexada é lida de verdade: roteia para modelo de visão
  instalado (llava/qwen2.5vl/…); sem modelo de visão, avisa honesto.
  Modelo de embedding selecionado nunca quebra chat/visão.
- Home mais calma: menos ruído lateral e composer centrado.
- Remover plugin instalado: botão no catálogo e na lista, modal de
  confirmação com opção de apagar ou manter dados, progresso real.
- Conversa direta ("Oi") sem plano/passos: widget não abre janela de
  execução enorme; resposta compacta com altura pelo conteúdo.

## 0.26.25 — Mascote no miniplayer, página principal limpa, modelo de chat válido

- Miniplayer compacto: à esquerda fica o mascote real dançando (fallback
  também é mascote com olhos, nunca a logo M) e a capa é sempre a da
  faixa; sem capa real o espaço some, sem logo como capa falsa.
- Página principal: uma marca só (sidebar), sem M empilhado no centro
  nem avatar repetido, hierarquia calma, sugestões discretas e cards
  sem corte pelo composer em janela baixa/estreita.
- Modelos de embedding (ex.: nomic-embed-text) são classificados como
  memória: saem dos seletores de conversa, aparecem marcados na lista
  e, se estavam selecionados, a Myra troca sozinha por um modelo de
  chat válido.

## 0.26.24 — Miniplayer compacto premium

- Pílula compacta redesenhada e equilibrada (440x56 lógicos, escala DPI): mascote dançando, capa da faixa (miniatura oficial do YouTube quando a fonte não manda capa; sem capa, o espaço some), título e artista truncados em duas linhas, anterior/play/próxima, volume e engrenagem à direita — sem espaço vazio, sem "X...", sem controles escondidos por regras antigas.
- Sincronização plataforma→widget agora preserva a capa da faixa.
- Botão **Assistir clipe** expande o vídeo do YouTube sem reiniciar (mesmo iframe, só muda de tamanho; se o vídeo vive na plataforma, ela expande o dela) e **Minimizar** volta ao miniplayer com a música continuando.
- Conversa simples no widget responde direto pelo modelo, sem exigir ferramenta; pedido de ação sem ferramenta executada encerra como falha honesta, nunca como concluído, com mensagens acentuadas.
- Responsividade real: sidebar recolhe para ícones, topo esconde o dispensável, grades viram 1 coluna em janela estreita e a pílula do widget encolhe sem cortar em DPI alto/tela pequena.

## 0.26.23 — Barra de prompt nova, modelos reconhecidos, update honesto, topo premium

- Barra de prompt remontada: saem os modos manuais (Geral, Programador,
  Navegador, Pesquisador, Visual, Computador), o botão Tarefa/Auto e o
  "Tools" em inglês. A Myra escolhe a ferramenta sozinha; pedido de ação
  vira tarefa automática com andamento na barra e em Atividades.
  Fica: **+** anexar, **Ferramentas** (plugins instalados com
  ligar/desligar por conversa + imagem/editar/gerar/melhorar prompt/
  ditado/skills), modelo discreto com atualizar, telefone e enviar.
- Modelos: `OLLAMA_HOST` sem esquema ou `0.0.0.0` é normalizado (era uma
  causa de "nenhum modelo"); modelos baixados são listados pelos
  manifests locais mesmo com o Ollama parado; seletores do topo, da
  barra e das configurações sincronizados, com nomes, selecionar +
  testar e atualização manual/automática sem apagar a lista em erro.
- Atualização: canal automático compara release **e** branch `main`
  (release antiga não esconde versão nova; sem downgrade), consulta sem
  cache e, sem backend, compara a versão remota direto no GitHub com
  erro honesto. Aplicar continua dentro da plataforma, com rollback;
  instalação sem `.git` aplica o zip da branch.
- Topo/sidebar: uma marca só (logo + MYRA + Inteligência local), sem
  "01", sem MYRA duplicado no topo, recolher discreto, botão Nova
  conversa leve e título da janela sempre **MYRA** (nunca Python).
- Rota `GET /plugins` criada (a interface já a chamava).

## 0.26.22 — Backend venv, logo real, miniplayer sem corte, mascote dança

- Backend descobre `venv` e `.venv` (Windows/Mac/Linux); sem nenhum,
  o atualizador cria o ambiente sozinho (auto-reparo). O widget abre
  mesmo com o backend ainda recuperando (thread separada).
- Guia de desenvolvedor (dashboard/Client ID/App ID/segredo) removido
  por completo da interface comum: só Conectar → login da própria
  conta → autorizar → usar. Client ID do projeto fica em
  `config/oauth_apps.json`/ambiente do proprietário.
- Logo real do Gabriel (M de fita dobrada prateado, quadrado preto
  arredondado) na interface e regenerada por código nos ícones do
  executável/instalador/atalhos/barra de tarefas — sem M genérico.
- Miniplayer minimizado premium sem cortes: janela nativa sincronizada
  392×52 lógicos (escala DPI do Tauri; antes o nativo pedia 152px e
  cortava à direita), capa, faixa truncada, anterior/play/próxima,
  volume, engrenagem e mascote dentro da pílula.
- Expandido: mascote+MYRA à esquerda; telefone, minimizar e
  engrenagem alinhados à direita, sem vazio sobrando.
- Mascote dança/balança no ritmo com música tocando e Myra ociosa;
  pausar para; trabalhando, a expressão de trabalho tem prioridade;
  respeita reduzir movimento.

## 0.26.21 — Sem OpenWebUI; ícone oficial persistente

- OpenWebUI desvinculado por completo: sem Docker/container na
  inicialização, sem `OPENWEBUI_API_KEY`, sem CORS/portas dele, sem
  `clients/webui-custom/` nem wrappers `tools/` (removidos do repo;
  histórico antigo permanece no Git como registro).
- Funções migradas para a interface própria: conversas sincronizam
  para `myra_conversations.json` local e as ferramentas de listar/
  apagar/renomear conversas operam nela; memória de chat migrada
  por cópia para `myra_chat_memory.json`, sem apagar o arquivo
  antigo nem dados do usuário. Volume/container antigo, se existir,
  não é tocado.
- Ícone não volta a ser Python/genérico ao atualizar: ícones
  oficiais gerados sempre antes de decidir recompilar, rebuild se
  ícones mudarem, atalhos reparados + cache refrescado no update, e
  backend sobe como `MyraBackend.exe` (identidade MYRA, sem janela
  nem ícone Python na barra de tarefas).

## 0.26.20 — Login Spotify/Deezer sem app de desenvolvedor para o usuário

- Usuário comum só clica em Conectar, entra com a própria conta,
  autoriza e usa. Nada de criar app, chaves ou configuração.
- O app de desenvolvedor é do projeto Myra, configurado uma única
  vez pelo proprietário: Spotify com Client ID público em
  `config/oauth_apps.json` + PKCE sem segredo e retorno local
  `http://127.0.0.1:8000/music/spotify/callback`; Deezer com App ID
  do projeto e segredo só no computador do proprietário/ambiente,
  nunca no código distribuído.
- Sem essa configuração única, o estado é honesto ("Aguardando
  ativação") e a mensagem diz que o usuário não precisa fazer nada.
  Guia de desenvolvedor ficou recolhido em "Sou o proprietário".
- Spotify em modo de desenvolvimento só aceita contas liberadas
  pelo proprietário (allowlist/quota); abrir a todos exige quota
  estendida aprovada pelo Spotify. Nenhuma credencial foi inventada
  ou partilhada: falta o proprietário registar o app da Myra e
  preencher o Client ID uma vez.

## 0.26.19 — Widget estável, miniplayer, modal Myra, modelos e ícone

- Widget nunca fecha sozinho: minimizar a plataforma, X, Alt+F4, foco
  e timeout não ocultam; só o toggle da interface oculta/ativa.
  Sem X no widget; OK da resposta volta ao compacto.
- Miniplayer compacto 308x44: mascote, engrenagem, faixa, anterior,
  play/pause, próxima e volume para Spotify/Deezer/YouTube; embed
  oficial continua tocando oculto e restaurar não reinicia a faixa.
- Todos os alert/confirm/prompt nativos viraram modal Myra premium
  PT/EN; instalar plugin mostra permissões em linguagem simples,
  progresso, resultado e como corrigir.
- Modelos locais reconhecidos automaticamente: Ollama (inicia o
  serviço se instalado), LM Studio e arquivos GGUF; seleção com
  teste real e atualização periódica após download.
- Ícone oficial M prateado/preto gerado localmente em todos os
  tamanhos (PNG/ICO/ICNS) antes de compilar — executável, instalador,
  atalhos e barra de tarefas sem a identidade antiga colorida.
- Rodapé sempre MYRA vX.Y.Z + verificar atualização, todas as abas.

## 0.26.18 — Página de resposta do widget redesenhada

- Concluído/Erro premium preto/branco com logo: estado em pílula no
  topo, resposta como superfície legível, Copiar/Repetir com ícones
  SVG e confirmação primária (Entendido), claro/escuro e PT/EN.
- Altura da janela pelo conteúdo da resposta (210–340px), sem
  janela grande vazia; texto longo rola dentro do balão.
- Mascote e modo compacto intocados.

## 0.26.17 — Pílula do widget vazia/cortada corrigida

- Ilha sempre opaca (variáveis padrão + tema "darker" tratado),
  ancorada no canto sem margin:auto, view ativa absoluta dentro da
  ilha (conteúdo nunca empilha/vaza para baixo da borda), sem zoom
  de TV na pílula e opacidade com piso de 85% (nunca só contorno).
- Compacto: mascote + engrenagem sempre visíveis; completo com
  conteúdo dentro da ilha opaca, claro e escuro.
- Resize sem pedido atrasado com modo antigo e com autocorreção:
  se a janela não ficar do tamanho da ilha, pede de novo.

## 0.26.16 — Versão no rodapé e verificar atualização

- Rodapé da plataforma e das configurações do widget mostram a versão
  do app (fonte única: backend `tasks/version.py`) e o botão
  **Verificar atualização**, com estados reais (verificando, versão
  mais recente, nova versão X disponível, erro simples) em PT/EN,
  legível no claro e no escuro.
- **Atualizar agora** aparece só quando há atualização: confirmação,
  progresso e rollback do updater existente (release ou branch main),
  preservando dados/configurações, sem duplicar o app.
- Canal branch agora lê a versão declarada na branch para mostrar
  "nova versão X" mesmo sem release publicada.

## 0.26.15 — Logo oficial, widget visível e conectar Spotify/Deezer

- Logo oficial (M prateado sobre preto) na sidebar, topo, avatar e
  boas-vindas; removida a marca genérica.
- Widget abre junto com o Desktop mesmo com estado oculto antigo e é
  trazido para dentro da tela; orb com fallback da logo oficial.
- Cartões grandes Conectar Spotify/Deezer logo abaixo das abas de
  Música, acima da busca, visíveis sem scroll.

## 0.26.14 — Inicialização, atalhos e ciclo de vida do Widget

- Fechar o MYRA Desktop (X) fecha o widget junto e sai por completo,
  sem processo órfão; minimizar recolhe o widget, restaurar traz de volta.
- Instância única: abrir repetidamente traz a janela existente à frente.
- Backend automático em segundo plano sem terminal e sem duplicar;
  encerrado ao sair só se foi esta instância que o iniciou.
- Atalhos Desktop/Menu Iniciar directos ao executável GUI com ícone
  oficial (nada de .bat/PowerShell); script
  `scripts/reparar-atalhos-windows.ps1` corrige atalhos existentes,
  incluindo barra de tarefas, sem duplicar instalação.
- Roteiro dos 10 testes reais Windows em docs/WINDOWS-LIFECYCLE-TESTS.md.

## Mesmo aplicativo MYRA Desktop (sem duplicar programa)

- A plataforma integrada evolui o MYRA Desktop já instalado
  (0.26.12): mesmo produto/identificador Tauri, mesmos dados e
  configurações; versão alinhada para 0.26.13 para o updater
  atualizar o instalado sem criar programa/executável duplicado.
- Botão "Widget" rotulado e visível no topo da plataforma.

## Correções urgentes da plataforma (401, modelos, navegação, ligação)

- **401 corrigido**: token local vazio/falho não fica mais cacheado;
  em HTTP 401 a plataforma relê o token nativo e repete uma vez.
  Caminho do token no macOS alinhado ao backend.
- **Modelos**: Ollama desligado não derruba mais `/models/local`
  (era HTTP 500); estado honesto vazio com orientação. Selecionar
  modelo salva/aplica automaticamente — botão "Salvar modelo" removido.
- **Navegação simplificada sem perder funções**: Code Studio +
  Pré-visualização na mesma aba (preview lado a lado/expansível);
  Multiagentes virou seção da aba Automação; logo M no topo e sidebar.
- **Música simples**: busca única grande sem link, abas
  Spotify/Deezer/YouTube claras, fonte predominante salva.
- **Ligação com feedback imediato**: telefone mostra "Ouvindo… fale
  agora" na hora (plataforma e widget), erro de microfone em
  linguagem simples. Widget/mascote sem alteração visual.

## Widget automático, interface premium, PT/EN e confiabilidade

- **Ciclo plataforma/widget no Tauri**: abrir a plataforma mostra o
  widget (autostart padrão ligado, `settings.json`/`MYRA_WIDGET`);
  fechar a plataforma recolhe para o widget sem matar processo/backend;
  botão ↗ no widget reabre a plataforma e restaura o widget conforme
  autostart — estado oculto antigo não prende mais. Toggle do topo
  continua valendo na sessão.
- **PT/EN sincronizado**: botão visível no topo da plataforma e nas
  configurações do widget, troca imediata nas duas janelas (storage +
  backend `/settings`), hero/nav/cards/placeholder traduzidos.
- **Polish premium preto/branco**: foco visível, contraste, sidebar
  recolhível, topo limpo (modelo/telefone/idioma/widget), chat legível,
  estados e microinterações discretas, reduced-motion, celular e TV.
- **Confiabilidade**: roteamento reconhece widget/idioma/Code Studio/
  Multiagentes/música/plugins/PDF/diagnóstico como ações reais (nunca
  negar função existente); erro em linguagem simples com retry
  (`/reliability/plain-error`), modo leve p/ PC fraco e checagem de
  usuário novo sem segredos (`tasks/reliability.py`).
- **Modularização/evals/release**: rotas identidade/update extraídas
  (`tasks/routes_identity.py`, paridade), FastAPI lifespan moderno,
  evals 20 tarefas com assert de passos/`nao_contem`/timeout/smoke,
  updater sem downgrade (semver) e instaladores derivando a versão de
  `tasks/version.py`; manifest sem artefatos falha.

## Plataforma MYRA Desktop integrada

- Plataforma e widget no mesmo app Tauri (janelas desktop, widget
  320×144 e overlay), identidade preto/branco, responsivo e PT/EN.
- Biblioteca corrigida: token local injetado nas chamadas (antes 401
  "indisponível"), catálogo real com permissões e instalação um clique.
- Novas abas Multiagentes e Música (Spotify/Deezer/YouTube separados,
  fonte predominante salva), código ao vivo na conversa, botão no topo
  para ocultar/ativar o widget e chamada só com ícone de telefone.
- Anti-fake: rotas antigas implementadas de verdade ou erro honesto
  (ComfyUI/Piper/Ollama ausentes), sem alegação de DPAPI/Docker falso.

Este arquivo segue o formato [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Datas em ISO 8601. O histórico abaixo resume mudanças identificáveis nos commits recentes do repositório; não pretende substituir o histórico Git completo.

## Player por busca, mascote que salva, botão telefone

- **Player sem pedir link**: busca por nome/artista com resultados
  clicáveis (capa/título/artista/duração), abas Spotify | Deezer |
  YouTube com estado conectado honesto, fonte predominante
  configurável nas configurações do widget e persistida, fallback
  claro se desconectada; link só como opção avançada. YouTube toca
  no embed oficial; Deezer preview oficial; Spotify OAuth do usuário.
- **Mascote salva de verdade**: prévia sem gravar definitivo, Salvar
  grava backend (`/widget/preferences`) + local, aplica já no widget
  compacto/completo, relê ao reabrir, fechar sem salvar reverte,
  feedback salvo/erro.
- **Chamada só ícone telefone** no widget, sem texto "Hey Myra"
  visível (aria-label/tooltip acessíveis), estados por classe/aria.
- **Anti-fake**: auditoria widget/backend sem mock/TODO em produção;
  88 botões com id, todos com handler; plataforma MYRA Desktop
  pendente de integração (ver PLATAFORMA-MYRA-DESKTOP.md).

## Widget: aparência sem quebrar, mascote natural e maior; plataforma

- **Quebra ao alterar aparência corrigida** (1.344 combinações medidas
  headless: formas × tamanhos × temas × cores × modos): ilha e janela
  nativa redimensionam juntas e na hora (sem transição de tamanho nem
  atraso de 320ms), cor do mascote/olhos ganha contraste mínimo contra
  a ilha (nunca some), miniplayer não estoura o completo.
- **Mascote natural e um pouco maior**: removido o seletor manual de
  expressão padrão; a expressão segue sempre o estado real (ociosa,
  ouvindo, pensando, executando, aguardando aprovação, pausada,
  sucesso, erro, dormindo), com transições suaves e olhos no cursor.
  Tamanho padrão 24→30px (teto 36px no compacto), sem overflow.
- **Plataforma "MYRA Desktop"**: fonte ausente deste repositório —
  não foi atualizada; estado honesto, contrato backend e diagnóstico
  em `docs/PLATAFORMA-MYRA-DESKTOP.md`.

## PDF binário, documentos ricos, pausar/cancelar e modularização

- **PDF binário local** (`gerar_documento_pdf`, `POST /documents/generate`
  com `formato=pdf`): PDF A4 paginado só com a biblioteca padrão, texto
  pt-BR, tabelas e imagens locais (JPEG/PNG) confinadas ao workspace,
  com preview HTML/Markdown na conversa. Documentos DOCX e preview
  também ganham tabelas/imagens; PPTX recusa explicitamente
  tabela/imagem em vez de ignorar em silêncio.
- **Planejador pausar/cancelar reais**: `pause` guarda checkpoint e é
  retomável sem repetir passo verificado; `cancel` é terminal e não
  executa mais passos. Botões no painel Plataforma > Objetivos e mesmo
  controle por chat/Hey Myra/Telegram (`planner_control`) e widget
  (`POST /planner`). Configurações Widget/Plataforma separadas e
  compacto/completo com fundo opaco sem regressão.
- **Modularização**: rotas de e-mail extraídas de `agent.py`
  (5099→4768 linhas) para `tasks/routes_email.py`, com paridade de
  rotas/modelos e credenciais injetadas sem exposição.
- **Evals**: 16 tarefas de referência (PDF local, pausar, cancelar).

## Documentos Office binários, painel do planejador e modularização

- **PPTX/XLSX/DOCX reais** (`tasks/local_documents.py`, `POST /documents/generate`
  com `formato=pptx|xlsx|docx`): OOXML montado só com a biblioteca padrão
  (zip+xml), sem dependência nova nem rede, com preview HTML na conversa,
  confinamento e sem sobrescrever arquivo alheio. Validado em LibreOffice
  e leitores OOXML; PowerPoint/Excel/Word reais pendentes. Sem PDF binário.
- **Painel do planejador ao vivo** em Plataforma > Objetivos: passos,
  checkpoints e evidência reais, orientar/interromper durante a execução,
  aprovar só com id real, polling do estado sem animação falsa; erro do
  planejador devolve erro claro em vez de 500. Configurações Widget e
  Plataforma continuam separadas; compacto/completo sem regressão.
- **Modularização**: plugins/conectores/monitores/Ollama extraídos de
  `agent.py` (5300→5099 linhas) para `tasks/routes_plugins.py`, paridade
  e gates contra rota duplicada/router órfão.
- **Qualidade/update**: evals validam dataset e isolam falha por tarefa;
  updater corrige zip-slip por prefixo irmão, recusa update com alterações
  locais rastreadas em vez de arriscar apagá-las no rollback e usa pasta
  de backup única.

## Correção widget compacto/completo + abertura automática

- Bug da foto do Gabriel corrigido: completo 320x144 com fundo da ilha
  opaco preto/branco (transparência só fora da ilha), miniplayer dentro
  do layout sem overflow; compacto 84x44 só mascote + engrenagem;
  tocando no compacto, 152x44 com pause/próxima dentro da pílula.
- Widget abre automaticamente ao iniciar a Myra (padrão); opção nas
  Configurações para desligar e botão Ocultar widget sem fechar o
  backend (`set_widget_visible`, preferência persistida).
- Correção de sintaxe Rust `replace('\'', "''")` incorporada (a main
  tinha forma inválida); Cargo.lock sincronizado em 0.2.0.
- Fontes Michroma/Sora embutidas em base64 (`src/fonts-embedded.css`),
  sem 404 nem dependência de binários fora do GitHub.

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
- `scripts/abrir_tudo.ps1` e `start.ps1` passam a usar esse fluxo (`-SemPull`).
- Export/reset de dados passa a incluir `goals/learning/proactive.sqlite3`, `home_assistant.json` e `context_consent.json`.

### Objetivos, aprendizado, multiagentes, casa, contexto e suporte
- **Objetivos de longo prazo** (`tasks/goals.py`, rotas `/goals*`, painel Objetivos no widget): objetivos persistentes multi-dia com critérios de sucesso, checkpoints com evidência e próximo passo, bloqueios, pausa/retomada/cancelamento, relatórios pt-BR/en e conclusão só com evidência.
- **Aprendizado com consentimento** (`tasks/learning.py`, rotas `/learning*`, `/skills*`): desligado por padrão; aprender exige opt-in, conflitos ficam pendentes de confirmação, esquecer/explicar fonte; skills criadas/validadas/testadas em modo seco sem executar nada.
- **Multiagentes locais** (`tasks/multiagent.py`, `/multiagent/plans*`): papéis pesquisa/código/desktop/revisão, dependências, timeline única, pausar/continuar/cancelar; sem executor registado, estado honesto `aguardando_executor`.
- **Monitoramento proativo com limites** (`tasks/proactive.py`, `/proactive/*`): intervalo mínimo 60s, teto diário de notificações, pausa global, só avisa em mudança.
- **Home Assistant** (`tasks/home_assistant.py`, `/home-assistant/*`): instância/token do próprio utilizador (local 0600, nunca devolvido), desconectado honesto, fechaduras/alarmes exigem confirmação.
- **Contexto com permissão** (`tasks/context_sources.py`, `/context/*`): tela/reunião/documentos/microfone só com permissão ativa expirável (máx. 24h).
- **Suporte GitHub** (`tasks/support.py`, `/support/diagnostic`, modelos de issue): diagnóstico local sem segredos para rever; nada enviado automaticamente.
- Evals: corrigido erro de indentação pré-existente em `evals/run_evals.py`; novas tarefas de referência (objetivo longo, consentimento, multiagentes). Suíte: **1248 passed, 15 skipped, 60 xfailed, 0 failed**.

### Trilha completa única, README profissional e bibliotecas/licenças
- Novo `docs/MYRA-COMPLETE-TRAIL.md`: roadmap único e canónico (objetivo, capacidades reais com estado funciona-testado/validar-na-máquina/planeado, arquitetura, segurança/permissões, interfaces, plugins/conectores, instalação/atualização sem licença Apple, suporte via GitHub sem custo, fases futuras e concluídos com evidência). `docs/ROADMAP.md` passa a ser só um ponteiro para a trilha (histórico no Git), sem duplicação divergente.
- README reescrito em pt-BR: identidade preto/branco com a logo, instalação Windows/macOS/Linux, primeira execução, Hey Myra, plugins um-clique, Telegram do próprio utilizador, widget/mascote, segurança, termos/boas-vindas, versão/atualização com rollback e suporte via GitHub — sem promessas não validadas nem dados pessoais.
- Novo `docs/LIBRARIES.md`: inventário de dependências e licenças (requirements por grupo, Rust/Tauri, open-mascot MIT, fontes Michroma/Sora OFL 1.1), com alertas copyleft (Ultralytics AGPL-3.0, PyGetWindow GPL-3.0) antes de distribuir.

### Telegram por usuário, plugins um-clique, execução ao vivo e identidade P&B
- Boas-vindas em pop-up na primeira vez e a cada atualização (versão e funções do registro real, pt-BR/en; fechar não repete até a próxima), com Termos de Uso e Consentimento completos em linguagem simples (uso local, privacidade, permissões, automação/aprovações, conectores, plugins/licenças, modelos, limites sem garantia, atualização/rollback, exportar/apagar), aceite registrado por versão e novo aceite se os termos mudarem.
- Telegram por usuário: assistente guiado em Conectores (criar o próprio bot no @BotFather, colar o token — guardado só na pasta local, 0600, nunca no repo nem devolvido pela API —, código de pareamento de uso único para só a conta do dono entrar na allowlist, teste de conexão e revogar/trocar token). Terceiros são ignorados por padrão.
- Plugins para leigo: um clique detecta, baixa e configura dependências (pacotes Python, Ollama + modelo, Docker, ffmpeg, pasta de notas), guia em linguagem simples quando precisa da conta do usuário (Instagram/Home Assistant), testa de verdade e só marca pronto quando funciona; falha mostra erro claro, corrigir/tentar de novo e rollback. Catálogo ganha transcrição do YouTube, autopostagem no Instagram (API oficial), vídeo/foto e monitores de preço/voo.
- Widget/execução reestruturados: fonte única de eventos no backend (tasks/execution.py) com fases reais, origem (chat/Telegram/voz/widget/remoto/rotina), timestamps, várias tarefas, SSE com replay e reconciliação por polling; o widget nunca finaliza sozinho e a barra só chega a 100% em conclusão real. Controles reais no widget: aprovar/recusar, pausar, continuar, parar/cancelar, responder pendente, desfazer, copiar e repetir — só os válidos, com confirmação destrutiva.
- Identidade premium preto/branco baseada na logo M prateado sobre preto (widget, chat, painéis, ícones/favicons, boas-vindas e docs), fontes locais Michroma (marca/títulos) + Sora (corpo), claro/escuro coerentes.
- Novo Orb: motor vetorial open-mascot-studio (MIT, Copyright © 2026 0oooh; vendorizado em src/vendor/open-mascot com licença) como presença principal, substituindo o Orb WebGL restaurado (que fica no repo, sem carregar, para reversão). 15 expressões/11 movimentos mapeados aos estados reais (ociosa, ouvindo, pensando, executando, aguardando aprovação, pausada, sucesso, erro, dormindo), piscar/micro-movimentos, olhos seguindo o cursor global (Windows e macOS), personalização com prévia ao vivo (forma, cores, olhos, expressão padrão, tamanho, sons), clique com boing, duplo clique/clique direito com ações rápidas, widget always-on-top sem roubar foco.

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
- Os 12 nomes browser_* existentes foram preservados, mas suas implementações no registro do planner agora usam Playwright isolado; a extensão/Browser Bridge continua disponível pelas rotas próprias, fora do fluxo do modelo.
- Chamadas internas ao backend e ao Ollama não bloqueiam o event loop.

### Fixed
- **Segurança — path traversal nas rotas de ficheiros:** o guard usava `os.path.abspath(destino).startswith(os.path.abspath(WORKSPACE_DIR))`, que aceita prefixos irmãos (`..\workspace_evil\x`) e permitia ler, escrever, mover e apagar ficheiros fora do workspace. Substituído por `agent.caminho_no_workspace()`, que usa `os.path.commonpath` (7 pontos de uso: list_dir, read_file, write_file, delete_file, create_dir, move_file, code_run_file).
- **Robustez — unicode no stdout:** imprimir um emoji (ex.: nome de ficheiro vindo do planner) levantava `UnicodeEncodeError` com a consola cp1252 e derrubava a rota com HTTP 500. `stdout`/`stderr` passam a ser reconfigurados para UTF-8 com `errors="replace"` no arranque do `agent.py`.

### Added
- `tests/helpers.py` — infraestrutura dos testes severos: `AmbienteIsolado`, `workspace_temporario`, `sem_rede`, `HTTPFalso`, `cliente_agent`.
- `tests/test_seguranca_paths.py` — 20 testes severos de contenção de caminhos (travessia, prefixo irmão, caminho absoluto, unicode/emoji, entradas degeneradas).
- `tests/test_integracao_optin.py` — camada 3 de testes reais, desligada por omissão (`MYRA_TEST_INTEGRATION=1`); valida Ollama, backend, serviço de visão, bridge (token) e ferramentas de leitura, sem efeitos destrutivos.
- `requirements.txt` passa a declarar todas as dependências realmente usadas (youtube, visão/OCR, controlo de PC, widget), agrupadas por área.

### Known issues (encontrados pelos testes severos, a corrigir)
- `computer/vision_locate.py` imprime texto do OCR: um caracter fora de cp1252 (ex.: `①`, U+2463) levanta `UnicodeEncodeError` quando o módulo é usado fora do `agent.py` (que já reconfigura o stdout). Correção planeada: reconfiguração partilhada do stdout (módulo comum) importada pelos módulos que imprimem texto não controlado.
- `vision_locate`/`vision_click` devolvem `{"status": "ok", "encontrado": False}` quando não acham o alvo, e o executor do planner trata isso como sucesso — o ciclo pode declarar objetivo cumprido sem nenhuma ação efetiva.

## [2026-10-15]

### Added
- **FASE 26 — verificacao:** `tasks/autonomy.py::verificar()` decide se o objetivo foi atingido com base em evidencia observavel; sem evidencia o resultado e `indeterminado` e o sucesso nunca e declarado.
- **FASE 26 — recuperacao:** `tasks/autonomy.py::recuperar()` sugere nova estrategia por ferramenta, mantem acoes bloqueadas por assinatura e aplica limites explicitos (`MAX_TENTATIVAS_POR_ACAO`, `LIMITE_RECUPERACOES`).
- **FASE 26 — persistencia:** `tasks/task_store.py` (SQLite, `%LOCALAPPDATA%\MYRA\myra_tasks.sqlite3`, configuravel por `MYRA_TASK_DB`) grava objetivo, passo atual, historico, estado, timestamps e eventos de auditoria.
- **FASE 26 — pausa/retomada:** rotas `POST /task_pause`, `POST /task_resume`, `GET /task_pendentes` e `GET /task_detalhe/{task_id}`; `retomar_task()` continua do passo seguinte preservando historico, observacoes, verificacoes e recuperacoes.
- **FASE 26 — retomada apos crash:** no startup o agent marca como `interrompido` as tasks `em_execucao` de execucoes anteriores (comparacao por `run_id`) e permite retoma-las.
- Testes em `tests/` (43 testes, `unittest` da biblioteca padrao): persistencia, verificacao, recuperacao, ciclo completo, pausa/retomada, retomada apos crash, cancelamento e rotas HTTP.

### Changed
- `executar_task()` aceita `task_id`, `historico`, `passo_inicial` e `persistir`, devolve `task_id` e `motivo_encerramento` e passa a ter os estados `pausado` e `falhou`.
- O planner recebe `DIRETRIZ DE RECUPERACAO` e `ACOES BLOQUEADAS`; o loop recusa `finalizar` quando existe evidencia forte de falha (no maximo 2 recusas).
- `tasks/cancel_state.py` controla tambem a pausa (`marcar_pausada`, `resetar_pausa`, `esta_pausada`).
- `MAX_ERROS_CONSECUTIVOS` deriva de `LIMITE_RECUPERACOES + 1` para que o motivo explicito da recuperacao seja o que encerra a task.
- Roadmap: FASE 26 em progresso (80%), progresso declarado 72%.

## [2026-10-12]

### Added
- **FASE 25 concluída — visão com coordenadas:** módulo `computer/vision_locate.py` com fuzzy matching e fallback LLM.
- Rotas `/vision_locate`, `/vision_click` e `/vision_type` no backend.
- Três ferramentas visuais integradas em `tools/browseragent.py` e regras de seleção no planner.

### Changed
- O planner recebeu instruções para escolher as ferramentas `vision_*` quando precisa localizar ou interagir com elementos visíveis sem seletor DOM.
- Roadmap bilingue atualizado: FASE 25 concluída; progresso declarado em 70%; próxima fase ativa é a 26.

### Fixed
- Remoção de duplicação das rotas visuais após patch repetido, conforme commit `dddac46`.
- Polling da extensão Chrome serializado com `setTimeout` recursivo e guarda `pollRunning`, evitando acumulação de polls.
- Estado de conclusão/cancelamento de tarefas ligado ao widget, conforme commits recentes.

## [2026-10-11]

### Added
- README de projeto com arquitetura, setup, grupos de ferramentas, segurança e troubleshooting.
- Melhorias do widget Tauri para passos, tema, modo compacto, bloqueio e cancelamento real de tarefas.
- Ferramenta de pesquisa Google visível na extensão/bridge.

### Changed
- Polling da bridge alterado para execução serializada e menos atrasos de scroll.

### Fixed
- Correções no ciclo de polling para evitar múltiplas execuções concorrentes.
- Melhorias no cancelamento real de tasks e na comunicação de estado para o widget.

## Histórico de commits de referência

- `8bc41fc` — `feat(vision): vision_* no tools/browseragent + regras no planner`
- `dddac46` — `feat(vision): rotas /vision_locate, /vision_click, /vision_type + planner`
- `12e9871` — `feat(vision): vision_locate com fuzzy match + LLM fallback`
- `0220841` — `merge: ROADMAP bilingue com badges`
- `b33061b` — `docs: roadmap completo bilingue (PT/EN) com badges, fases 25-31`
- `2a97ef` — `merge: README profissional + widget + cancelamento de tasks`
- `e7a5875` — `feat(widget): bloco A (passos, tema, compacto, trava, pausa UI) + cancelamento real de tasks`
- `7103b03` — `feat(bridge): browser_search_google_visivel + fix polling serializado`
- `67f47ac` — `fix(offscreen): polling serializado com setTimeout recursivo + guarda pollRunning`

## 2026-12-09 — sincronização widget, toggle, plugins, i18n, navegação, contraste, Spotify/Deezer

- ✅ Chat da plataforma entra no hub de execução (widget reage: pensando→concluída/erro); música com estado/comandos compartilhados plataforma↔widget (`/music/state`, `/music/command`). Testes: `tests/test_widget_live_sync.py`.
- ✅ Toggle **Widget ligado/desligado** visível no topo (causa: CSS `display:none!important`); clique oculta/ativa sem fechar backend; visível no celular.
- ✅ Plugins: instalação pelo **id** (antes ia o título e o backend não encontrava — causa da falha), acompanhamento do job até pronto/precisa você/erro, detecção de já instalado/configurado (`pronto/configurado/instalado/precisa_voce/erro`), sem reinstalar o que já está pronto, rollback restaura estado anterior, pip `--user` e ffmpeg em pasta do usuário como fallback Windows, vault/HA persistidos.
- ✅ i18n: todos os textos estáticos da plataforma com tradução PT/EN (teste falha se faltar), placeholders traduzidos, rótulo Atividades corrigido.
- ✅ Navegação enxuta: 14→9 itens (Chat, Atividades, Projetos, Code Studio, Música, Integrações, Biblioteca, Automação, Configurações); Ferramentas/Credenciais/Servidores/Modelos/Primeiros passos acessíveis via Integrações, sem perder função.
- ✅ Contraste modo claro AA (texto/ícones/placeholder/disabled/bordas) + teste automatizado.
- ✅ **Conectar Spotify/Deezer** visível em Música e Integrações: OAuth da conta própria com passo a passo do app gratuito, callback local com state, testar/desconectar, refresh do token Spotify, estados honestos (Premium/aparelho ativo; Deezer preview 30s). 🧪 Validar com contas reais na máquina do Gabriel.
- Suíte: 1529 passed + welcome regenerado (2 falhas corrigidas); screenshots em `screenshots/widget-live-sync/` e `screenshots/platform-polish/` (render local, backend mockado — não é validação Windows).
