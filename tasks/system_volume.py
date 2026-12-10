# -*- coding: utf-8 -*-
"""Volume REAL do sistema (Windows/macOS/Linux), bidirecional + mute.

Windows: Core Audio (IAudioEndpointVolume) via ctypes, sem dependência.
macOS: osascript (get/set volume). Linux: pactl/amixer quando existem.
Sem suporte: estado honesto, nunca finge que mudou.
"""
from __future__ import annotations

import platform
import re
import subprocess


def _run(cmd, timeout=10):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


# ------------------------------------------------------------------ macOS
def _mac_get():
    out = _run(["osascript", "-e",
                "get volume settings"]).stdout
    vol = re.search(r"output volume:(\d+)", out)
    muted = "output muted:true" in out
    return {"volume": int(vol.group(1)) if vol else None, "muted": muted,
            "suportado": bool(vol), "plataforma": "macos"}


def _mac_set(volume=None, muted=None):
    if volume is not None:
        _run(["osascript", "-e", f"set volume output volume {int(volume)}"])
    if muted is not None:
        _run(["osascript", "-e",
              f"set volume {'with' if muted else 'without'} output muted"])
    return _mac_get()


# ---------------------------------------------------------------- Windows
def _win_endpoint():
    """IAudioEndpointVolume do dispositivo padrão via COM (ctypes)."""
    import ctypes
    from ctypes import POINTER, byref, c_float, c_int, c_void_p
    from ctypes.wintypes import BOOL, DWORD, LPCWSTR

    ole32 = ctypes.windll.ole32
    ole32.CoInitialize(None)

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", DWORD), ("Data2", ctypes.c_ushort),
                    ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

    def guid(s):
        parts = s.strip("{}").split("-")
        data4 = bytes.fromhex(parts[3] + parts[4])
        return GUID(int(parts[0], 16), int(parts[1], 16),
                    int(parts[2], 16), (ctypes.c_ubyte * 8)(*data4))

    clsid = guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}")   # MMDeviceEnumerator
    iid_enum = guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    iid_vol = guid("{5CDF2C82-841E-4546-9722-0CF74078229A}")  # IAudioEndpointVolume
    enumerator = c_void_p()
    hr = ole32.CoCreateInstance(byref(clsid), None, 1, byref(iid_enum),
                                byref(enumerator))
    if hr != 0 or not enumerator:
        raise OSError("MMDeviceEnumerator indisponível")

    def vcall(obj, index, restype, *argtypes):
        vtable = ctypes.cast(obj, POINTER(c_void_p))[0]
        fn = ctypes.cast(ctypes.cast(vtable, POINTER(c_void_p))[index],
                         ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes))
        return fn

    device = c_void_p()
    # IMMDeviceEnumerator::GetDefaultAudioEndpoint(eRender=0, eConsole=0)
    hr = vcall(enumerator, 4, c_int, c_int, c_int, POINTER(c_void_p))(
        enumerator, 0, 0, byref(device))
    if hr != 0 or not device:
        raise OSError("dispositivo de áudio padrão não encontrado")
    endpoint = c_void_p()
    # IMMDevice::Activate(iid, CLSCTX_ALL=23, params, out)
    hr = vcall(device, 3, c_int, POINTER(GUID), DWORD, c_void_p,
               POINTER(c_void_p))(device, byref(iid_vol), 23, None,
                                  byref(endpoint))
    if hr != 0 or not endpoint:
        raise OSError("IAudioEndpointVolume indisponível")
    return endpoint, vcall, (c_float, BOOL)


def _win_get():
    endpoint, vcall, (c_float, BOOL) = _win_endpoint()
    import ctypes
    from ctypes import byref
    scalar, muted = c_float(), BOOL()
    # IAudioEndpointVolume: 9=SetMasterVolumeLevelScalar,
    # 10=GetMasterVolumeLevelScalar, 14=SetMute, 15=GetMute
    hr = vcall(endpoint, 10, ctypes.c_int, ctypes.POINTER(c_float))(
        endpoint, byref(scalar))
    if hr != 0:
        raise OSError("GetMasterVolumeLevelScalar falhou")
    hr = vcall(endpoint, 15, ctypes.c_int, ctypes.POINTER(BOOL))(
        endpoint, byref(muted))
    if hr != 0:
        raise OSError("GetMute falhou")
    return {"volume": round(scalar.value * 100), "muted": bool(muted.value),
            "suportado": True, "plataforma": "windows"}


def _win_set(volume=None, muted=None):
    endpoint, vcall, (c_float, BOOL) = _win_endpoint()
    import ctypes
    if volume is not None:
        vcall(endpoint, 9, ctypes.c_int, c_float, ctypes.c_void_p)(
            endpoint, c_float(max(0, min(100, volume)) / 100.0), None)
    if muted is not None:
        vcall(endpoint, 14, ctypes.c_int, BOOL, ctypes.c_void_p)(
            endpoint, BOOL(bool(muted)), None)
    return _win_get()


# ------------------------------------------------------------------ Linux
def _linux_get():
    out = _run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"]).stdout
    mute = _run(["pactl", "get-sink-mute", "@DEFAULT_SINK@"]).stdout
    vol = re.search(r"(\d+)%", out)
    return {"volume": int(vol.group(1)) if vol else None,
            "muted": "yes" in mute.lower(), "suportado": bool(vol),
            "plataforma": "linux"}


def _linux_set(volume=None, muted=None):
    if volume is not None:
        _run(["pactl", "set-sink-volume", "@DEFAULT_SINK@",
              f"{int(volume)}%"])
    if muted is not None:
        _run(["pactl", "set-sink-mute", "@DEFAULT_SINK@",
              "1" if muted else "0"])
    return _linux_get()


def get_volume():
    sistema = platform.system()
    try:
        if sistema == "Darwin":
            return _mac_get()
        if sistema == "Windows":
            return _win_get()
        return _linux_get()
    except Exception as exc:
        return {"volume": None, "muted": False, "suportado": False,
                "plataforma": sistema.lower(),
                "erro": f"volume do sistema indisponível ({type(exc).__name__})"}


def set_volume(volume=None, muted=None):
    if volume is not None:
        volume = max(0, min(100, int(volume)))
    sistema = platform.system()
    try:
        if sistema == "Darwin":
            return _mac_set(volume, muted)
        if sistema == "Windows":
            return _win_set(volume, muted)
        return _linux_set(volume, muted)
    except Exception as exc:
        return {"volume": None, "muted": False, "suportado": False,
                "plataforma": sistema.lower(),
                "erro": f"não consegui mudar o volume ({type(exc).__name__})"}
