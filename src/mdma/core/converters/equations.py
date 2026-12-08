"""Equazioni di Word: mammoth le ignora, quindi si riscrivono come testo prima di leggerlo."""

import io
import re
import zipfile
from typing import BinaryIO

from lxml import etree

MATH = "http://schemas.openxmlformats.org/officeDocument/2006/math"
WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DOCUMENT = "word/document.xml"


def _math(name: str) -> str:
    return f"{{{MATH}}}{name}"


def _group(text: str) -> str:
    """Parentesi solo se servono a non cambiare il senso."""
    return f"({text})" if re.search(r"[\s+\-−*/=,·×]", text) else text


def linear(node) -> str:
    """L'equazione su una riga: c^2, (a+1)/b, √(x)."""
    name = etree.QName(node).localname

    def part(child: str) -> str:
        found = node.find(_math(child))
        return "" if found is None else linear(found)

    if name == "t":
        return node.text or ""
    if name == "f":
        return f"{_group(part('num'))}/{_group(part('den'))}"
    if name == "sSup":
        return f"{part('e')}^{_group(part('sup'))}"
    if name == "sSub":
        return f"{part('e')}_{_group(part('sub'))}"
    if name == "sSubSup":
        return f"{part('e')}_{_group(part('sub'))}^{_group(part('sup'))}"
    if name == "rad":
        degree = part("deg")
        return f"{degree}√({part('e')})"
    if name == "d":
        return "(" + ", ".join(linear(e) for e in node.findall(_math("e"))) + ")"
    if name == "nary":
        symbol = node.find(f"{_math('naryPr')}/{_math('chr')}")
        sign = "∫" if symbol is None else symbol.get(_math("val"), "∫")
        low, high = part("sub"), part("sup")
        limits = (f"_{_group(low)}" if low else "") + (f"^{_group(high)}" if high else "")
        return f"{sign}{limits} {part('e')}"
    # Le proprietà (nomi che finiscono in «Pr») non sono testo.
    return "".join(linear(child) for child in node if not str(child.tag).endswith("Pr"))


def with_readable_equations(stream: BinaryIO) -> tuple[BinaryIO, bool]:
    """Il documento con le equazioni scritte come testo, e se ce n'erano."""
    with zipfile.ZipFile(stream) as archive:
        content = archive.read(DOCUMENT)
        if b"oMath" not in content:
            stream.seek(0)
            return stream, False
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        root = etree.fromstring(content, parser)
        for paragraph in list(root.iter(_math("oMathPara"))):
            for equation in paragraph.findall(_math("oMath")):
                paragraph.addprevious(equation)
            paragraph.getparent().remove(paragraph)
        equations = list(root.iter(_math("oMath")))
        for equation in equations:
            run = etree.Element(f"{{{WORD}}}r")
            text = etree.SubElement(run, f"{{{WORD}}}t")
            text.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            text.text = linear(equation)
            run.tail = equation.tail
            equation.getparent().replace(equation, run)
        copy = io.BytesIO()
        with zipfile.ZipFile(copy, "w") as output:
            for item in archive.infolist():
                data = etree.tostring(root) if item.filename == DOCUMENT else archive.read(item)
                output.writestr(item, data)
    copy.seek(0)
    return copy, bool(equations)
