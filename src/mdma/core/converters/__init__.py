"""Convertitori disponibili. Per aggiungere un formato basta metterlo in CONVERTERS."""

from mdma.core.converters.docx import DocxConverter
from mdma.core.converters.epub import EpubConverter
from mdma.core.converters.pdf import PdfConverter
from mdma.core.converters.pptx import PptxConverter
from mdma.core.converters.text import TextConverter
from mdma.core.converters.xlsx import XlsxConverter
from mdma.core.converters.youtube import YouTubeConverter

CONVERTERS = (
    DocxConverter,
    EpubConverter,
    PdfConverter,
    PptxConverter,
    TextConverter,
    XlsxConverter,
    YouTubeConverter,
)
