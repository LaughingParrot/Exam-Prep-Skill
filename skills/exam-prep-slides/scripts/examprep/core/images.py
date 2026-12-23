"""Pages as pictures: rendering them, and telling ink from background."""

import io

from examprep.core.files import atomic_write


def save_image(img, path):
    """Write a Pillow image as a PNG, atomically."""
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    atomic_write(path, buf.getvalue())


def page_image(page, dpi=72):
    """A pdfplumber page rendered as an RGB picture."""
    return page.to_image(resolution=dpi).original.convert('RGB')


class PageImages:
    """Renders the pages of one PDF (numbered from 1). Use as a context manager."""

    def __init__(self, pdf_path):
        """pdf_path = the PDF to render; it is opened on entering the `with` block."""
        self.pdf_path, self.doc = pdf_path, None

    def __enter__(self):
        """Open the PDF."""
        import pdfplumber

        self.doc = pdfplumber.open(self.pdf_path)
        return self

    def __exit__(self, *exc):
        """Close the PDF."""
        self.doc.close()

    def page(self, n):
        """Page n as a pdfplumber page."""
        return self.doc.pages[n - 1]

    def render(self, n, dpi=72):
        """Page n as an RGB picture."""
        return page_image(self.page(n), dpi)


def render_page(pdf_path, n, dpi=72):
    """Page n of a PDF as an RGB picture, opening the file for this one page."""
    with PageImages(pdf_path) as images:
        return images.render(n, dpi)


def ink_mask(img, threshold=60, colour=False):
    """White (255) where a pixel differs from the page's background (its most common grey level) by more than threshold.
    With colour=True the background is the most common colour and a difference in any one channel counts: pale colour on
    white is ink."""
    from PIL import Image, ImageChops

    if colour:
        img = img.convert('RGB')
        background = max(img.getcolors(maxcolors=img.width * img.height))[1]
        r, g, b = ImageChops.difference(img, Image.new('RGB', img.size, background)).split()
        diff = ImageChops.lighter(ImageChops.lighter(r, g), b)
    else:
        img = img.convert('L')
        hist = img.histogram()
        background = max(range(256), key=hist.__getitem__)
        diff = ImageChops.difference(img, Image.new('L', img.size, background))
    return diff.point(lambda v: 255 if v > threshold else 0)


def ink_share(mask):
    """Share of the pixels of an ink_mask that are ink."""
    return mask.histogram()[255] / (mask.width * mask.height)
