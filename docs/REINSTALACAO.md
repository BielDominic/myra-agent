# Reinstalação da MYRA

A MYRA tem interface própria (MYRA Desktop + widget) e **não usa
OpenWebUI** nem Docker para a interface. Não há container, volume
nem chave de OpenWebUI para configurar.

1. Clone/atualize o repositório e rode `ATUALIZAR-E-ABRIR.bat`
   (Windows) ou `./scripts/atualizar_e_abrir.sh` (Mac/Linux).
2. Dependências são instaladas pelo fluxo de atualização; o backend
   local responde em `http://127.0.0.1:8000`.
3. Dados/configurações ficam na pasta de dados da MYRA e são
   preservados entre atualizações. Conversas antigas da memória de
   chat são migradas por cópia, sem apagar o arquivo original.
4. Se você ainda tiver um container/volume antigo do OpenWebUI, ele
   não é mais usado pela MYRA; apague-o só se tiver certeza de que
   não precisa dos dados dele — a MYRA não apaga nada por você.

Histórico: versões antigas usaram OpenWebUI em Docker; isso foi
removido. O histórico no Git permanece como registro.
