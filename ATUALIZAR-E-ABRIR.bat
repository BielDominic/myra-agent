@echo off
rem Myra - duplo clique: atualiza (pull main sem perder alteracoes),
rem recompila o widget se a interface mudou e abre backend + widget.
powershell.exe -WindowStyle Hidden -ExecutionPolicy Bypass -File "%~dp0scripts\atualizar_e_abrir.ps1" %*
