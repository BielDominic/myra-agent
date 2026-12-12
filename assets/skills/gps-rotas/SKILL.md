---
name: gps-rotas
description: GPS e rotas — mapa OpenStreetMap com a rota desenhada, tempo para chegar saindo agora, distância, alternativas, instruções passo a passo, clima e obras no caminho, hora de sair para chegar a tempo.
version: 1.1.0
license: MIT
permissions: read, network
---

# GPS e rotas

Skill própria da Myra (não faz parte da Agenda; integra-se com ela).
Vista GPS na plataforma + mesmo backend `/gps/route` no prompt/widget/voz.

1. "Quanto tempo até X saindo agora?" → rota real (OSRM/OpenStreetMap),
   hora de chegada, distância de rota e em linha reta, alternativas.
   Na vista: mapa OSM com a rota desenhada, marcadores e instruções
   passo a passo (manobras reais do OSRM), destinos favoritos e botão
   "Usar minha localização" (permissão do aparelho; negada = erro claro).
2. "A que horas saio para chegar a X às 15h?" → hora de saída com margem.
3. Trânsito: estimativa típica de hora de ponta, rotulada como estimativa.
   Sem fonte paga não há congestionamento/incidentes ao vivo — dizer isso,
   nunca fingir. Também não há navegação ao vivo estilo Waze: sem
   acompanhamento da posição, alertas da comunidade nem recálculo em
   andamento; as instruções são as da rota calculada no momento.
4. Clima na origem, meio do caminho e destino (Open-Meteo) e
   obras/restrições registadas no OpenStreetMap perto da origem/meio/
   destino (registos do mapa, não incidentes ao vivo).
5. Integrações: itens da Agenda com local (botão Rota), seção de trânsito
   do resumo diário, prompt/widget/voz — mesmo backend `/gps/route`.
6. Ligar trânsito ao vivo um dia (opcional, chave do utilizador): conta
   TomTom ou HERE, guardar a chave nas credenciais da Myra e substituir
   `typical_traffic_factor()` em `tasks/gps.py` pela chamada a essa fonte.
   Até lá nenhuma chave é pedida e nada é fingido.
