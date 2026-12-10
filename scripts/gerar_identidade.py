# -*- coding: utf-8 -*-
"""Gera ícones/favicons da identidade MYRA (M branco/prateado sobre preto).

Fonte: imagem da identidade atual (2026-12-09), guardada em
src/assets/myra-logo-source.jpg. Recorta o quadrado arredondado e gera
todos os tamanhos do widget (Tauri), do chat (favicons) e dos docs.
Só preto/branco/prata — nenhuma cor da identidade antiga.
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "assets" / "myra-logo-source.jpg"


def logo_quadrada(size=1024):
    img = Image.open(SOURCE).convert("RGB")
    # Quadrado arredondado da imagem original (bbox medido na fonte).
    crop = img.crop((73, 63, 1134, 1135)).resize((size, size), Image.LANCZOS)
    # Máscara arredondada para cantos transparentes fora do quadrado.
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size, size], radius=int(size * 0.22), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(crop, (0, 0), mask)
    return out


def salvar(img, destino, size):
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.resize((size, size), Image.LANCZOS).save(destino, "PNG")
    print("ok", destino.relative_to(ROOT), size)


def main():
    logo = logo_quadrada()
    salvar(logo, ROOT / "src/assets/myra-logo.png", 512)
    salvar(logo, ROOT / "docs/assets/myra-logo.png", 512)
    # Tauri (widget desktop + instaladores)
    icons = ROOT / "src-tauri/icons"
    for nome, size in [("32x32.png", 32), ("128x128.png", 128),
                       ("128x128@2x.png", 256), ("icon.png", 512),
                       ("Square30x30Logo.png", 30), ("Square44x44Logo.png", 44),
                       ("Square71x71Logo.png", 71), ("Square89x89Logo.png", 89),
                       ("Square107x107Logo.png", 107),
                       ("Square142x142Logo.png", 142),
                       ("Square150x150Logo.png", 150),
                       ("Square284x284Logo.png", 284),
                       ("Square310x310Logo.png", 310),
                       ("StoreLogo.png", 50)]:
        salvar(logo, icons / nome, size)
    logo.resize((256, 256), Image.LANCZOS).save(
        icons / "icon.ico", "ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ok src-tauri/icons/icon.ico")
    try:
        logo.resize((1024, 1024), Image.LANCZOS).save(
            icons / "icon.icns", "ICNS")
        print("ok src-tauri/icons/icon.icns")
    except Exception as exc:  # Pillow sem suporte ICNS: mantém o anterior
        print("icns não gerado:", exc)
    # Chat (interface própria) — favicons e logo
    fav = ROOT / "clients/webui-custom/Favicons"
    for nome, size in [("favicon.png", 512), ("logo.png", 512),
                       ("favicon-96x96.png", 96),
                       ("apple-touch-icon.png", 180),
                       ("favicon-32x32.png", 32), ("favicon-16x16.png", 16)]:
        salvar(logo, fav / nome, size)
    logo.resize((256, 256), Image.LANCZOS).save(
        fav / "favicon.ico", "ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ok clients/webui-custom/Favicons/favicon.ico")
    # Widget legado Tauri
    legado = ROOT / "clients/widget-tauri/src-tauri/icons/icon.ico"
    if legado.parent.is_dir():
        logo.resize((256, 256), Image.LANCZOS).save(
            legado, "ICO",
            sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128),
                   (256, 256)])
        print("ok", legado.relative_to(ROOT))


if __name__ == "__main__":
    main()
