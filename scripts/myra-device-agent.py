#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Agente da ponte de aparelhos: roda no outro aparelho do usuário.

Uso: python3 myra-device-agent.py --host http://IP-DA-MYRA:8000 --codigo 123456
Pareia uma vez (token guardado local, 0600), depois busca eventos
(clipboard/mouse/teclado) e aplica com o que existir na máquina:
clipboard via pbcopy/xclip/clip; mouse/teclado via pyautogui se
instalado — sem ele, diz honestamente e não finge.
"""
import argparse, json, os, platform, subprocess, sys, time
import urllib.request
from pathlib import Path

CFG = Path.home() / ".myra-device-agent.json"

def post(host, path, payload):
    req = urllib.request.Request(host.rstrip("/") + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode() or "{}")

def clipboard(texto):
    sistema = platform.system()
    cmd = (["pbcopy"] if sistema == "Darwin" else
           ["clip"] if sistema == "Windows" else ["xclip", "-selection", "clipboard"])
    subprocess.run(cmd, input=texto.encode(), check=True)

def aplicar(evento):
    tipo, dados = evento.get("tipo"), evento.get("dados") or {}
    if tipo == "clipboard_text":
        clipboard(str(dados.get("texto", ""))); return "clipboard aplicado"
    try:
        import pyautogui
    except ImportError:
        return "sem pyautogui neste aparelho: mouse/teclado não aplicados"
    if tipo == "mouse_move":
        pyautogui.moveTo(int(dados.get("x", 0)), int(dados.get("y", 0)))
    elif tipo == "mouse_click":
        pyautogui.click(button=str(dados.get("botao", "left")))
    elif tipo == "mouse_scroll":
        pyautogui.scroll(int(dados.get("delta", 0)))
    elif tipo == "key":
        pyautogui.press(str(dados.get("tecla", "")))
    else:
        return "evento ignorado: " + str(tipo)
    return tipo + " aplicado"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True)
    ap.add_argument("--codigo", default="")
    args = ap.parse_args()
    cfg = {}
    if CFG.exists():
        cfg = json.loads(CFG.read_text(encoding="utf-8"))
    if args.codigo or not cfg.get("device_id"):
        if not args.codigo:
            sys.exit("primeira vez: passe --codigo gerado na Myra")
        r = post(args.host, "/devices/pair", {"codigo": args.codigo})
        if not r.get("ok"):
            sys.exit("pareamento recusado: " + str(r.get("erro")))
        cfg = {"device_id": r["device_id"], "token": r["token"]}
        CFG.write_text(json.dumps(cfg), encoding="utf-8")
        try: CFG.chmod(0o600)
        except OSError: pass
        print("pareado:", cfg["device_id"])
    print("agente ligado; Ctrl+C para parar")
    while True:
        try:
            r = post(args.host, "/devices/poll", cfg)
            if not r.get("ok"):
                sys.exit("acesso revogado ou inválido; pareie de novo")
            for evento in r.get("eventos") or []:
                print(aplicar(evento))
        except KeyboardInterrupt:
            return
        except Exception as exc:
            print("sem ligação, tentando de novo:", exc)
        time.sleep(1)

if __name__ == "__main__":
    main()
