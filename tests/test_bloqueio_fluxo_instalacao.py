# Bloqueio local (PIN/senha/biometria opcional), logout e fluxo de
# instalacao: boas-vindas -> termos -> setup -> login -> plataforma.
import asyncio
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def rd(p):
    return (ROOT / p).read_text(encoding="utf-8")


def test_bloqueio_pin_logout_desbloqueio_e_remocao():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["MYRA_DATA_DIR"] = tmp
        try:
            from tasks import local_lock as ll
            assert ll.status()["enabled"] is False
            assert ll.is_locked() is False
            st = ll.setup("pin", "1234")
            assert st["enabled"] and not st["locked"]
            salvo = (Path(tmp) / "local_lock.json").read_text()
            assert "1234" not in salvo  # so hash+salt
            # Logout trava; PIN errado nao abre; certo abre.
            assert ll.lock()["locked"] is True
            assert ll.is_locked() is True
            try:
                ll.unlock("9999")
                raise AssertionError("PIN errado aceito")
            except PermissionError:
                pass
            assert ll.unlock("1234")["locked"] is False
            # Trocar exige atual; remover exige atual.
            try:
                ll.setup("password", "segredo1", current="0000")
                raise AssertionError("troca sem atual aceita")
            except PermissionError:
                pass
            ll.setup("password", "segredo1", current="1234",
                     auto_lock_minutes=15)
            assert ll.status()["auto_lock_minutes"] == 15
            try:
                ll.remove("errada")
                raise AssertionError("remocao sem atual aceita")
            except PermissionError:
                pass
            assert ll.remove("segredo1")["enabled"] is False
        finally:
            os.environ.pop("MYRA_DATA_DIR", None)


def test_validacao_e_espera_apos_tentativas():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["MYRA_DATA_DIR"] = tmp
        try:
            from tasks import local_lock as ll
            for kind, secret in (("pin", "12"), ("pin", "abcd"),
                                 ("password", "curta")):
                try:
                    ll.setup(kind, secret)
                    raise AssertionError(f"{kind}/{secret} aceito")
                except ValueError:
                    pass
            ll.setup("pin", "4321")
            ll.lock()
            for _ in range(5):
                try:
                    ll.unlock("0000")
                except PermissionError:
                    pass
            assert ll.status()["retry_after_seconds"] > 0
            try:
                ll.unlock("4321")  # mesmo certo, espera vale
                raise AssertionError("desbloqueou durante a espera")
            except PermissionError as exc:
                assert "aguarde" in str(exc)
        finally:
            os.environ.pop("MYRA_DATA_DIR", None)


def test_biometria_opcional_e_honesta():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["MYRA_DATA_DIR"] = tmp
        try:
            from tasks import local_lock as ll
            ll.setup("pin", "1234", biometric_enabled=True)
            st = ll.status()
            if st["biometric_method"] is None:
                # Sem verificador no SO: nao finge biometria.
                assert st["biometric_enabled"] is False
                try:
                    ll.unlock_biometric()
                    raise AssertionError("biometria falsa aceita")
                except PermissionError:
                    pass
            fonte = rd("tasks/local_lock.py")
            assert "UserConsentVerifier" in fonte  # Windows Hello
            assert "LocalAuthentication" in fonte   # Touch ID
            assert "fprintd-verify" in fonte        # Linux
        finally:
            os.environ.pop("MYRA_DATA_DIR", None)


def test_middleware_bloqueado_responde_423():
    with tempfile.TemporaryDirectory() as tmp:
        _antigos = {k: os.environ.get(k)
                    for k in ("MYRA_DATA_DIR", "MYRA_LOCAL_TOKEN")}
        os.environ["MYRA_DATA_DIR"] = tmp
        os.environ["MYRA_LOCAL_TOKEN"] = "t" * 40
        try:
            from tasks import local_lock as ll
            from tasks.local_auth import LocalAuthMiddleware
            ll.setup("pin", "1234")
            ll.lock()
            respostas = []

            async def app(scope, receive, send):
                respostas.append(200)

            async def chamar(path):
                enviados = []

                async def send(msg):
                    enviados.append(msg)
                scope = {"type": "http", "method": "GET", "path": path,
                         "headers": [(b"authorization",
                                      b"Bearer " + b"t" * 40)]}
                await LocalAuthMiddleware(app)(scope, None, send)
                return enviados[0]["status"] if enviados else 200

            assert asyncio.run(chamar("/tasks/history")) == 423
            assert asyncio.run(chamar("/lock/status")) == 200
            assert asyncio.run(chamar("/health")) == 200
            ll.unlock("1234")
            assert asyncio.run(chamar("/tasks/history")) == 200
        finally:
            # Restaurar, nunca apagar: apagar MYRA_LOCAL_TOKEN
            # contaminava todos os testes seguintes com 401.
            for _k, _v in _antigos.items():
                if _v is None:
                    os.environ.pop(_k, None)
                else:
                    os.environ[_k] = _v


def test_fluxo_instalacao_ordem_e_termos_sem_pular():
    fluxo = rd("src/install-flow.js")
    ordem = [fluxo.index(x) for x in (
        "function passoTermos", "function passoSetup",
        "function passoLogin", "function passoBoasVindas")]
    assert ordem == sorted(ordem)
    assert "Agora não" in fluxo  # login opcional
    assert "/terms/accept" in fluxo and "/onboarding/complete" in fluxo
    assert "/lock/setup" in fluxo
    # Termos: botao so habilita com aceite marcado, sem fechar/pular.
    assert "data-required" in fluxo
    desktop = rd("src/desktop.html")
    assert "install-flow.js" in desktop and "local-lock.js" in desktop
    assert "desktop-welcome.js" not in desktop  # sem popup duplicado
    assert "local-lock.js" in rd("src/index.html")  # widget tambem
    # Backend: setup nao conclui sem aceite de termos.
    assert "aceite os termos antes" in rd("tasks/routes_identity.py")
    lock_js = rd("src/local-lock.js")
    assert "Bloquear agora (logout)" in lock_js
    assert "Usar biometria" in lock_js
