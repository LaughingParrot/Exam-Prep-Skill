"""Pages as a reader sees them. A PDF page may be stored rotated, cropped, or with its corner away from (0, 0).
Everything the skill measures and draws is in the page as shown: upright, with its lower left corner at (0, 0).

upright()  the file to read and measure: the deck itself, or a copy of it with such pages set upright
size()     (width, height) of a page as shown
onto()     where something drawn for the page as shown goes on the page as stored, so the original page is never changed
texts()    the text of every page, quickly
"""

import io
import os

from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.generic import NameObject, RectangleObject

from examprep.core.files import atomic_write


def _box(page):
    """(x0, y0, x1, y1) of the part of a stored page that is shown: its crop box inside its media box."""
    m, c = page.mediabox, page.cropbox
    box = (
        max(float(m.left), float(c.left)),
        max(float(m.bottom), float(c.bottom)),
        min(float(m.right), float(c.right)),
        min(float(m.top), float(c.top)),
    )
    return box if box[0] < box[2] and box[1] < box[3] else tuple(float(v) for v in m)


def _plain(page):
    """True for a page stored as it is shown: not rotated, not cropped, its corner at (0, 0)."""
    m = page.mediabox
    whole = (0.0, 0.0, float(m.right), float(m.top))
    return page.rotation % 360 == 0 and all(abs(a - b) < 0.01 for a, b in zip(_box(page), whole))


def size(page):
    """(width, height) in points of a pypdf page as shown."""
    x0, y0, x1, y1 = _box(page)
    return (y1 - y0, x1 - x0) if page.rotation % 180 else (x1 - x0, y1 - y0)


def onto(page):
    """The Transformation from the page as shown to the pypdf page as stored."""
    x0, y0, x1, y1 = _box(page)
    return Transformation(
        {90: (0, 1, -1, 0, x1, y0), 180: (-1, 0, 0, -1, x1, y1), 270: (0, -1, 1, 0, x0, y1)}.get(
            page.rotation % 360, (1, 0, 0, 1, x0, y0)
        )
    )


def _from_stored(page):
    """The Transformation from the page as stored to the page as shown: the inverse of onto()."""
    x0, y0, x1, y1 = _box(page)
    return Transformation(
        {90: (0, -1, 1, 0, -y0, x1), 180: (-1, 0, 0, -1, x1, y1), 270: (0, 1, -1, 0, y1, -x0)}.get(
            page.rotation % 360, (1, 0, 0, 1, -x0, -y0)
        )
    )


def upright(pdf_path, folder, digest):
    """The path of the PDF to read: pdf_path when every page is stored as shown, else a copy with the other pages set
    upright, kept in folder under the content hash `digest`. Only reading uses the copy; the study copy is made from the
    original pages."""
    path = os.path.join(folder, f'_upright_{digest}.pdf')
    if os.path.exists(path):
        return path
    reader = PdfReader(pdf_path)
    if all(_plain(page) for page in reader.pages):
        return pdf_path
    writer = PdfWriter()
    for stored in reader.pages:
        page = writer.add_page(stored)
        if _plain(stored):
            continue
        (w, h), turn = size(stored), _from_stored(stored)
        page.pop(NameObject('/Rotate'), None)
        page.pop(NameObject('/Annots'), None)
        page.add_transformation(turn)
        for box in ('mediabox', 'cropbox', 'trimbox', 'bleedbox', 'artbox'):
            setattr(page, box, RectangleObject((0, 0, w, h)))
    out = io.BytesIO()
    writer.write(out)
    atomic_write(path, out.getvalue())
    return path


def texts(pdf_path):
    """The text of every page, in order. pdfium (which pdfplumber already uses) reads a page many times faster than
    pypdf, which is used when pdfium is missing."""
    try:
        import pypdfium2
    except ImportError:
        return [page.extract_text() for page in PdfReader(pdf_path).pages]
    doc, out = pypdfium2.PdfDocument(pdf_path), []
    try:
        for i in range(len(doc)):
            page = doc[i]
            text = page.get_textpage()
            out.append(text.get_text_range())
            text.close()
            page.close()
    finally:
        doc.close()
    return out
