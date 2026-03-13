#!/usr/bin/env python3
"""
capture_template.py — Interactive region-snip tool.
Lets you drag a rectangle on screen and saves it as a PNG template
in the templates/ directory for use with cv2.matchTemplate.

Usage:
  uv run python capture_template.py --name "new_integration"
  uv run python capture_template.py  # prompts for name interactively
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import cv2
import numpy as np
import pyautogui
from PIL import Image

TEMPLATES_DIR = Path(__file__).parent / "templates"


def _take_fullscreen_screenshot() -> np.ndarray:
    shot = pyautogui.screenshot()
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)


def _select_roi(img: np.ndarray, window_title: str = "Select ROI — drag, then press ENTER/SPACE. ESC to cancel") -> tuple[int, int, int, int] | None:
    """Show image and let user draw a rectangle. Returns (x, y, w, h) or None."""
    # Scale down for display if screen is very large
    scale = 1.0
    h, w = img.shape[:2]
    max_dim = 1400
    if max(h, w) > max_dim:
        scale = max_dim / max(h, w)
        display = cv2.resize(img, (int(w * scale), int(h * scale)))
    else:
        display = img.copy()

    roi = cv2.selectROI(window_title, display, fromCenter=False, showCrosshair=True)
    cv2.destroyAllWindows()

    if roi == (0, 0, 0, 0):
        return None

    # Scale back to original pixel coords
    x, y, rw, rh = roi
    return (
        int(x / scale),
        int(y / scale),
        int(rw / scale),
        int(rh / scale),
    )


def capture_template(name: str) -> Path:
    """
    Capture a region of the screen and save it as templates/<name>.png.

    The function:
    1. Takes a full-screen screenshot.
    2. Opens an OpenCV window for ROI selection.
    3. Crops the selected region.
    4. Saves to templates/<name>.png.
    """
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

    print("Taking screenshot in 2 seconds — switch to the target window now...")
    time.sleep(2)
    img = _take_fullscreen_screenshot()
    print("Screenshot taken. Drag to select the UI element, then press ENTER or SPACE.")

    roi = _select_roi(img)
    if roi is None:
        print("Cancelled — no region selected.")
        return None

    x, y, w, h = roi
    if w < 5 or h < 5:
        print(f"Region too small ({w}×{h}px) — try again.")
        return None

    cropped = img[y : y + h, x : x + w]
    out_path = TEMPLATES_DIR / f"{name}.png"
    cv2.imwrite(str(out_path), cropped)
    print(f"Template saved → {out_path}  ({w}×{h} px)")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Capture a UI region as a PNG template")
    parser.add_argument(
        "--name",
        type=str,
        default=None,
        help="Template name (saved as templates/<name>.png). Prompted if omitted.",
    )
    args = parser.parse_args()

    name = args.name
    if not name:
        name = input("Template name (e.g. 'new_integration'): ").strip()
    if not name:
        print("No name provided — aborting.")
        return

    # Sanitise
    name = name.lower().replace(" ", "_")
    capture_template(name)


if __name__ == "__main__":
    main()
