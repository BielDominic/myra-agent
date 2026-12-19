import pathlib, re
ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT/"src/widget-design.js").read_text(encoding="utf-8")
MAIN = (ROOT/"src/main.js").read_text(encoding="utf-8")
CSS = (ROOT/"src/widget-design.css").read_text(encoding="utf-8")

def test_activity_labels_and_colors():
    for label in ["Navegando","Clicando","Digitando","Lendo página","Aguardando","Erro","Concluído"]:
        assert label in JS
    for cor in ["#60a5fa","#a78bfa","#22d3ee","#2dd4bf","#facc15","#f87171","#34d399"]:
        assert cor in JS

def test_classify_real_tools():
    for tool in ["browser_click_text","browser_type_text","browser_read_page","browser_new_tab","browser_wait"]:
        assert tool.split("_")[1] in JS  # click/type/read/new_tab/wait patterns
    assert "classifyActivity" in JS and "myraActivityReflect" in JS

def test_main_hooks_reflect_and_friendly_tool():
    assert "myraActivityReflect(task)" in MAIN
    assert "act.label" in MAIN

def test_css_compact_and_chip():
    assert "widget-activity-chip" in CSS
    assert 'data-activity' in CSS and "--activity-cor" in CSS

def test_no_tdz_timer_activity():
    # syncState referencia timer/activity: declarados antes do uso
    assert JS.index("let activity=null, timer=null;") < JS.index("const syncState")
