"""
Computer Controller - controla mouse e teclado via pyautogui.

O import do pyautogui é preguiçoso: no macOS ele exige permissão de
Acessibilidade e no Linux um display; importar no arranque derrubava o
backend inteiro nessas plataformas. Sem pyautogui utilizável, cada ação
devolve erro honesto e o resto da Myra continua a funcionar.
"""
import sys
import time

# Seam de teste/compatibilidade: preenchido no 1º uso real.
pyautogui = None


def _load_pyautogui():
    global pyautogui
    if pyautogui is None:
        import pyautogui as _real
        _real.FAILSAFE = True
        _real.PAUSE = 0.1
        pyautogui = _real
    return pyautogui


def _unavailable(exc):
    hint = (" No macOS, conceda Acessibilidade ao Terminal/Python em "
            "Ajustes do Sistema > Privacidade e Segurança > Acessibilidade."
            if sys.platform == "darwin" else "")
    return {"status": "erro",
            "result": f"Controle de mouse/teclado indisponível nesta máquina "
                      f"({type(exc).__name__}: {exc}).{hint}"}


def move_mouse(x: int, y: int, duration: float = 0.3) -> dict:
    """Move o mouse para (x, y) com animacao suave."""
    try:
        _load_pyautogui().moveTo(x, y, duration=duration)
        return {"status": "ok", "result": f"Mouse movido para ({x}, {y})"}
    except Exception as e:
        return _unavailable(e)


def click(x: int = None, y: int = None, button: str = "left") -> dict:
    """Clica em (x, y) ou na posicao atual."""
    try:
        if x is not None and y is not None:
            _load_pyautogui().moveTo(x, y, duration=0.2)
        _load_pyautogui().click(button=button)
        return {"status": "ok", "result": f"Clique {button} em ({x}, {y})"}
    except Exception as e:
        return _unavailable(e)


def double_click(x: int = None, y: int = None) -> dict:
    """Duplo clique em (x, y)."""
    try:
        if x is not None and y is not None:
            _load_pyautogui().moveTo(x, y, duration=0.2)
        _load_pyautogui().doubleClick()
        return {"status": "ok", "result": f"Duplo clique em ({x}, {y})"}
    except Exception as e:
        return _unavailable(e)


def right_click(x: int = None, y: int = None) -> dict:
    """Clique direito em (x, y)."""
    try:
        if x is not None and y is not None:
            _load_pyautogui().moveTo(x, y, duration=0.2)
        _load_pyautogui().rightClick()
        return {"status": "ok", "result": f"Clique direito em ({x}, {y})"}
    except Exception as e:
        return _unavailable(e)


def type_text(text: str, interval: float = 0.02) -> dict:
    """Digita texto."""
    try:
        _load_pyautogui().write(text, interval=interval)
        return {"status": "ok", "result": f"Texto digitado: {text[:50]!r}"}
    except Exception as e:
        return _unavailable(e)


def press_key(key: str) -> dict:
    """Pressiona uma tecla (ex: 'enter', 'tab', 'esc')."""
    try:
        _load_pyautogui().press(key)
        return {"status": "ok", "result": f"Tecla pressionada: {key}"}
    except Exception as e:
        return _unavailable(e)


def hotkey(*keys: str) -> dict:
    """Pressiona combinacao de teclas (ex: 'ctrl', 'c')."""
    try:
        _load_pyautogui().hotkey(*keys)
        return {"status": "ok", "result": f"Hotkey: {'+'.join(keys)}"}
    except Exception as e:
        return _unavailable(e)


def scroll(amount: int) -> dict:
    """Rola a tela (positivo = cima, negativo = baixo)."""
    try:
        _load_pyautogui().scroll(amount)
        return {"status": "ok", "result": f"Scroll: {amount}"}
    except Exception as e:
        return _unavailable(e)
