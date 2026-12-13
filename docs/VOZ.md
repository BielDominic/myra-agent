# Voz da Myra — local, grátis, sem delay

Regra dura do Gabriel: **custo zero**. A voz é sempre local/open-source;
nenhum serviço pago, nenhuma chave, nenhum áudio para a nuvem. Opções
pagas (ex.: vozes cloud comerciais) ficam de fora por decisão, sem
upsell na UI.

## Motores (por preferência)

1. **Kokoro-82M** (Apache-2.0, pt-BR/en) — voz natural.
   **Padrão feminino: Dora (`pf_dora`) em pt-BR** (decisão do
   Gabriel, 2026-12-13); en-US Heart, en-GB Emma. Vozes masculinas
   (Alex/Santa) continuam selecionáveis em Configurações › Voz.
   Sem Kokoro instalado, a UI avisa e oferece a instalação grátis
   em 1 clique — nunca cai em silêncio para a voz robotizada. Instala-se em
   1 clique em Configurações › Voz › «Instalar voz natural (grátis,
   local)» (`POST /voice/install`, pip no Python do backend). O modelo
   (~327 MB) baixa uma vez na primeira síntese; depois é offline.
2. **Piper** (MIT) — reserva leve, em processo com modelo em cache,
   com as mesmas pausas/prosódia (`MYRA_PIPER_MODEL`).
3. **Web Speech do sistema** — última reserva. Soa robotizada; a UI
   diz isso honestamente (`qualidade_pt` em `GET /voice/status`) e
   avisa uma vez no composer. Nunca se finge voz natural na reserva.

## Porque soava robotizada

- O instalador não traz o Kokoro: sem instalar, tudo caía na voz do
  sistema, em silêncio (widget ainda forçava `pitch 0.82`).
- Mesmo com Kokoro, o tom por omissão era −1.5 semitons com um filtro
  que abafava a voz; o widget ignorava as preferências guardadas.
- Texto cru: markdown, emojis, URLs, `14:30`, `R$ 1.500,00`, `Dra.`
  lidos à letra. Agora há normalização pt-BR em
  `tasks/voice_local.py` (números/horas/moeda/abreviaturas expandidos,
  símbolos fora, pausas por pontuação, frases longas segmentadas).

## Delay: streaming por frases

- Plataforma: frases completas falam **durante** a geração da resposta
  (`voiceStreamPush`), 1ª frase sozinha, prefetch da seguinte enquanto
  a atual toca. Antes esperava a resposta inteira + o WAV inteiro.
- Widget/Hey Myra: já falava por frases; ganhou prefetch e usa as
  preferências guardadas (voz/velocidade/estilo/tom).
- Backend pré-aquece o motor (`preaquecer`) para a 1ª frase não pagar
  o arranque do modelo; Piper deixou de ser subprocesso por frase.
- Medido neste ambiente (Piper CPU, frase de amostra): antes ~7,5 s
  até começar a falar; depois ~2,8 s (1ª frase, com arranque do
  modelo incluído; em uso contínuo o modelo fica em cache).

## Configurações

Configurações › Voz: voz pt/en, velocidade, estilo, tom (natural por
omissão), **Ouvir amostra** com os valores atuais, estado honesto do
motor ativo e botão de instalação grátis quando falta. Tudo persiste
em `runtime-config.json` (`voice.*`).

🧪 Voz/microfone reais no hardware do Gabriel continuam por confirmar
(checklist) — amostras antes/depois geradas com Piper neste ambiente
não provam o Kokoro na máquina dele.
