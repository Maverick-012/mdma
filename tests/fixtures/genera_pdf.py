"""Rigenera i PDF di prova: python tests/fixtures/genera_pdf.py"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent

LIBRI = {
    "it": {
        "testata": "Manuale di prova sulla qualità dell'aria",
        "titolo": "Come misurare l'umidità",
        "pagine": [
            [
                "La città è più bella quando l'aria è pulita e il cielo è limpido.",
                "Per questo motivo ogni mattina controlliamo i valori del sensore",
                "e li scriviamo nel quaderno insieme alla temperatura della stanza.",
            ],
            [
                "Il secondo capitolo spiega perché le finestre vanno aperte spesso.",
                "Una stanza chiusa accumula vapore e cattivi odori molto in fretta,",
                "soprattutto d'inverno, quando nessuno vuole far entrare il freddo.",
            ],
            [
                "Alla fine della giornata si confrontano i dati raccolti con quelli",
                "della settimana precedente, così le differenze saltano subito agli occhi.",
                "Chi vuole può disegnare un grafico con le misure più importanti.",
            ],
        ],
        "tabella": [["Città", "Qualità"], ["Forlì", "buona"]],
    },
    "en": {
        "testata": "Sample handbook about indoor air quality",
        "titolo": "How to measure humidity",
        "pagine": [
            [
                "The town looks much better when the air is clean and the sky is clear.",
                "For this reason every morning we check the readings of the sensor",
                "and we write them in the notebook together with the room temperature.",
            ],
            [
                "The second chapter explains why the windows should be opened often.",
                "A closed room collects steam and unpleasant smells very quickly,",
                "especially in winter, when nobody wants to let the cold come inside.",
            ],
            [
                "At the end of the day the collected figures are compared with those",
                "of the previous week, so that any difference is easy to notice.",
                "Anyone who likes can draw a chart with the most important values.",
            ],
        ],
        "tabella": [["Town", "Rating"], ["York", "good"]],
    },
    "fr": {
        "testata": "Manuel d'essai sur la qualité de l'air",
        "titolo": "Comment mesurer l'humidité",
        "pagine": [
            [
                "La ville est plus belle quand l'air est propre et que le ciel est dégagé.",
                "C'est pourquoi chaque matin nous vérifions les valeurs du capteur",
                "et nous les écrivons dans le cahier avec la température de la pièce.",
            ],
            [
                "Le deuxième chapitre explique pourquoi il faut souvent ouvrir les fenêtres.",
                "Une pièce fermée garde la vapeur et les mauvaises odeurs très vite,",
                "surtout en hiver, quand personne ne veut laisser entrer le froid.",
            ],
            [
                "À la fin de la journée on compare les données recueillies avec celles",
                "de la semaine précédente, ainsi les différences sautent aux yeux.",
                "Chacun peut dessiner un graphique avec les mesures les plus utiles.",
            ],
        ],
        "tabella": [["Ville", "Qualité"], ["Orléans", "bonne"]],
    },
    "de": {
        "testata": "Probehandbuch über die Qualität der Raumluft",
        "titolo": "Wie man die Feuchtigkeit misst",
        "pagine": [
            [
                "Die Straße ist viel schöner, wenn die Luft sauber und der Himmel klar ist.",
                "Deshalb prüfen wir jeden Morgen die Werte des kleinen Fühlers",
                "und schreiben sie zusammen mit der Wärme des Zimmers in das Heft.",
            ],
            [
                "Das zweite Kapitel erklärt, warum man die Fenster häufig öffnen soll.",
                "Ein geschlossenes Zimmer sammelt sehr schnell Dampf und üble Gerüche,",
                "besonders im Winter, wenn niemand die Kälte hereinlassen möchte.",
            ],
            [
                "Am Ende des Tages vergleicht man die gesammelten Zahlen mit denen",
                "der vorigen Woche, damit die Unterschiede sofort ins Auge fallen.",
                "Wer möchte, kann ein Schaubild mit den wichtigsten Größen zeichnen.",
            ],
        ],
        "tabella": [["Straße", "Güte"], ["Köln", "mäßig"]],
    },
}


def write_pdf(path, pages):
    """PDF minimo con testo vero. Ogni pagina è una lista di comandi di disegno."""

    def stream(commands):
        out = []
        for command in commands:
            if command[0] == "text":
                _, x, y, size, text = command
                safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                out.append(f"BT /F1 {size} Tf {x} {y} Td ({safe}) Tj ET")
            else:
                _, x1, y1, x2, y2 = command
                out.append(f"{x1} {y1} m {x2} {y2} l S")
        return "\n".join(out).encode("cp1252")

    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    objects.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    kids = []
    for commands in pages:
        content = stream(commands)
        kids.append(f"{len(objects) + 1} 0 R")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {len(objects) + 2} 0 R >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()

    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(data))
        data += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(data)
    data += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    data += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    data += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1)
    data += b"startxref\n%d\n%%%%EOF\n" % xref
    path.write_bytes(bytes(data))


def digital_pages(book):
    pages = []
    for number, lines in enumerate(book["pagine"], start=1):
        commands = [("text", 60, 805, 9, book["testata"]), ("text", 295, 30, 9, str(number))]
        y = 750
        if number == 1:
            commands.append(("text", 60, y, 22, book["titolo"]))
            y -= 40
        for line in lines:
            commands.append(("text", 60, y, 11, line))
            y -= 14
        if number == 1:
            top = y - 20
            for row in range(3):
                commands.append(("line", 60, top - row * 20, 360, top - row * 20))
            for column in (60, 210, 360):
                commands.append(("line", column, top, column, top - 40))
            for row, values in enumerate(book["tabella"]):
                for column, value in enumerate(values):
                    commands.append(("text", 66 + column * 150, top - 14 - row * 20, 11, value))
        pages.append(commands)
    return pages


def two_column_page():
    commands = [("text", 60, 790, 18, "Giornale su due colonne")]
    for index in range(8):
        y = 740 - index * 14
        commands.append(("text", 50, y, 10, f"Sinistra riga {index + 1} della prima colonna"))
        commands.append(("text", 320, y, 10, f"Destra riga {index + 1} della seconda colonna"))
    return [commands]


def _font(size):
    for name in ("arial.ttf", "DejaVuSans.ttf", "Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise SystemExit("Serve un font TrueType (Arial o DejaVu) per rigenerare le scansioni.")


def book_page(book, number):
    """Immagine di una pagina di libro, come uscirebbe da uno scanner a 150 dpi."""
    image = Image.new("L", (1240, 1754), 255)
    draw = ImageDraw.Draw(image)
    draw.text((150, 80), book["testata"], font=_font(24), fill=0)
    draw.text((610, 1660), str(number), font=_font(24), fill=0)
    y = 220
    if number == 1:
        draw.text((130, y), book["titolo"], font=_font(52), fill=0)
        y += 130
    for line in book["pagine"][number - 1]:
        draw.text((130, y), line, font=_font(28), fill=0)
        y += 46
    return image


def spread(book, first, second):
    image = Image.new("L", (2480, 1754), 255)
    image.paste(book_page(book, first), (0, 0))
    image.paste(book_page(book, second), (1240, 0))
    return image


def write_scan(path, images):
    images[0].save(path, "PDF", resolution=150, save_all=True, append_images=images[1:])


if __name__ == "__main__":
    for language, book in LIBRI.items():
        write_pdf(HERE / f"{language}.pdf", digital_pages(book))
        write_scan(HERE / f"{language}_scansione.pdf", [book_page(book, n) for n in (1, 2, 3)])
    write_pdf(HERE / "colonne.pdf", two_column_page())
    italian = LIBRI["it"]
    write_scan(HERE / "it_affiancate.pdf", [spread(italian, 1, 2), spread(italian, 3, 1)])
    # Misto: una pagina con testo vero seguita da una scansionata.
    import pypdfium2 as pdfium

    mixed = pdfium.PdfDocument.new()
    mixed.import_pages(pdfium.PdfDocument(HERE / "it.pdf"), [0])
    mixed.import_pages(pdfium.PdfDocument(HERE / "it_scansione.pdf"), [1])
    mixed.save(HERE / "it_misto.pdf")
