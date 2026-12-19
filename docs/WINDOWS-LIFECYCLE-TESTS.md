# MYRA Desktop — inicialização, atalhos e ciclo de vida do Widget

Arquitetura: um único processo Tauri. `desktop` = MYRA Desktop, `main` =
widget flutuante, `overlay` = overlay visual. O widget **não** é processo
independente; o ciclo de vida é gerido centralmente em
`src-tauri/src/lib.rs` (`on_window_event`, `shutdown_app`,
`ensure_backend`, instância única em 127.0.0.1:47831).

Causas concretas corrigidas (0.26.14):

1. Fechar o Desktop fazia `prevent_close` + `hide` — widget e processo
   ficavam vivos/invisíveis. Agora X fecha widget+overlay, encerra o
   backend **gerenciado por esta instância** e sai.
2. Sem instância única: abrir repetidamente criava processos/janelas.
   Agora a 2ª abertura pede à instância existente para mostrar
   Desktop+widget e sai.
3. Backend spawnado sem registo, com consola e sem verificar duplicados.
   Agora: health-check antes, `pythonw` + `CREATE_NO_WINDOW`, filho
   registado e encerrado só se foi esta instância que o iniciou.
4. `get_task_status`/`cancel_task` chamavam PowerShell. Agora HTTP directo.
5. Atalho do instalador apontava para `Myra.bat` (terminal + ícone
   genérico) e nem incluía o executável. Agora inclui `myra-widget.exe`,
   atalhos Desktop/Menu Iniciar directos ao GUI com `icon.ico`, na pasta
   da instalação existente (`%LOCALAPPDATA%\Programs\MYRA`).
6. Minimizar o Desktop recolhe o widget; restaurar traz de volta conforme
   autostart/toggle.

Reparar atalhos já existentes (Desktop, Menu Iniciar, barra de tarefas):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\reparar-atalhos-windows.ps1 -LimparCacheIcones
```

## Testes reais obrigatórios no Windows (a executar na máquina do Gabriel)

Não foram executados aqui (sem Windows): registar resultado e capturas.

1. Abrir pelo atalho da barra de tarefas: interface e widget aparecem.
2. Fechar a interface pelo X: widget também fecha; sem processo órfão
   (`Get-Process myra-widget` vazio; backend gerenciado encerrado).
3. Abrir novamente pelo atalho: interface e widget voltam.
4. Minimizar a interface: widget recolhe.
5. Restaurar a interface: widget volta (se autostart/toggle ligado).
6. Encerrar completamente: nenhum processo órfão permanece.
7. Abrir repetidamente (5x): uma só instância, janela vem à frente.
8. Reiniciar o Windows e repetir 1–3.
9. Nenhum PowerShell/CMD/terminal aparece em nenhum passo.
10. Ícone oficial nos atalhos e na barra de tarefas.

Dados, configurações, token local e integrações são preservados: nenhuma
alteração apaga `%LOCALAPPDATA%\MYRA` nem cria outra instalação.
