"""
JPEG loading and saving with EXIF preservation.

Decision: Using Pillow for all JPEG I/O. EXIF metadata is extracted before
color conversion and re-attached on save. This allows lossless round-tripping
of metadata while working in linear light for adjustments.
"""

from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps
from PIL.Image import Exif

from spectrum.model.color import srgb_to_linear, linear_to_srgb


def load_jpeg(path: str) -> Tuple[np.ndarray, Optional[Dict]]:
    """
    Load JPEG image from disk.

    Args:
        path: File path to JPEG.

    Returns:
        Tuple of:
            - ndarray: float32, shape (H, W, 3), linear light, RGB
            - dict: EXIF metadata (or None if no EXIF)

    Raises:
        FileNotFoundError: If file doesn't exist.
        ValueError: If file is not a valid JPEG or is not RGB.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    try:
        img = Image.open(path)
    except Exception as e:
        raise ValueError(f"Failed to open image: {e}")

    # Extract EXIF before any conversions
    exif_data = None
    try:
        exif_data = img.getexif()
        if exif_data:
            exif_data = dict(exif_data)
    except Exception:
        # EXIF extraction failed, but continue
        pass

    # Apply EXIF orientation to pixels so editor view matches thumbnail/browser previews.
    img = ImageOps.exif_transpose(img)
    if exif_data and 274 in exif_data:
        exif_data[274] = 1

    # Convert to RGB if necessary
    if img.mode != "RGB":
        img = img.convert("RGB")

    # Load as uint8 array
    img_uint8 = np.array(img, dtype=np.uint8)

    # Convert to float32 linear
    img_linear = srgb_to_linear(img_uint8)

    return img_linear, exif_data


def save_jpeg(
    path: str,
    img: np.ndarray,
    exif_data: Optional[Dict] = None,
    quality: int = 95,
) -> None:
    """
    Save image to JPEG with EXIF round-trip.

    Args:
        path: Output file path.
        img: float32 ndarray, shape (H, W, 3), linear light, RGB.
        exif_data: Optional dict of EXIF metadata to attach.
        quality: JPEG quality (0–100, default 95).

    Raises:
        ValueError: If img is wrong dtype or shape.
    """
    if img.dtype != np.float32:
        raise ValueError(f"img must be float32, got {img.dtype}")
    if len(img.shape) != 3 or img.shape[2] != 3:
        raise ValueError(f"img must be (H, W, 3), got {img.shape}")

    # Convert to sRGB uint8
    img_uint8 = linear_to_srgb(img)

    # Create PIL Image
    pil_img = Image.fromarray(img_uint8, mode="RGB")

    # Build kwargs for save
    save_kwargs = {"quality": quality}

    # Attach EXIF if provided
    if exif_data:
        try:
            # Create a new Exif object from the dict
            exif = Exif()
            for key, value in exif_data.items():
                try:
                    exif[key] = value
                except (TypeError, ValueError):
                    # Skip values that can't be encoded as EXIF
                    pass
            save_kwargs["exif"] = exif.tobytes()
        except Exception:
            # EXIF attachment failed, but continue without it
            pass

    # Save without exif kwarg if not provided
    pil_img.save(path, "JPEG", **save_kwargs)
