# -*- coding: utf-8 -*-
"""Configurações locais do widget espelhadas na pasta de dados.

O localStorage do WebView pode ser limpo numa atualização ou
reinstalação; a pasta de dados (``user_data.data_dir()``) não é
tocada pelo updater. O frontend migra o que já existe para cá e
restaura daqui ao abrir, então tema, compacto, fundo, música,
idioma e demais preferências sobrevivem à atualização.
"""
from __future__ import annotations

import json

ALLOWED_KEYS = {
    "myra-theme", "myra-sound", "myra-compact", "myra-dnd",
    "myra-ontop", "myra-gpu-monitor", "myra-opacity", "myra-lang",
    "myra-fundo", "myra-music-compacto-modo",
    "myra-music-fonte-predominante", "myra-widget-autostart",
    "myra-settings-scope", "myra-borda-pos",
}
_MAX_VALUE = 524288


def _path():
    from tasks import user_data
    return user_data.data_dir() / "widget_local_settings.json"


def load() -> dict:
    try:
        raw = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items()
            if k in ALLOWED_KEYS and isinstance(v, str)
            and len(v) <= _MAX_VALUE}


def save(values: dict) -> dict:
    """Merge parcial: chave com None remove; resto é preservado."""
    current = load()
    for key, value in (values or {}).items():
        if key not in ALLOWED_KEYS:
            continue
        if value is None:
            current.pop(key, None)
        elif isinstance(value, str) and len(value) <= _MAX_VALUE:
            current[key] = value
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(current, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    tmp.replace(path)
    return current
