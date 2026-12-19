from pathlib import Path
from tasks import reliability, intent_router

def test_plain_error_retry_and_secret_redacted():
    r=reliability.plain_error("connection refused token=abc123")
    assert r["retryable"] and "abc123" not in r["detail"]
    assert "tente de novo" in r["message"]
    assert reliability.plain_error("401 unauthorized","en")["action"]=="connect_or_grant"

def test_light_mode_profile():
    assert reliability.light_mode_profile(False)["animations"] is True
    p=reliability.light_mode_profile(True)
    assert p["animations"] is False and p["poll_interval_s"]>2

def test_new_user_check_repo_clean():
    root=Path(__file__).resolve().parent.parent
    assert reliability.new_user_check(root)["ok"]

def test_platform_intents_are_actions_not_denials():
    for q in ["oculte o widget","troque o idioma para inglês",
              "abra o Code Studio","crie um plano multiagentes",
              "toque música no Spotify","instale um plugin da biblioteca",
              "gere um PDF","faça um diagnóstico de suporte"]:
        assert intent_router.is_explicit_action(q), q
    assert not intent_router.is_explicit_action("como funciona o Google?")
