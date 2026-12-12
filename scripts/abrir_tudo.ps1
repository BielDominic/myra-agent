# Myra - abrir backend + widget ATUALIZADO (sem pull).
# Antes este script abria direto o .exe antigo compilado, cuja interface
# embutida nao atualiza com git pull. Agora delega para
# atualizar_e_abrir.ps1 -SemPull, que recompila o widget se src/ mudou,
# para os processos antigos com seguranca e espera o backend responder.
& "$PSScriptRoot\atualizar_e_abrir.ps1" -SemPull
