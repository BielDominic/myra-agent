# Myra — Spec modular (0.26.39)

Mapa das camadas da Myra para quem programa nela (humano ou modelo).
Cada camada aponta para módulos reais; a mesma spec é servida em
`GET /lab/spec` (`tasks/spec.py`) e mostrada no Desktop >
Laboratório. O roadmap canónico continua a ser
[MYRA-COMPLETE-TRAIL.md](MYRA-COMPLETE-TRAIL.md).

## Princípios

- **Local e gratuito:** a conversa não sai da máquina por defeito;
  motores remotos não entram por esta via (OpenAI-compatível só
  loopback).
- **Nada fictício:** sem modelo, sensor, fonte ou permissão, a Myra
  diz que falta em vez de inventar número/resposta.
- **Consentimento visível:** aprender preferências e registar traces
  são opt-in, desligados por omissão, revogáveis e apagáveis.
- **Código importado não executa** sem aprovação explícita; skills e
  plugins entram inativos, com hash e permissões declaradas.
- **Paridade funcional:** camadas novas não removem nem quebram as
  anteriores; rotas antigas permanecem (snapshot em
  `parity-routes.txt`).

## Camadas

| Camada | Módulos | Contrato |
|---|---|---|
| Modelo | `tasks/local_models.py` | Deteta modelos Ollama/LM Studio/GGUF; embedding nunca é modelo de conversa; modelo baixado mas motor parado aparece indisponível, não fingido. |
| Motor | `tasks/engines.py` | Ollama, LM Studio, llama.cpp (`llama-server`, `MYRA_LLAMACPP_HOST`) e OpenAI-compatível local (`MYRA_OPENAI_COMPAT_HOST`, só loopback). `chat()` devolve texto + usage quando o motor o reporta. |
| Agente | `agent.py`, `tasks/general_planner.py`, `tasks/multiagent.py`, `tasks/presets.py` | Planeador com checkpoints/aprovação/pausa/cancelar; multiagentes com papéis e dependências; presets prontos (pesquisa citada, resumo diário falado, monitor contínuo, CodeAct, orquestrador). |
| Ferramentas | `tasks/structured_tools.py`, `tasks/connectors_free.py`, `tasks/plugin_library.py`, `tasks/skills_import.py` | Ferramentas estruturadas, conectores gratuitos, plugins com escopos/hash/rollback e skills `SKILL.md`/`manifest.json` importáveis (catálogo, local, GitHub) com permissões concedidas e teste seco. |
| Memória | `tasks/structured_memory.py`, `tasks/conversations.py`, `tasks/user_data.py` | Só na pasta de dados do utilizador; utilizador novo começa vazio, sem dados de outra pessoa. |
| Aprendizado | `tasks/learning.py`, `tasks/traces.py`, `tasks/benchmarks.py` | Preferências com consentimento; traces opt-in (ver/corrigir/apagar/exportar); otimização prompt/ferramenta/skill/modelo avaliada em casos antes/depois com rollback; benchmarks qualidade/latência/custo (energia só com sensor RAPL legível, senão "não mensurável"). **Sem treino LoRA/DSPy automático** — gancho honesto em `training_hook_status()`. |
| Interface | `src/desktop.html`, `src/overlay.html`, `src-tauri/` | Desktop é a plataforma; widget compacto é só mascote; extras só no widget; música só YouTube; identidade M prateado oficial; termos consultáveis; atualização automática com rollback. Laboratório é secção própria do Desktop (PT/EN). |
| Saúde/instalação | `tasks/doctor.py`, `scripts/doctor.py`, `tasks/updater.py`, `tasks/support.py` | Doctor verifica Python/módulos/dados/disco/identidade/modelos e corrige com aprovação (um clique); suporte via GitHub sem telemetria. |

## Rotas do Laboratório

`GET /lab/status`, `/lab/traces` (+ consent/record/correct/delete/
export), `/lab/optimize` (+ candidate/run/rollback),
`/lab/benchmarks` (+ run), `/lab/skills` (+ import/enable/test/
remove), `/lab/presets` (+ run), `/lab/doctor` (+ fix),
`/lab/engines`, `/lab/spec`. Erros são 422/404 com detalhe honesto.

## Limites honestos

- CodeAct é subprocesso isolado com imports de cálculo/dados e
  timeout — não é sandbox de kernel; por isso exige aprovação.
- Benchmark de energia só existe onde há sensor legível (RAPL);
  noutros computadores o campo diz "não mensurável".
- Avaliar candidato de modelo exige um motor local a responder;
  sem motor, a nota é erro registado, nunca inventada.
- Skills importadas do GitHub descarregam só `SKILL.md`/
  `manifest.json`; scripts que venham ficam bloqueados.
