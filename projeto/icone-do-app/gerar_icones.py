"""
Gera os ícones do aplicativo (cliente e painel) e o logotipo do comprovante
em PDF e da tela "sem internet" a partir do logotipo
redondo `logo-original.jpg`, sem redesenhar nada: só recorta o que fica
fora do aro, redimensiona e põe fundo branco onde o sistema exige.

    python projeto/icone-do-app/gerar_icones.py     (precisa do Pillow)

Trocou o logotipo de novo? Use outra pasta (v3, v4...) nos caminhos abaixo,
nas páginas, nos manifests e no sw.js: os celulares e o Nginx guardam a
imagem antiga pelo nome.
"""
from pathlib import Path

from PIL import Image, ImageDraw

AQUI = Path(__file__).resolve().parent
FRONTEND = AQUI.parents[1] / "frontend"
ICONES = FRONTEND / "assets" / "icons" / "v2"
LOGO = FRONTEND / "assets" / "img" / "logo-laje-v2.png"
ABERTURA = FRONTEND / "assets" / "splash" / "v2"

# Borda de fora do aro cinza na imagem original (1254 x 1254)
ARO = (18, 18, 1223, 1227)

TELAS_DO_IPHONE = (
    (640, 1136), (750, 1334), (828, 1792), (1125, 2436), (1170, 2532),
    (1179, 2556), (1206, 2622), (1242, 2688), (1284, 2778), (1290, 2796),
    (1320, 2868),
)


def logo_recortado():
    """O logotipo com o lado de fora do aro transparente."""
    original = Image.open(AQUI / "logo-original.jpg").convert("RGB")
    vezes = 4  # desenha a máscara maior para a borda sair lisa
    mascara = Image.new("L", [lado * vezes for lado in original.size], 0)
    ImageDraw.Draw(mascara).ellipse([p * vezes for p in ARO], fill=255)
    logo = original.convert("RGBA")
    logo.putalpha(mascara.resize(original.size, Image.LANCZOS))
    return logo.crop(ARO)


def compor(logo, largura, altura, lado, fundo=(255, 255, 255, 255)):
    """O logotipo centralizado, com `lado` pixels, sobre o fundo."""
    tela = Image.new("RGBA", (largura, altura), fundo)
    menor = logo.resize((lado, lado), Image.LANCZOS)
    tela.alpha_composite(menor, ((largura - lado) // 2, (altura - lado) // 2))
    return tela


def main():
    logo = logo_recortado()
    ICONES.mkdir(parents=True, exist_ok=True)
    ABERTURA.mkdir(parents=True, exist_ok=True)
    transparente = (255, 255, 255, 0)

    for lado in (192, 512):
        compor(logo, lado, lado, lado, transparente).save(
            ICONES / f"icone-{lado}.png", optimize=True)
        # Android corta em círculo, gota etc.: o logotipo inteiro cabe nos
        # 80% do meio, que nunca são cortados.
        compor(logo, lado, lado, round(lado * 0.8)).convert("RGB").save(
            ICONES / f"icone-maskable-{lado}.png", optimize=True)

    # iPhone: precisa de fundo cheio; ele mesmo arredonda os cantos.
    compor(logo, 180, 180, 168).convert("RGB").save(
        ICONES / "apple-touch-icon.png", optimize=True)

    for lado in (16, 32):
        compor(logo, lado, lado, lado, transparente).save(
            ICONES / f"favicon-{lado}.png", optimize=True)

    compor(logo, 64, 64, 64, transparente).save(
        FRONTEND / "pages" / "favicon.ico",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])

    compor(logo, 600, 600, 600, transparente).save(LOGO, optimize=True)

    for largura, altura in TELAS_DO_IPHONE:
        compor(logo, largura, altura, round(largura * 0.6)).convert("RGB").save(
            ABERTURA / f"abertura-{largura}x{altura}.png", optimize=True)


if __name__ == "__main__":
    main()
