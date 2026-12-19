"""
Windows - lista janelas abertas via pygetwindow.

Só Windows: importar pygetwindow/ctypes.windll no macOS/Linux derrubava
o backend inteiro no arranque (era uma das razões de a Myra não instalar/
arrancar no MacBook). Fora do Windows, as funções devolvem erro honesto.
"""
import ctypes
import sys
from ctypes import wintypes

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    # pygetwindow e dependencia desktop OPCIONAL (requirements-vision):
    # importar incondicionalmente derrubava o backend inteiro num venv
    # limpo so com requirements-test/core. Sem ele, as funcoes devolvem
    # erro honesto; focar janela continua via ctypes/user32.
    try:
        import pygetwindow as gw
    except Exception:  # pragma: no cover - Windows sem a dependencia
        gw = None
    user32 = ctypes.windll.user32
else:  # pragma: no cover - exercitado via mock nos testes
    gw = None
    user32 = None


def _sem_pygetwindow():
    return {"status": "erro",
            "result": "Dependencia opcional pygetwindow nao instalada; "
                      "instale requirements/requirements-vision.txt para "
                      "listar janelas por titulo."}


def _not_windows():
    return {"status": "erro",
            "result": "Listar/focar janelas por título é uma função do Windows; "
                      "nesta plataforma ainda não há equivalente ligado."}


# Constantes do Windows
SW_RESTORE = 9
SW_SHOW = 5
SW_MINIMIZE = 6


def get_windows() -> dict:
    """Retorna lista de janelas abertas (titulo)."""
    try:
        if not IS_WINDOWS and gw is None and user32 is None:
            return _not_windows()
        if gw is None:
            return _sem_pygetwindow()
        titulos = [w.title for w in gw.getAllWindows() if w.title.strip()]
        return {"status": "ok", "result": titulos}
    except Exception as e:
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


def get_active_window() -> dict:
    """Retorna o titulo da janela ativa."""
    try:
        if not IS_WINDOWS and gw is None and user32 is None:
            return _not_windows()
        if gw is None:
            return _sem_pygetwindow()
        w = gw.getActiveWindow()
        return {"status": "ok", "result": w.title if w else "Nenhuma"}
    except Exception as e:
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}


def _focus_by_title_ctypes(titulo: str) -> bool:
    """
    Foca uma janela usando a API nativa do Windows (mais robusto que pygetwindow).
    Retorna True se conseguiu focar.
    """
    encontrada_hwnd = [None]

    # Callback pra cada janela
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def enum_callback(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True

        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return True

        buff = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buff, length + 1)
        titulo_janela = buff.value

        if titulo.lower() in titulo_janela.lower():
            encontrada_hwnd[0] = hwnd
            return False  # para a enumeracao

        return True

    user32.EnumWindows(WNDENUMPROC(enum_callback), 0)

    hwnd = encontrada_hwnd[0]
    if hwnd is None:
        return False

    # Se minimizada, restaura
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)

    # Traz pra frente
    user32.ShowWindow(hwnd, SW_SHOW)
    user32.SetForegroundWindow(hwnd)
    return True


def focus_window(titulo: str) -> dict:
    """Foca uma janela pelo titulo (parcial). Usa API nativa do Windows."""
    try:
        if not IS_WINDOWS and gw is None and user32 is None:
            return _not_windows()
        if _focus_by_title_ctypes(titulo):
            return {"status": "ok", "result": f"Janela focada: {titulo}"}

        # Fallback: tenta com pygetwindow (se instalado)
        if gw is None:
            return {"status": "erro", "result": f"Janela nao encontrada: {titulo}"}
        try:
            janelas = gw.getWindowsWithTitle(titulo)
            if not janelas:
                return {"status": "erro", "result": f"Janela nao encontrada: {titulo}"}
            janela = janelas[0]
            if janela.isMinimized:
                janela.restore()
            janela.activate()
            return {"status": "ok", "result": f"Janela focada (fallback): {janela.title}"}
        except Exception as e2:
            return {"status": "erro", "result": f"Janela nao encontrada: {titulo} ({type(e2).__name__})"}
    except Exception as e:
        return {"status": "erro", "result": f"{type(e).__name__}: {e}"}