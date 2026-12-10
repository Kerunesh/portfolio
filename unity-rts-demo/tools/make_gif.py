"""Assemble frames recorded by AutoDemo into an optimized GIF.

Usage: python make_gif.py <recording_dir> <out.gif> [width] [every_nth]
"""
import sys
from pathlib import Path

from PIL import Image


def main() -> None:
    rec = Path(sys.argv[1])
    out = Path(sys.argv[2])
    width = int(sys.argv[3]) if len(sys.argv) > 3 else 720
    step = int(sys.argv[4]) if len(sys.argv) > 4 else 1

    files = sorted((rec / "frames").glob("f*.png"))[::step]
    frames = []
    for f in files:
        im = Image.open(f).convert("RGB")
        h = round(im.height * width / im.width)
        im = im.resize((width, h), Image.LANCZOS)
        frames.append(im.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))

    duration = int(1000 / 15 * step)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=duration, loop=0, optimize=True)
    print(f"{out}: {len(frames)} frames, {out.stat().st_size / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    main()
