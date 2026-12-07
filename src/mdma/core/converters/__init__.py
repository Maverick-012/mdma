"""Convertitori disponibili. Per aggiungere un formato basta metterlo in CONVERTERS."""

from mdma.core.converters.docx import DocxConverter
from mdma.core.converters.pdf import PdfConverter
from mdma.core.converters.pptx import PptxConverter
from mdma.core.converters.text import TextConverter
from mdma.core.converters.xlsx import XlsxConverter

CONVERTERS = (DocxConverter, PdfConverter, PptxConverter, TextConverter, XlsxConverter)
