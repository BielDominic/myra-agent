#!/usr/bin/env python3
"""Embute o ícone oficial MYRA num .exe Windows (UpdateResource).

O backend é uma cópia do pythonw.exe (MyraBackend.exe): sem isto, o
ícone embutido continua sendo o do Python e a barra de tarefas mostra
Python. Uso: python scripts/embed_icon.py <exe> <icon.ico>
"""
import struct
import sys
from pathlib import Path

RT_ICON = 3
RT_GROUP_ICON = 14
LANG_NEUTRAL = 0


def embed(exe: Path, ico: Path) -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    data = ico.read_bytes()
    reserved, tipo, count = struct.unpack_from("<HHH", data, 0)
    if reserved != 0 or tipo != 1 or count == 0:
        raise ValueError("icon.ico inválido")
    entries = []
    for i in range(count):
        entry = data[6 + i * 16: 6 + (i + 1) * 16]
        size, offset = struct.unpack_from("<II", entry, 8)
        entries.append((entry[:12], data[offset:offset + size]))
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.BeginUpdateResourceW(str(exe), False)
    if not handle:
        raise OSError("BeginUpdateResource falhou")
    try:
        group = struct.pack("<HHH", 0, 1, count)
        for i, (header, image) in enumerate(entries):
            icon_id = i + 1
            if not kernel32.UpdateResourceW(
                    handle, RT_ICON, icon_id, LANG_NEUTRAL,
                    image, len(image)):
                raise OSError("UpdateResource RT_ICON falhou")
            group += header + struct.pack("<H", icon_id)
        if not kernel32.UpdateResourceW(
                handle, RT_GROUP_ICON, 1, LANG_NEUTRAL, group, len(group)):
            raise OSError("UpdateResource RT_GROUP_ICON falhou")
    except Exception:
        kernel32.EndUpdateResourceW(handle, True)
        raise
    if not kernel32.EndUpdateResourceW(handle, False):
        raise OSError("EndUpdateResource falhou")
    return True


if __name__ == "__main__":
    exe, ico = Path(sys.argv[1]), Path(sys.argv[2])
    print("ícone oficial embutido em", exe if embed(exe, ico) else "(não-Windows, nada feito)")
