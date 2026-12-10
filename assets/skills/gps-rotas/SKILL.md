---
name: gps-rotas
description: GPS e rotas — tempo para chegar saindo agora, distância, alternativas, clima e eventos no caminho, hora de sair para chegar a tempo.
version: 1.0.0
license: MIT
permissions: read, network
---

# GPS e rotas

Skill própria da Myra (não faz parte da Agenda; integra-se com ela).

1. "Quanto tempo até X saindo agora?" → rota real (OSRM/OpenStreetMap),
   hora de chegada, distância de rota e em linha reta, alternativas.
2. "A que horas saio para chegar a X às 15h?" → hora de saída com margem.
3. Trânsito: estimativa típica de hora de ponta, rotulada como estimativa.
   Sem fonte paga não há congestionamento/incidentes ao vivo — dizer isso,
   nunca fingir.
4. Clima na origem, meio do caminho e destino (Open-Meteo) e
   obras/restrições registadas no OpenStreetMap no corredor da rota.
5. Integrações: itens da Agenda com local (botão Rota), seção de trânsito
   do resumo diário, prompt/widget/voz — mesmo backend `/gps/route`.
