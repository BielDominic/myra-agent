---
name: gps-rotas
description: GPS e rotas — aba centrada no mapa OpenStreetMap, pesquisa de endereços com sugestões/auto-complete (Photon/OSM), rota desenhada, tempo para chegar saindo agora, distância, alternativas, instruções passo a passo, clima e obras no caminho, hora de sair para chegar a tempo.
version: 1.3.0
license: MIT
permissions: read, network
---

# GPS e rotas

Skill própria da Myra (não faz parte da Agenda; integra-se com ela).
Vista GPS na plataforma + mesmo backend `/gps/route` no prompt/widget/voz.

1. "Quanto tempo até X saindo agora?" → rota real (OSRM/OpenStreetMap),
   hora de chegada, distância de rota e em linha reta, alternativas.
   Na vista: mapa OSM grande como elemento principal (zoom, arrastar,
   recentrar), pesquisa de destino/origem sobre o mapa com sugestões e
   auto-complete enquanto escreve (Photon/OSM via /gps/suggest, debounce
   e cache; escolher uma sugestão põe o marcador, centra o mapa e
   calcula a rota com as coordenadas exatas), recentes/favoritos,
   marcadores, rota desenhada, instruções passo a passo (manobras reais
   do OSRM) e botão "Minha localização" (permissão do aparelho; negada
   = erro claro).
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

7. Controlo do mapa pela Myra (chat/widget/voz/planner, ferramenta
   `gps_map` / `POST /gps/command`, estado partilhado em `/gps/state`
   e eventos `/gps/events` que a aba aplica ao vivo): "mostra X no
   mapa", "traça rota até Y", "muda o destino/origem para Z", "mostra
   alternativas" / "usa a alternativa 2", "aproxima/afasta o mapa",
   "recentra em mim" (permissão do aparelho; sem permissão não inventa
   posição e coordenadas nunca vão para a resposta), "guarda/remove
   favoritos", "o que há perto daqui?" / "restaurantes perto de mim"
   (POIs reais do OpenStreetMap marcados no mapa), "clima/obras no
   caminho", "passo a passo da rota", "limpa a rota", "o que está no
   mapa?". Favoritos/recentes persistem na pasta de dados do
   utilizador e são os mesmos na UI e para a Myra.
