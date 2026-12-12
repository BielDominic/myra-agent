#!/usr/bin/env python3
"""Gerador CENTRAL da identidade visual oficial da MYRA.

Fonte unica: assets/brand/myra-logo-official.jpg.b64 — a imagem exata
enviada pelo fundador (M prateado de fita dobrada sobre quadrado preto
arredondado), com hash no manifesto assets/brand/manifest.json.
TODOS os icones derivam dela por redimensionamento (nunca redesenho):
PNGs Tauri/Windows, icon.ico, icon.icns, logo da interface, favicon
e logo dos docs.

Falha CLARO (exit != 0) se a fonte estiver ausente, invalida ou com
hash divergente — nunca gera placeholder/Tauri/Python/generico.
Grava src-tauri/icons/.myra-brand.json com o hash da fonte; o
build.rs confere esse selo e bloqueia build com icone velho.
"""
import base64
import hashlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "assets" / "brand"
MANIFEST = BRAND / "manifest.json"
ICONS = ROOT / "src-tauri" / "icons"
PNG_SIZES = {
    "32x32.png": 32, "128x128.png": 128, "128x128@2x.png": 256,
    "icon.png": 512, "Square30x30Logo.png": 30, "Square44x44Logo.png": 44,
    "Square71x71Logo.png": 71, "Square89x89Logo.png": 89,
    "Square107x107Logo.png": 107, "Square142x142Logo.png": 142,
    "Square150x150Logo.png": 150, "Square284x284Logo.png": 284,
    "Square310x310Logo.png": 310, "StoreLogo.png": 50,
}
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48),
             (64, 64), (128, 128), (256, 256)]


def falhar(msg):
    print(f"ERRO identidade MYRA: {msg}", file=sys.stderr)
    raise SystemExit(1)


def carregar_fonte_oficial():
    if not MANIFEST.exists():
        falhar(f"manifesto ausente: {MANIFEST}")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    fonte = ROOT / manifest["source_file"]
    if not fonte.exists():
        falhar(f"fonte oficial ausente: {fonte}")
    try:
        data = base64.b64decode(
            "".join(fonte.read_text(encoding="utf-8").split()),
            validate=True)
    except Exception as exc:
        falhar(f"fonte oficial invalida (base64): {exc}")
    sha = hashlib.sha256(data).hexdigest()
    if sha != manifest["sha256"]:
        falhar(f"hash da logo divergente: esperado "
               f"{manifest['sha256']}, obtido {sha}. "
               "Nao gerar icone de outra imagem.")
    try:
        from PIL import Image
    except ImportError:
        falhar("Pillow nao instalado; sem ele nao ha icone oficial. "
               "Instale as dependencias do projeto.")
    try:
        logo = Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception as exc:
        falhar(f"imagem oficial ilegivel: {exc}")
    if logo.width != logo.height or logo.width < 512:
        falhar(f"imagem oficial inesperada: {logo.size}")
    return logo, sha


def gerar(logo, sha):
    from PIL import Image
    ICONS.mkdir(parents=True, exist_ok=True)
    gerados = []
    for name, size in PNG_SIZES.items():
        logo.resize((size, size), Image.LANCZOS).save(ICONS / name)
        gerados.append(f"src-tauri/icons/{name}")
    logo.save(ICONS / "icon.ico", sizes=ICO_SIZES)
    gerados.append("src-tauri/icons/icon.ico")
    try:
        logo.resize((1024, 1024), Image.LANCZOS).save(ICONS / "icon.icns")
        gerados.append("src-tauri/icons/icon.icns")
    except Exception as exc:  # icns e best-effort fora do Mac
        print(f"aviso: icon.icns nao gerado ({exc})")
    for destino, size in [("src/assets/myra-logo.png", 512),
                          ("src/assets/favicon.png", 96),
                          ("docs/assets/myra-logo.png", 512)]:
        alvo = ROOT / destino
        alvo.parent.mkdir(parents=True, exist_ok=True)
        logo.resize((size, size), Image.LANCZOS).save(alvo)
        gerados.append(destino)
    # Variante clara: mesma geometria oficial, cores invertidas
    # (M preto sobre fundo branco) derivada da fonte, nunca redesenho.
    from PIL import ImageOps
    claro = ImageOps.invert(logo.convert("RGB")).convert("RGBA")
    claro.putalpha(logo.getchannel("A"))
    claro.resize((512, 512), Image.LANCZOS).save(
        ROOT / "src/assets/myra-logo-light.png")
    gerados.append("src/assets/myra-logo-light.png")
    logo.save(ROOT / "src/assets/favicon.ico", sizes=ICO_SIZES)
    gerados.append("src/assets/favicon.ico")
    # Selo conferido pelo build.rs: prova que os icones em disco
    # derivam da fonte oficial atual (nunca de identidade antiga).
    (ICONS / ".myra-brand.json").write_text(json.dumps(
        {"source_sha256": sha, "generated": gerados},
        indent=2) + "\n", encoding="utf-8")
    return gerados


def main():
    logo, sha = carregar_fonte_oficial()
    gerados = gerar(logo, sha)
    print(f"Icones oficiais MYRA gerados da fonte {sha[:12]}... "
          f"({len(gerados)} arquivos)")


if __name__ == "__main__":
    main()
