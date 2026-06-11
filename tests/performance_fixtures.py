"""Generate synthetic image folders for manual performance profiling."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw


DEFAULT_SIZES = (100, 500, 1000)
ORIENTATION_TAG = 274


def _make_image(index: int, *, size: tuple[int, int], orientation: int | None) -> Image.Image:
    """Create a deterministic RGB test image."""
    width, height = size
    image = Image.new(
        "RGB",
        size,
        (
            (index * 37) % 255,
            (index * 67) % 255,
            (index * 97) % 255,
        ),
    )
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, width - 20, height - 20), outline=(255, 255, 255), width=8)
    draw.text((32, 32), f"{index:04d}", fill=(255, 255, 255))
    draw.text((32, 72), f"EXIF {orientation or 1}", fill=(255, 255, 255))
    return image


def generate_folder(root: Path, count: int) -> Path:
    """Generate a folder with mixed landscape, portrait, and EXIF-rotated JPEGs."""
    folder = root / f"{count}-images"
    folder.mkdir(parents=True, exist_ok=True)

    profiles = [
        ((1600, 1067), None),
        ((1067, 1600), None),
        ((1600, 1067), 6),
        ((1600, 1067), 8),
    ]
    for index in range(count):
        size, orientation = profiles[index % len(profiles)]
        image = _make_image(index, size=size, orientation=orientation)
        exif = image.getexif()
        if orientation is not None:
            exif[ORIENTATION_TAG] = orientation
        image.save(folder / f"fixture-{index:04d}.jpg", quality=88, exif=exif)

    return folder


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--sizes", type=int, nargs="+", default=DEFAULT_SIZES)
    args = parser.parse_args()

    for count in args.sizes:
        folder = generate_folder(args.output_dir, count)
        print(folder)


if __name__ == "__main__":
    main()
