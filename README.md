<p align="center"><img src="docs/assets/myra-logo.png" alt="MYRA" width="140"></p>

<h1 align="center">MYRA</h1>

<p align="center"><strong>Agente pessoal de IA local-first que trabalha no seu computador —<br>
conversa, usa ferramentas reais e executa tarefas em vários passos,<br>
com você no controlo.</strong></p>

<p align="center">
[![Versão](https://img.shields.io/badge/Vers%C3%A3o-0.26.52-111111?style=flat-square)](docs/CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-3.14-111111?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-111111?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Ollama](https://img.shields.io/badge/LLM-Ollama_local-111111?style=flat-square&logo=ollama&logoColor=white)](https://ollama.com/)
[![Plataformas](https://img.shields.io/badge/Windows_%7C_macOS_%7C_Linux-111111?style=flat-square)]()
[![Idiomas](https://img.shields.io/badge/pt--BR_%7C_en-111111?style=flat-square)]()
[![Estado](https://img.shields.io/badge/Estado-desenvolvimento_ativo-111111?style=flat-square)]()
</p>

A Myra roda **na sua máquina**, com **modelos locais via
[Ollama](https://ollama.com/)** por padrão: os seus dados, memória e
histórico ficam no seu computador. Ela não se limita a responder perguntas —
planeia tarefas em vários passos, observa os resultados, verifica se o
objetivo foi atingido e recupera de falhas, usando ferramentas reais de
navegador, ficheiros, documentos, código, e-mail, YouTube, rotinas e, com a
sua permissão, **teclado, rato e visão da tela**.

> **Estado do projeto:** desenvolvimento ativo, versão **0.26.52**. O estado
> honesto de cada função — o que está testado, o que falta validar na
> máquina real e o que está planeado — está na
> **[trilha completa](docs/MYRA-COMPLETE-TRAIL.md)**, o roadmap único do
> projeto. Este README não promete o que ainda não foi validado.

**Local-first não é "sempre offline":** conversa e tarefas com modelo local
funcionam sem rede; pesquisa web, YouTube, clima e e-mail precisam de
internet quando usados.

## Índice

- [O que a Myra faz](#o-que-a-myra-faz)
- [Instalação](#instalação)
- [Primeira execução](#primeira-execução)
- [Usar a Myra](#usar-a-myra)
- [Plugins e conectores](#plugins-e-conectores)
- [Telegram: o seu próprio bot](#telegram-o-seu-próprio-bot)
- [Widget e mascote](#widget-e-mascote)
- [Segurança e privacidade](#segurança-e-privacidade)
- [Termos e boas-vindas](#termos-e-boas-vindas)
- [Versão e atualização](#versão-e-atualização)
- [Suporte](#suporte)
- [Arquitetura](#arquitetura)
- [Desenvolvimento](#desenvolvimento)
- [Bibliotecas e licenças](#bibliotecas-e-licenças)
- [Licença](#licença)

## O que a Myra faz

- **Tarefas autónomas verificadas** — planner multi-passo
  (observar → agir → verificar → recuperar); sucesso só é declarado com
  evidência. Pausar, continuar, cancelar, aprovar/recusar e desfazer são
  controlos reais, com timeline e auditoria por tarefa. Pode
  **orientar/corrigir durante a execução** (steering) sem parar a tarefa;
  se for interrompida, ela regista o que aconteceu e retoma reconhecendo a
  interrupção.
- **"Hey Myra" — chamada de voz** — conversa por voz em tempo real com
  transcrição ao vivo, envio automático e interrupção falando por cima
  (barge-in). Pedidos de ação usam as ferramentas reais. Requer microfone
  e modelo local.
- **Navegador e web** — pesquisar, abrir/ler páginas, clicar e digitar
  (Chrome via CDP, sem extensão, no perfil próprio persistente da Myra; login uma vez fica salvo nele).
- **Desktop e visão da tela** — mover/clicar o rato, digitar, hotkeys,
  screenshot, listar/focar janelas e localizar elementos na tela por
  descrição (OCR + visão local). Contexto de tela só após confirmação
  explícita, a cada pedido.
- **Documentos de verdade** — arrastar/anexar PDF, DOCX, PPTX, XLSX/CSV,
  TXT/MD/JSON/código, imagens e áudio: resumo e perguntas **com fontes**
  (página/slide/planilha/trecho), OCR local de digitalizados e transcrição
  local de áudio.
- **Código** — gerar, explicar, revisar, refatorar, testar, documentar,
  analisar e executar Python.
- **E-mail (Gmail)** — listar, ler, buscar, enviar, responder, marcar,
  mover e apagar, com a conta e a senha de app do próprio utilizador.
- **YouTube** — buscar, transcrever, resumir, perguntar e guardar
  transcrições.
- **Memória, rotinas e organização** — memória estruturada local com
  fontes, rotinas/lembretes recorrentes, notificações, resumo do dia,
  notas de reunião, área de transferência inteligente, backup sem
  segredos.
- **Planejador geral e documentos locais** — objetivo livre decomposto em passos verificáveis com checkpoints/steering/retomada e evidência; apresentações PPTX, planilhas XLSX, documentos DOCX e PDF binário reais locais (só stdlib), com tabelas/imagens locais, além de HTML/CSV/Markdown, com preview na conversa; painel do planejador ao vivo com passos/evidência/orientação/pausar/cancelar, também por chat, voz e Telegram.
- **Objetivos de longo prazo** — objetivos persistentes multi-dia com
  checkpoints com evidência, bloqueios e relatórios (painel Objetivos).
- **Aprendizado com consentimento** — desligado por padrão; só aprende
  preferências com o seu opt-in, com fonte, esquecer e explicar. Skills
  criadas são validadas e testadas em modo seco.
- **Multiagentes e monitoramento** — papéis de pesquisa/código/desktop/revisão com executor real ligado às ferramentas, escopos e aprovações; consolidação de memórias duplicadas só com consentimento e reversível; tarefa complexa local verificada (ex.: loja sem publicar) com checkpoints e retomada, dependências e timeline única; monitores proativos com
  limites e pausa global. **Home Assistant** com a sua instância/token.
- **Plugins um-clique e conectores** — ver abaixo.
- **Interface pt-BR/en** com troca rápida, identidade preto/branco e modos
  claro/escuro.

Limites honestos: modelos locais podem errar; visão de tela não é garantia
universal; funções com conta só funcionam com as credenciais do próprio
utilizador. Detalhe e estado por função:
[docs/MYRA-COMPLETE-TRAIL.md](docs/MYRA-COMPLETE-TRAIL.md) ·
ferramentas: [docs/TOOLS.md](docs/TOOLS.md).

## Instalação

Pré-requisitos: Python, Git e [Ollama](https://ollama.com/) com um modelo
local (ex.: `ollama pull qwen2.5:7b`) para conversa/voz/tarefas. Chrome é
necessário apenas para a extensão do navegador; Docker apenas para a
interface própria MYRA Desktop.

> **Plataforma MYRA Desktop integrada:** sidebar Chat/Atividades/
> Projetos/Code Studio/Multiagentes/Música/Biblioteca vive em
> `src/desktop.html` e abre como janela `desktop` do mesmo app Tauri
> do widget. Detalhe: [docs/PLATAFORMA-MYRA-DESKTOP.md](docs/PLATAFORMA-MYRA-DESKTOP.md).

```bash
git clone https://github.com/BielDominic/myra-agent.git
cd myra-agent
```

### Windows

```powershell
.\setup.ps1          # ambiente + dependências (opção -Vision p/ visão/OCR)
```

Scripts de arranque/paragem e diagnóstico ficam em `scripts/`. O ambiente
Windows verificado usa Python 3.14 e `requirements.txt`.

### Atualizar e abrir (um clique) — importante

A interface do widget fica **embutida no executável** Tauri: só fazer
`git pull` e abrir o `.exe` antigo mostra a interface **velha**. Use o
fluxo que atualiza e recompila quando a interface muda:

- **Windows:** duplo clique em **`ATUALIZAR-E-ABRIR.bat`** (na raiz).
- **macOS/Linux:** `./scripts/atualizar_e_abrir.sh`

Ele guarda as suas alterações locais (`git stash`), baixa a `main`
(`git pull --ff-only`, sem forçar nada), restaura as alterações, instala
dependências, **recompila o widget se `src/` mudou**, para backend/widget
antigos, sobe os novos e espera o backend responder — mostrando o commit
aberto para você conferir. Sem Rust/cargo, ele avisa com clareza em vez
de abrir a interface velha fingindo que atualizou.

### macOS / Linux

```bash
./setup.sh           # .venv com núcleo + documentos
./start.sh
.venv/bin/python scripts/doctor.py   # diagnóstico
```

Guia completo do Mac (permissões de microfone/acessibilidade/gravação de
tela, Gatekeeper/quarentena): [docs/MACOS.md](docs/MACOS.md) ·
[docs/MACOS.en.md](docs/MACOS.en.md). Os dados ficam em
`~/Library/Application Support/MYRA`.

> **Sem licença Apple, de propósito:** a Myra distribui-se pelo GitHub, sem
> assinatura paga da Apple. No macOS pode ser preciso autorizar a app no
> Gatekeeper (clique direito → Abrir, ou Definições → Privacidade e
> Segurança). O guia explica o passo a passo; nada é contornado às
> escondidas.

O instalador empacotado final (um clique, todas as dependências, para
utilizadores leigos) está em curso — hoje a instalação é pelos scripts
acima. Estado: [trilha completa §8](docs/MYRA-COMPLETE-TRAIL.md).

## Primeira execução

Cada utilizador novo começa **do zero**: memória e histórico vazios,
conectores desconectados, nenhuma chave ou dado de outra pessoa.

1. Abra a Myra e aceite os **Termos de Uso e Consentimento** (linguagem
   simples; aceite registado por versão).
2. Siga o **assistente de primeira execução**: idioma, modelo local
   (Ollama), permissões, conectores opcionais com as suas próprias
   credenciais e privacidade — ou salte e use só local.
3. Veja o pop-up de **boas-vindas** com a versão e as funções reais
   (também em [docs/WELCOME.md](docs/WELCOME.md) /
   [docs/WELCOME.en.md](docs/WELCOME.en.md)).
4. Experimente: *"Que horas são?"*, *"Pesquisa três fontes sobre agentes
   de IA locais e resume"*, ou arraste um PDF para o painel Documentos e
   pergunte sobre ele.

## Usar a Myra

- **Chat** — conversa e tarefas; peça objetivos claros e verificáveis.
- **Hey Myra** — toque no botão de chamada e fale; a transcrição aparece
  ao vivo e envia sozinha; fale por cima para interromper.
- **Widget** — estado real da execução, aprovações, pausar/continuar/
  cancelar, desfazer e configurações (ver abaixo).
- **API local** — backend FastAPI em `127.0.0.1:8000`, autenticado por
  token local; `/v1/chat/completions` compatível com OpenAI; servidor MCP
  local com escopos (`python -m tasks.mcp_server`).

## Plugins e conectores

A **biblioteca de plugins é real e gratuita**: um clique deteta, baixa e
configura as dependências (pacotes Python, Ollama + modelo, Docker,
ffmpeg…), guia em linguagem simples quando precisa da sua conta, **testa
de verdade** e só marca pronto quando funciona. Se falhar, mostra o erro
em linguagem simples, permite corrigir/tentar de novo e faz **rollback**.
Os escopos/permissões são mostrados antes de instalar; importar pasta/zip
não executa código.

Catálogo inclui, entre outros: transcrição do YouTube, autopostagem no
Instagram (API oficial, a sua conta), vídeo/foto e monitores de
preço/voo.

**Conectores** gratuitos sem chave: RSS, Wikipedia, OpenStreetMap, GitHub
público e Ollama local. Conectores com conta (Gmail, Telegram, Google)
começam desconectados e só funcionam com as credenciais do próprio
utilizador — estado nunca fingido.

## Telegram: o seu próprio bot

Ninguém usa o bot de outra pessoa. Em **Configurações → Conectores →
Telegram**, o assistente guia cada utilizador a:

1. criar o **seu** bot no [@BotFather](https://t.me/BotFather);
2. colar o token — guardado só na pasta local (`0600`), nunca no
   repositório nem devolvido pela API;
3. parear **só a sua conta** com um código de uso único (terceiros são
   ignorados por padrão);
4. testar a conexão; revogar/trocar o token quando quiser.

## Widget e mascote

O widget desktop (Tauri, `src/` + `src-tauri/`) fica sempre visível sem
roubar foco, em modo **minimizado** (mascote + engrenagens) ou
**expandido** (execução ao vivo, aprovações, histórico curto com desfazer,
configurações completas).

O mascote usa o motor vetorial **open-mascot-studio (MIT)**, com
expressões/movimentos ligados aos estados reais (ociosa, ouvindo,
pensando, executando, aguardando aprovação, pausada, sucesso, erro,
dormindo), olhos que seguem o cursor e personalização com prévia ao vivo.
Dá para falar/digitar com a Myra no próprio widget, receber avisos no
mascote (aprovação, fim, erro) e arrastar um ficheiro sobre ele.

## Segurança e privacidade

Resumo — detalhe em [docs/SECURITY.md](docs/SECURITY.md):

- **Autenticação local obrigatória** por padrão, bind em `127.0.0.1`,
  CORS só para origens locais/Tauri; token gerado **fora do repositório**.
  Escopos separados de leitura/escrita/execução/PC.
- Ações sensíveis ou destrutivas pedem **aprovação**; operações
  reversíveis têm **desfazer**; tela só é descrita após confirmação.
- Segredos nunca entram no Git (scanning em CI); credenciais de
  conectores ficam só na máquina do utilizador.
- Por padrão nada sai da máquina: só sai o que um conector ativado por si
  enviar (ex.: Gmail/Telegram com as suas credenciais) ou uma pesquisa
  web que pedir.
- Exporte ou apague os seus dados quando quiser, pela interface.

Não exponha os serviços locais à rede pública. Reveja destinatários e
conteúdo antes de enviar e-mails e trate código gerado como não confiável
até ser revisto.

## Termos e boas-vindas

- **Boas-vindas** em pop-up na primeira utilização e a cada atualização,
  geradas do registo real de capacidades + versão + changelog.
- **Termos de Uso e Consentimento** completos em linguagem simples: uso
  local, privacidade, permissões, automação/aprovações, conectores,
  plugins/licenças, modelos, limites sem garantia, atualização/rollback e
  exportar/apagar. O aceite é registado por versão; se os termos mudarem,
  pede-se novo aceite.

## Versão e atualização

- Versão atual: **0.26.52** (fonte única: `tasks/version.py`); histórico em
  [docs/CHANGELOG.md](docs/CHANGELOG.md).
- **Botão de atualização na interface**: procura a versão mais recente no
  GitHub, mostra as novidades e aplica **100% do código alvo** — download
  por commit SHA fixo/digest conferido, substituição total verificada
  ficheiro a ficheiro por manifest/hash (obsoletos e untracked removidos;
  só dados, configurações locais e segredos são preservados),
  dependências atualizadas, cache da interface invalidado e binário
  reconstruído e verificado antes de contar como aplicado. Mesma versão
  com ficheiros/interface divergentes oferece **reparação**. Se qualquer
  passo falhar, faz **rollback** para o estado anterior — sem precisar
  de voltar ao GitHub manualmente.
- Depois de atualizar, o pop-up de boas-vindas mostra o que mudou.

## Suporte

Suporte e manutenção **sem custo, pelo GitHub** (modelo completo na
[trilha §10](docs/MYRA-COMPLETE-TRAIL.md)):

- **Versões e correções:** GitHub Releases + botão de atualização na app.
- **Bugs e pedidos:** abra uma *issue* com comportamento esperado/atual,
  passos para reproduzir, ambiente e logs **sem segredos** (remova
  tokens, e-mails e dados pessoais antes de enviar).
- **Diagnóstico:** só é enviado com a sua autorização e depois de você o
  rever; não há telemetria escondida. Instalações/versões acompanham-se
  pela contagem agregada de downloads das releases.
- Suporte é melhor-esforço, sem garantia — como consta nos Termos.

## Arquitetura

```text
Utilizador ── chat / widget + mascote / voz Hey Myra / Telegram próprio / iOS
                    │
        FastAPI backend (agent.py, 127.0.0.1:8000, token local)
          ├── planner multi-passo ── Ollama (11434, modelo local)
          ├── execução/eventos/steering, tarefas em SQLite
          ├── ferramentas: navegador, desktop (rato/teclado/visão),
          │   documentos, código, e-mail, YouTube, conectores
          ├── plugins um-clique com teste e rollback
          └── visão local (127.0.0.1:8081)
```

Detalhe: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) ·
[docs/TOOLS.md](docs/TOOLS.md) ·
**[docs/MYRA-COMPLETE-TRAIL.md](docs/MYRA-COMPLETE-TRAIL.md)** (roadmap
único; [docs/ROADMAP.md](docs/ROADMAP.md) apenas aponta para lá).

```text
agent.py, tasks/, computer/   backend, planner, execução, desktop/visão
src/, src-tauri/              widget oficial + mascote open-mascot
clients/                      iOS e clientes legados
tools/                        (removido: ferramentas vivem no backend/plataforma)
docs/                         trilha, arquitetura, segurança, guias, licenças
requirements/, requirements.txt  dependências por grupo/plataforma
scripts/                      arranque, setup, diagnóstico, atualização
tests/, evals/                testes automatizados e tarefas de referência
```

## Desenvolvimento

```bash
pip install -r requirements/requirements-test.txt
python -m pytest -q
```

Linha de base e limitações por plataforma:
[docs/baseline-tests.md](docs/baseline-tests.md). Regras do projeto:
paridade funcional total (nenhuma função existente se perde), mudanças
pequenas e testadas, nunca commitar segredos/dados pessoais, e atualizar a
[trilha completa](docs/MYRA-COMPLETE-TRAIL.md) com evidência quando algo
terminar.

## Bibliotecas e licenças

Inventário completo de dependências e licenças (Python por grupo,
Rust/Tauri, mascote open-mascot MIT, fontes Michroma/Sora OFL 1.1):
**[docs/LIBRARIES.md](docs/LIBRARIES.md)**. Atenção aos componentes
copyleft assinalados lá (Ultralytics AGPL-3.0, PyGetWindow GPL-3.0) antes
de qualquer distribuição.

## Licença

**Ainda não foi declarada uma licença pública** para o código da Myra.
Até isso acontecer, não assuma permissão para redistribuir ou reutilizar
o código. As bibliotecas de terceiros mantêm as suas próprias licenças
(ver [docs/LIBRARIES.md](docs/LIBRARIES.md)).

---

<p align="center"><em>Myra — modelos locais, ferramentas reais e você no controlo.</em></p>
