#!/usr/bin/env python3
"""Gera TODOS os ícones oficiais (M prateado sobre preto) a partir da
logo, localmente: PNGs Tauri/Windows, icon.ico multi-tamanho e
icon.icns. Roda no fluxo de atualização antes do cargo build, porque
binários não publicam pelo conector — assim o executável, instalador,
atalhos e barra de tarefas nunca ficam com a identidade antiga
colorida (ciano/amarelo). Requer Pillow (dependência do projeto)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "src/assets/myra-logo.png"  # fallback; geometria exata abaixo
ICONS = ROOT / "src-tauri/icons"
PNG_SIZES = {
    "32x32.png": 32, "128x128.png": 128, "128x128@2x.png": 256,
    "icon.png": 512, "Square30x30Logo.png": 30, "Square44x44Logo.png": 44,
    "Square71x71Logo.png": 71, "Square89x89Logo.png": 89,
    "Square107x107Logo.png": 107, "Square142x142Logo.png": 142,
    "Square150x150Logo.png": 150, "Square284x284Logo.png": 284,
    "Square310x310Logo.png": 310, "StoreLogo.png": 50,
}


def desenhar_logo_real(size=1024):
    """M de fita dobrada da logo real (foto do Gabriel): quadrado preto
    arredondado, pontas altas, vale central, pernas com corte diagonal.
    Desenhado por código p/ regenerar exato no update (binário não
    publica pelo conector) — nunca M genérico nem identidade antiga."""
    from PIL import Image, ImageDraw
    ss = 4
    s = size * ss
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([s*0.01, s*0.01, s*0.99, s*0.99],
                        radius=s*0.24, fill=(5, 5, 6, 255))
    pts = [(0.21,0.31),(0.50,0.47),(0.79,0.31),(0.79,0.66),(0.70,0.61),
           (0.70,0.42),(0.50,0.57),(0.30,0.42),(0.30,0.61),(0.21,0.66)]
    d.polygon([(x*s, y*s) for x, y in pts], fill=(238, 238, 242, 255))
    dobra = [(0.50,0.47),(0.50,0.57),(0.30,0.42),(0.30,0.61),(0.21,0.66),(0.21,0.31)]
    d.polygon([(x*s, y*s) for x, y in dobra], fill=(205, 205, 213, 255))
    return img.resize((size, size), Image.LANCZOS)


def main():
    from PIL import Image
    logo = desenhar_logo_real(1024)
    ICONS.mkdir(parents=True, exist_ok=True)
    for name, size in PNG_SIZES.items():
        logo.resize((size, size), Image.LANCZOS).save(ICONS / name)
    logo.save(ICONS / "icon.ico",
              sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                     (64, 64), (128, 128), (256, 256)])
    try:
        logo.resize((1024, 1024), Image.LANCZOS).save(ICONS / "icon.icns")
    except Exception as exc:  # icns é best-effort fora do Mac
        print(f"aviso: icon.icns não gerado ({exc})")
    print(f"Ícones oficiais gerados em {ICONS}")


if __name__ == "__main__":
    main()
