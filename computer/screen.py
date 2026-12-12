"""
Screen Capture - tira screenshot via mss (import preguiçoso).

No macOS, capturar a tela exige permissão de Gravação de Tela para o
processo que roda a Myra; sem ela o mss falha e devolvemos erro honesto
em vez de derrubar o backend no arranque.
"""
import datetime
import os
import sys
from pathlib import Path


def _screenshots_dir() -> Path:
    configured = os.environ.get("MYRA_SCREENSHOTS_DIR", "").strip()
    if configured:
        return Path(configured).expanduser()
    try:
        from tasks.user_data import data_dir
        return data_dir() / "screenshots"
    except Exception:
        return Path.home() / ".local" / "share" / "myra" / "screenshots"


SCREENSHOTS_DIR = str(_screenshots_dir())


def screenshot(salvar: bool = True) -> dict:
    """Tira screenshot da tela inteira. Retorna o caminho do arquivo."""
    try:
        import mss
        os.makedirs(SCREENSHOTS_DIR, exist_ok=True)
        with mss.mss() as sct:
            monitor = sct.monitors[1]
            img = sct.grab(monitor)

        if salvar:
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            caminho = os.path.join(SCREENSHOTS_DIR, f"screen_{timestamp}.png")
            mss.tools.to_png(img.rgb, img.size, output=caminho)
            return {"status": "ok", "result": f"Screenshot salvo em {caminho}", "path": caminho}
        else:
            return {"status": "ok", "result": "Screenshot tirado (nao salvo)"}
    except Exception as e:
        hint = (" No macOS, conceda Gravação de Tela ao Terminal/Python em "
                "Ajustes do Sistema > Privacidade e Segurança > Gravação de Tela."
                if sys.platform == "darwin" else "")
        return {"status": "erro", "result": f"{type(e).__name__}: {e}{hint}"}
