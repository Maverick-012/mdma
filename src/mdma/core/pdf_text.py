"""Testo, titoli, tabelle e colonne di una pagina PDF che contiene testo vero."""

from pdfminer.pdftypes import resolve1

from mdma.core import markdown

ROW_TOLERANCE = 3
# Spazio minimo (in punti) che separa due colonne sulla stessa riga.
COLUMN_GAP = 14
MIN_COLUMN_ROWS = 5


def page_elements(page) -> list[dict]:
    """Elementi in ordine di lettura di una pagina pdfplumber."""
    tables = page.find_tables()
    boxes = [table.bbox for table in tables]

    def outside_tables(word) -> bool:
        x = (word["x0"] + word["x1"]) / 2
        y = (word["top"] + word["bottom"]) / 2
        return not any(x0 <= x <= x1 and top <= y <= bottom for x0, top, x1, bottom in boxes)

    words = [w for w in page.extract_words(extra_attrs=["size"]) if outside_tables(w)]
    sizes = sorted(w["size"] for w in words)
    words += _field_values(page, sizes[len(sizes) // 2] if sizes else 11)
    items = []
    for row in _rows(words):
        # Una riga ha un'altezza sola: così l'ordine resta da sinistra a destra.
        top = min(word["top"] for word in row)
        items += [_line(segment) | {"top": top} for segment in _segments(row)]
    for table in tables:
        rows = [[cell or "" for cell in row] for row in table.extract()]
        if rows:
            x0, top, x1, _ = table.bbox
            text = markdown.table(rows[0], rows[1:]).strip()
            items.append({"k": "table", "t": text, "s": 0, "x0": x0, "x1": x1, "top": top})

    items.sort(key=lambda item: (item["top"], item["x0"]))
    return _paragraphs(_reading_order(items, page.width))


def _field_values(page, size: float) -> list[dict]:
    """I valori inseriti in un modulo compilabile: non fanno parte del testo della pagina."""
    values = []
    for annotation in page.annots or []:
        data = annotation.get("data") or {}
        if getattr(resolve1(data.get("Subtype")), "name", None) != "Widget":
            continue
        parent = resolve1(data.get("Parent")) or {}
        value = resolve1(data.get("V", parent.get("V")))
        if isinstance(value, bytes):
            encoding = "utf-16" if value.startswith((b"\xfe\xff", b"\xff\xfe")) else "cp1252"
            value = value.decode(encoding, "replace")
        else:
            value = getattr(value, "name", value if isinstance(value, str) else None)
        if not value or value == "Off":
            continue
        height = annotation["bottom"] - annotation["top"]
        top = annotation["top"] + max(0, (height - size) / 2)
        values.append(
            {
                "text": " ".join(str(value).split()),
                "x0": annotation["x0"],
                "x1": annotation["x1"],
                "top": top,
                "bottom": top + size,
                "size": size,
            }
        )
    return values


def _rows(words: list[dict]) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if rows and abs(word["top"] - rows[-1][0]["top"]) <= ROW_TOLERANCE:
            rows[-1].append(word)
        else:
            rows.append([word])
    return [sorted(row, key=lambda w: w["x0"]) for row in rows]


def _segments(row: list[dict]) -> list[list[dict]]:
    segments = [[row[0]]]
    for word in row[1:]:
        if word["x0"] - segments[-1][-1]["x1"] > COLUMN_GAP:
            segments.append([])
        segments[-1].append(word)
    return segments


def _line(words: list[dict]) -> dict:
    return {
        "k": "line",
        "t": " ".join(word["text"] for word in words),
        "s": round(max(word["size"] for word in words), 1),
        "x0": words[0]["x0"],
        "x1": words[-1]["x1"],
        "top": words[0]["top"],
    }


def _reading_order(items: list[dict], width: float) -> list[dict]:
    """Con due colonne: prima tutta la sinistra, poi la destra, tra un blocco largo e l'altro."""
    middle = width / 2
    left = [i for i in items if i["x1"] <= middle + COLUMN_GAP]
    right = [i for i in items if i["x0"] >= middle - COLUMN_GAP]
    if len(left) < MIN_COLUMN_ROWS or len(right) < MIN_COLUMN_ROWS:
        return items

    ordered: list[dict] = []
    columns: tuple[list, list] = ([], [])
    for item in items:
        if item in left:
            columns[0].append(item)
        elif item in right:
            columns[1].append(item)
        else:
            ordered += columns[0] + columns[1] + [item]
            columns = ([], [])
    ordered += columns[0] + columns[1]

    # Due celle corte affiancate non fanno una colonna: servono righe di testo vere.
    def average(column: list[dict]) -> float:
        return sum(i["x1"] - i["x0"] for i in column) / len(column)

    return ordered if min(average(left), average(right)) > width * 0.2 else items


def _paragraphs(items: list[dict]) -> list[dict]:
    paragraph = 0
    previous = None
    for item in items:
        if previous is not None:
            gap = item["top"] - previous["top"]
            if (
                item["k"] != "line"
                or previous["k"] != "line"
                or item["s"] != previous["s"]
                or not 0 < gap <= previous["s"] * 1.6
            ):
                paragraph += 1
        previous = item
        item["p"] = paragraph
    return [{key: item[key] for key in ("k", "t", "s", "p")} for item in items]
