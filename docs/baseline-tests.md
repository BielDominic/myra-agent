# Linha de base de testes

Atualizado: 2026-12-12, após a auditoria Windows e as correções da
branch `fix/auditoria-windows-20261212` (base `a5e49cb`, 0.26.43).

Caminho documentado no README, em venv limpo só com
`requirements/requirements-test.txt` (sem dependências desktop
pesadas; imports desktop são preguiçosos/protegidos):

```text
python -m pytest -q
1759 passed, 15 skipped, 48 xfailed (Linux, Python 3.12)

python -m unittest discover -s tests -t .
Ran 1276 tests — OK (skipped=15, expected failures=48)
```

Antes das correções: pytest completo tinha 337 falhas no Windows
(334 no Linux), sobretudo 401 por poluição de estado de autenticação
entre testes, e a coleta rebentava sem `pygetwindow`. O unittest
oficial tinha 1 falha (finalização sem evidência). A CI Windows
continua a ser a referência para imports de plataforma; testes que
precisam de bash/WSL ou de hardware real fazem skip honesto quando o
ambiente não os suporta.
