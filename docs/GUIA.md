# Guia da MYRA

A MYRA tem interface própria (MYRA Desktop + widget) e **não usa
OpenWebUI** nem Docker para a interface.

1. Atualize e abra: `ATUALIZAR-E-ABRIR.bat` (Windows) ou
   `./scripts/atualizar_e_abrir.sh` (Mac/Linux).
2. O backend local sobe em `http://127.0.0.1:8000` e a plataforma
   abre junto com o widget, sem terminal.
3. Conversas, modelos locais, biblioteca de plugins, integrações,
   música, Code Studio e configurações vivem na própria plataforma.
4. Dados do usuário ficam na pasta de dados da MYRA; a memória de
   chat antiga é migrada por cópia, sem apagar o arquivo original.

Histórico: versões antigas usaram OpenWebUI em Docker; isso foi
removido. O histórico no Git permanece como registro.
