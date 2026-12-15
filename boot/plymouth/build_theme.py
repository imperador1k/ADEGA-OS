#!/usr/bin/env python3
"""Build a standalone Plymouth theme from the existing ADEGA identity and native spinner."""
import argparse
import configparser
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "adega_ui" / "assets"
SPINNER = Path("/usr/share/plymouth/themes/spinner")
DEST = "/usr/share/plymouth/themes/adega"
SIZE = (480, 270)


def artwork(assets=ASSETS):
    with Image.open(assets / "scenes/sala.jpg") as source:
        photo = ImageOps.fit(source.convert("RGB"), SIZE, Image.Resampling.LANCZOS)
    # Preserve the existing generated scene; darken it for television readability.
    photo = Image.blend(photo, Image.new("RGB", SIZE, "#140E0B"), 0.76).convert("RGBA")
    svg = subprocess.run(
        ["/usr/bin/rsvg-convert", "-w", "69", "-h", "80",
         str(assets / "arch.svg")],
        check=True, stdout=subprocess.PIPE, timeout=15,
    ).stdout
    with Image.open(io.BytesIO(svg)) as mark:
        photo.alpha_composite(mark.convert("RGBA"), ((SIZE[0] - mark.width) // 2, 34))
    draw = ImageDraw.Draw(photo)
    brand = ImageFont.truetype(str(assets / "type/AdegaSans-Bold.ttf"), 43)
    slogan = ImageFont.truetype(str(assets / "type/AdegaSerif-Italic.ttf"), 24)
    draw.text((240, 150), "ADEGA", font=brand, fill="#E8C88C", anchor="mm")
    draw.text((240, 196), "A casa é tua.", font=slogan, fill="#F3E9D7", anchor="mm")
    # Blend panel edges into the boot background, without a hard rectangular border.
    mask = Image.new("L", SIZE)
    mask.putdata([min(255, int(255 * min(x, SIZE[0]-1-x, y, SIZE[1]-1-y) / 30))
                  for y in range(SIZE[1]) for x in range(SIZE[0])])
    photo.putalpha(mask)
    return photo


def theme_config(source):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.optionxform = str
    with source.open(encoding="utf-8") as file:
        cfg.read_file(file)
    if cfg.get("Plymouth Theme", "ModuleName") != "two-step" or not cfg.has_section("two-step"):
        raise ValueError("O tema spinner instalado não utiliza o módulo two-step.")
    cfg["Plymouth Theme"]["Name"] = "ADEGA"
    cfg["Plymouth Theme"]["Description"] = "Identidade cinematográfica ADEGA"
    cfg["two-step"].update({
        "ImageDir": DEST,
        "BackgroundStartColor": "0x140e0b",
        "BackgroundEndColor": "0x140e0b",
        "WatermarkHorizontalAlignment": ".5",
        "WatermarkVerticalAlignment": ".32",
        "HorizontalAlignment": ".5",
        "VerticalAlignment": ".76",
        "MessageBelowAnimation": "true",
        "DialogClearsFirmwareBackground": "true",
    })
    for name in cfg.sections():
        if name != "Plymouth Theme":
            cfg[name]["UseFirmwareBackground"] = "false"
    for name in ("boot-up", "shutdown", "reboot"):
        if not cfg.has_section(name):
            cfg.add_section(name)
        cfg[name]["UseFirmwareBackground"] = "false"
        cfg[name]["SuppressMessages"] = "false"
    return cfg


def build(output, spinner=SPINNER, assets=ASSETS):
    if output.exists() or output.is_symlink():
        raise FileExistsError("Escolhe uma pasta de saída que ainda não exista.")
    cfg = theme_config(spinner / "spinner.plymouth")
    if not output.parent.is_dir():
        raise ValueError("A pasta superior da saída tem de existir.")
    with tempfile.TemporaryDirectory(prefix=".adega-plymouth-", dir=output.parent) as tmp:
        stage = Path(tmp) / "adega"
        stage.mkdir()
        # Copy native animation/dialog assets, dereferencing package-owned links.
        for src in spinner.rglob("*.png"):
            relative = src.relative_to(spinner)
            if relative.as_posix() in ("watermark.png", "background-tile.png", "bgrt-fallback.png"):
                continue
            if src.is_file():
                target = stage / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, target)
        if not any(stage.rglob("*.png")):
            raise ValueError("O tema spinner não contém os recursos PNG esperados.")
        artwork(assets).save(stage / "watermark.png")
        with (stage / "adega.plymouth").open("w", encoding="utf-8") as file:
            cfg.write(file, space_around_delimiters=False)
        stage.rename(output)
    print(f"Tema gerado: {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Diretório novo, sem privilégios de administrador")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Gera os recursos como utilizador normal, não como root.")
    build(args.output.resolve())


if __name__ == "__main__":
    main()
