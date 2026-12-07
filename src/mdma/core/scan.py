"""Preparazione delle immagini scansionate."""

from PIL import Image

LANDSCAPE = 1.15
DARK = 140
# Colonna «vuota»: meno di questa quota di pixel scuri.
EMPTY_INK = 0.004
MIN_GUTTER = 0.012


def split_spread(image: Image.Image) -> list[Image.Image]:
    """Separa due pagine di libro scansionate affiancate, altrimenti non tocca nulla."""
    width, height = image.size
    if width < height * LANDSCAPE:
        return [image]
    band = image.convert("L").crop((0, height // 10, width, height * 9 // 10))
    marks = band.point(lambda value: 255 if value < DARK else 0)
    # Riducendo l'altezza a 1 ogni pixel diventa la quota di inchiostro della colonna.
    ink = [value / 255 for value in marks.resize((width, 1), Image.Resampling.BOX).tobytes()]

    best_start = best_length = start = 0
    for x in range(int(width * 0.4), int(width * 0.6)):
        if ink[x] <= EMPTY_INK:
            start = start or x
            if x - start + 1 > best_length:
                best_start, best_length = start, x - start + 1
        else:
            start = 0
    if best_length < width * MIN_GUTTER:
        return [image]
    cut = best_start + best_length // 2
    if not any(ink[:cut]) or not any(ink[cut:]):
        return [image]
    return [image.crop((0, 0, cut, height)), image.crop((cut, 0, width, height))]
