# Linha de base de testes

Data: 2026-12-09. Base: `main` em `1d321c8cb5de9049b5fa22dce06d9273e8ebb6d7`.

Ambiente Linux, Python 3.12.3, dependências core instaladas em ambiente isolado, sem dependências pesadas de visão e sem desktop Windows:

```text
python -m unittest discover -s tests -t .
Ran 787 tests
FAILED (errors=27, skipped=94, expected failures=46)
```

Os 27 erros concentram-se em imports de desktop/Windows ausentes ou incompatíveis neste Linux. Esta linha de base não substitui a CI Windows nem o checklist manual no computador do Gabriel. Nenhum PR da sprint pode reduzir o conjunto que passava sem justificativa e teste equivalente.
