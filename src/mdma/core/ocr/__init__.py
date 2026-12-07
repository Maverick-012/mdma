"""Motori OCR. Per cambiare motore basta cambiare `default_engine`."""

from mdma.core.ocr.base import OcrEngine
from mdma.core.ocr.tesseract import TesseractEngine


def default_engine() -> OcrEngine:
    return TesseractEngine()
