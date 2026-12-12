from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def test_code_panel_reads_painel_and_real_state():
    js=(ROOT/"src/desktop-platform.js").read_text(encoding="utf-8")
    assert "d.painel" in js and "em curso" in js

def test_no_hardcoded_owner_repo_in_desktop():
    js=(ROOT/"src/desktop.js").read_text(encoding="utf-8")
    assert "BielDominic/myra-agent" not in js

def test_cognitive_routes_exist_and_interval():
    import agent
    from fastapi.testclient import TestClient
    from tasks.local_auth import get_or_create_local_token
    c=TestClient(agent.app,raise_server_exceptions=False)
    h={"Authorization":"Bearer "+get_or_create_local_token()}
    r=c.post("/cognitive/schedules",headers=h,json={"name":"t","prompt":"p","interval_seconds":21600})
    assert r.status_code==200
    sid=r.json()["schedule"]["id"]
    lst=c.get("/cognitive/schedules",headers=h).json()["schedules"]
    item=[x for x in lst if str(x["id"])==str(sid)][0]
    assert item["interval_seconds"]==21600
    assert c.post(f"/cognitive/schedules/{sid}/toggle",headers=h,json={"enabled":False}).status_code==200
    assert c.get(f"/cognitive/schedules/{sid}/runs",headers=h).status_code==200
    assert c.delete(f"/cognitive/schedules/{sid}",headers=h).status_code==200


def test_tauri_invoke_never_extracted_from_context():
    for name in ("desktop-platform.js", "desktop.js"):
        js = (ROOT / "src" / name).read_text(encoding="utf-8")
        assert "const invoke = () =>" not in js
        assert "const invoke=window.__TAURI__" not in js
        assert "const inv = invoke()" not in js
    js = (ROOT / "src/desktop-platform.js").read_text(encoding="utf-8")
    assert 'window.__TAURI__.core.invoke("get_local_token")' in js
