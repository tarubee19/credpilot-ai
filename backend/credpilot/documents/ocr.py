"""OCR for scanned PDF pages (RapidOCR, run locally; no page image leaves the machine).

OCR output is a reading of an image, not a fact: every page keeps a confidence, and low values are
reported as warnings for a person to check against the original.
"""
import os
from dataclasses import dataclass
from functools import lru_cache
from importlib.util import find_spec

import pymupdf

from .layout import Box, group_rows

DPI = 200
MAX_PIXELS = 3200  # longest rendered side
DETECT_SIDE = 960
MIN_LINE_SCORE = 0.5
LOW_CONFIDENCE = 0.80


@dataclass
class OcrPage:
    text: str
    confidence: float  # length-weighted mean recognition score, not a probability of correctness
    rotation: int
    dropped_lines: int


def available() -> bool:
    return find_spec("rapidocr") is not None and find_spec("onnxruntime") is not None


@lru_cache(maxsize=1)
def _engine():
    from rapidocr import RapidOCR

    # The per-line flip classifier is off on purpose: it reads an upside-down page confidently but in
    # reverse line order. Without it such a page scores badly and the whole page is rotated instead.
    return RapidOCR(params={
        "Global.log_level": "error", "Global.use_cls": False,
        "Det.limit_type": "max", "Det.limit_side_len": DETECT_SIDE,  # about 3x faster on A4 pages
        "EngineConfig.onnxruntime.intra_op_num_threads": min(6, os.cpu_count() or 1),
    })


def _read(page: pymupdf.Page, rotation: int) -> tuple[list[Box], list[float]]:
    zoom = min(DPI / 72, MAX_PIXELS / max(page.rect.width, page.rect.height))
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom).prerotate(rotation), alpha=False)
    result = _engine()(pix.tobytes("png"))
    if result.txts is None:
        return [], []
    boxes = []
    for quad, text in zip(result.boxes, result.txts):
        xs, ys = [p[0] for p in quad], [p[1] for p in quad]
        boxes.append(Box(float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys)), text))
    return boxes, [float(s) for s in result.scores]


def _strength(boxes: list[Box], scores: list[float]) -> float:
    return sum(len(b.text) * s for b, s in zip(boxes, scores))


def _looks_rotated(boxes: list[Box], scores: list[float]) -> bool:
    if not boxes:
        return True
    tall = sum((b.y1 - b.y0) > 1.5 * (b.x1 - b.x0) for b in boxes) / len(boxes)
    return tall > 0.3 or sum(scores) / len(scores) < 0.75


def read_page(page: pymupdf.Page) -> OcrPage:
    boxes, scores = _read(page, 0)
    rotation = 0
    if _looks_rotated(boxes, scores):
        for angle in (90, 270, 180):
            other = _read(page, angle)
            if _strength(*other) > _strength(boxes, scores):
                boxes, scores, rotation = *other, angle
    kept = [(b, s) for b, s in zip(boxes, scores) if s >= MIN_LINE_SCORE]
    weight = sum(len(b.text) for b, _ in kept)
    confidence = sum(len(b.text) * s for b, s in kept) / weight if weight else 0.0
    return OcrPage("\n".join(group_rows([b for b, _ in kept])), round(confidence, 3), rotation,
                   len(boxes) - len(kept))
