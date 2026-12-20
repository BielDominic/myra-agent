# tests package (FASE 26)

import os as _os
_os.environ.setdefault("MYRA_AUTH_MODE", "enforce")
_os.environ.setdefault("MYRA_LOCAL_TOKEN", "test-local-token-for-unittest-only")

# Diagnóstico CI: cada falha vira anotação do GitHub Actions
# (::error::), para o check mostrar QUAL teste falhou sem precisar
# abrir o log completo. Não altera resultado de nenhum teste.
if _os.environ.get("GITHUB_ACTIONS") == "true":
    import unittest as _unittest

    _orig_add_failure = _unittest.TextTestResult.addFailure
    _orig_add_error = _unittest.TextTestResult.addError
    _orig_add_unexpected = _unittest.TextTestResult.addUnexpectedSuccess

    def _annotate(kind, test, err=None):
        detail = ""
        if err is not None:
            detail = str(err[1])[:300].replace("\n", " ")
        print(f"::error title={kind}: {test.id()}::{detail}", flush=True)

    def _add_failure(self, test, err):
        _annotate("FAIL", test, err)
        return _orig_add_failure(self, test, err)

    def _add_error(self, test, err):
        _annotate("ERROR", test, err)
        return _orig_add_error(self, test, err)

    def _add_unexpected(self, test):
        _annotate("UNEXPECTED SUCCESS", test)
        return _orig_add_unexpected(self, test)

    _unittest.TextTestResult.addFailure = _add_failure
    _unittest.TextTestResult.addError = _add_error
    _unittest.TextTestResult.addUnexpectedSuccess = _add_unexpected
