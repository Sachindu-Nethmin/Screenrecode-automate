"""
detector.py — UI element detection via EasyOCR (primary) + Ollama Vision (fallback).
"""
from __future__ import annotations

import io
import os
from dataclasses import dataclass
from typing import Optional

import numpy as np
from PIL import Image


@dataclass
class DetectionResult:
    center: tuple[int, int]
    confidence: float
    method: str


# ── EasyOCR (local, accurate for text-based elements) ──────────────────────

_ocr_reader = None


def _get_ocr_reader():
    global _ocr_reader
    if _ocr_reader is None:
        import easyocr
        _ocr_reader = easyocr.Reader(["en"], gpu=False)
        print("[detector] EasyOCR reader initialised")
    return _ocr_reader


def _get_scale_factor(screenshot: Image.Image) -> float:
    """Compute HiDPI/Retina scale factor (logical → physical pixels)."""
    try:
        import pyautogui
        logical_w, _ = pyautogui.size()
        physical_w = screenshot.width
        return physical_w / logical_w
    except Exception:
        return 1.0


def _fuzzy_match(detected: str, target: str) -> bool:
    """Check if detected text matches the target (case-insensitive, substring)."""
    detected_lower = detected.lower().strip()
    target_lower = target.lower().strip()
    # Exact match
    if detected_lower == target_lower:
        return True
    # Target is contained in detected text
    if target_lower in detected_lower:
        return True
    # Detected text is a significant part of target
    if detected_lower in target_lower and len(detected_lower) > 2:
        return True
    return False


def find_by_ocr(screenshot: Image.Image, target: str) -> Optional[DetectionResult]:
    """Use EasyOCR to find a text-based UI element. Returns logical-pixel coords."""
    reader = _get_ocr_reader()
    scale = _get_scale_factor(screenshot)

    img_array = np.array(screenshot)
    results = reader.readtext(img_array)

    # First pass: try to find a single box that matches the full target
    best_match = None
    best_confidence = 0.0

    for bbox, text, conf in results:
        if _fuzzy_match(text, target) and conf > best_confidence:
            best_match = bbox
            best_confidence = conf

    # Second pass: combine adjacent boxes that together form the target
    if best_match is None:
        target_words = target.lower().split()
        if len(target_words) > 1:
            best_match, best_confidence = _find_multi_word(results, target_words)

    if best_match is None:
        print(f"[detector] OCR: '{target}' not found on screen")
        return None

    # bbox is [[x1,y1],[x2,y2],[x3,y3],[x4,y4]] — compute center
    xs = [pt[0] for pt in best_match]
    ys = [pt[1] for pt in best_match]
    px_cx = int((min(xs) + max(xs)) / 2)
    px_cy = int((min(ys) + max(ys)) / 2)

    # Convert physical pixels → logical pixels
    cx = int(px_cx / scale)
    cy = int(px_cy / scale)

    print(f"[detector] OCR found '{target}' at ({cx}, {cy}) [confidence={best_confidence:.2f}]")
    return DetectionResult(center=(cx, cy), confidence=best_confidence, method="ocr")


def _find_multi_word(results, target_words: list[str]) -> tuple[Optional[list], float]:
    """
    Try to find adjacent OCR boxes that together spell out the target phrase.
    Returns (combined_bbox, avg_confidence) or (None, 0).
    """
    # Sort results by vertical then horizontal position
    sorted_results = sorted(results, key=lambda r: (
        (r[0][0][1] + r[0][2][1]) / 2,  # y center
        (r[0][0][0] + r[0][2][0]) / 2,  # x center
    ))

    for i in range(len(sorted_results)):
        matched_boxes = []
        matched_confs = []
        word_idx = 0

        for j in range(i, min(i + len(target_words) + 2, len(sorted_results))):
            text = sorted_results[j][1].lower().strip()
            if word_idx < len(target_words) and target_words[word_idx] in text:
                matched_boxes.append(sorted_results[j][0])
                matched_confs.append(sorted_results[j][2])
                word_idx += 1
            if word_idx == len(target_words):
                break

        if word_idx == len(target_words) and matched_boxes:
            # Combine bounding boxes
            all_xs = [pt[0] for box in matched_boxes for pt in box]
            all_ys = [pt[1] for box in matched_boxes for pt in box]
            combined = [
                [min(all_xs), min(all_ys)],
                [max(all_xs), min(all_ys)],
                [max(all_xs), max(all_ys)],
                [min(all_xs), max(all_ys)],
            ]
            return combined, sum(matched_confs) / len(matched_confs)

    return None, 0.0


# ── Ollama Vision (fallback for non-text / icon elements) ──────────────────

def find_by_ollama(screenshot: Image.Image, target: str) -> Optional[DetectionResult]:
    """Ask Ollama Vision to locate the element. Returns logical-pixel coords."""
    import base64
    import json
    import urllib.request

    scale = _get_scale_factor(screenshot)

    buf = io.BytesIO()
    screenshot.save(buf, format="PNG")
    img_b64 = base64.b64encode(buf.getvalue()).decode()

    from dotenv import load_dotenv
    load_dotenv()
    model = os.getenv("OLLAMA_MODEL", "qwen2.5-vl")
    host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    print(f"[detector] Sending screenshot to Ollama ({model})...")

    prompt = (
        f"Look at this screenshot. Find the UI element labeled '{target}'. "
        "Reply with ONLY two integers on a single line: the x pixel coordinate "
        "then the y pixel coordinate of the center of that element, separated by a comma. "
        "If you cannot find the element, reply with: NOT_FOUND"
    )

    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "images": [img_b64],
        "stream": False,
    }).encode()

    try:
        req = urllib.request.Request(
            f"{host}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read())
        text = data.get("response", "").strip()
        if not text or text == "NOT_FOUND":
            return None
        parts = text.split(",")
        if len(parts) != 2:
            return None
        px_x = int(parts[0].strip())
        px_y = int(parts[1].strip())
        cx = int(px_x / scale)
        cy = int(px_y / scale)
        print(f"[detector] Ollama found '{target}' at ({cx}, {cy})")
        return DetectionResult(center=(cx, cy), confidence=0.75, method="ollama")
    except Exception as e:
        print(f"[detector] Ollama vision error: {e}")
        return None


# ── Public API: OCR first, Ollama Vision fallback ──────────────────────────

def find(screenshot: Image.Image, target: str) -> Optional[DetectionResult]:
    """
    Find a UI element on screen.
    Strategy: try EasyOCR first (accurate, local, free), fall back to Ollama Vision.
    """
    result = find_by_ocr(screenshot, target)
    if result is not None:
        return result

    print(f"[detector] OCR miss, trying Ollama vision for '{target}'...")
    return find_by_ollama(screenshot, target)
