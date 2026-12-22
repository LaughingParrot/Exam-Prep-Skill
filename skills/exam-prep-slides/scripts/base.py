"""Foundations shared by every script: user errors, verification reports, atomic file writes, hashing, page images and ink,
page-number text. It imports no other script of the skill.

Every run follows four transaction rules (the ACID properties):
  Atomic      A run's products are written into a private staging folder and moved into place only when the whole run succeeds
              (Staging). A single file is written under a temporary name and renamed (atomic_write). A failed run leaves the
              previous products exactly as they were.
  Consistent  Inputs are validated as a whole before anything is drawn (plan.py), and products are verified before they are
              published (build.py). build.json records the hash of every input and product, so a product set can be audited.
  Isolated    Each run keeps its intermediate files in its own temporary folder. Caches are keyed by the content hash of their
              input, so a run never reads another run's half-made files and a changed input never hits a stale cache.
  Durable     Every file is flushed and fsynced before it is renamed into place.
"""
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
from dataclasses import asdict, dataclass
from typing import Optional

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


class UserError(Exception):
    """A problem in the inputs (config, readings, files) that the user or the model must fix. Printed without a traceback."""


def cli(main):
    """Run a command-line entry point: a UserError prints as one message and exits with status 2. Output is UTF-8 whatever the
    console's own encoding is, so titles in any script can be printed."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    try:
        main()
    except UserError as e:
        print(f'ERROR: {e}', file=sys.stderr)
        sys.exit(2)


# ---------------------------------------------------------------------------------------------------- files

def atomic_write(path, data):
    """Write bytes or text (UTF-8) to path: temporary file, flush, fsync, rename."""
    path = os.path.abspath(path)
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=f'.{os.path.basename(path)}.', suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as fh:
            fh.write(data.encode('utf-8') if isinstance(data, str) else data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def save_json(path, data, indent=1):
    """Write data as UTF-8 JSON, atomically (atomic_write). Text in any script stays readable in the file."""
    atomic_write(path, json.dumps(data, ensure_ascii=False, indent=indent))


def load_json(path, what):
    """The content of a JSON file. what = the name of the file's role in the error message. Raises a UserError when it is not valid JSON;
    a missing file raises FileNotFoundError, so a caller checks for it first."""
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except json.JSONDecodeError as e:
        raise UserError(f'{path} ({what}) is not valid JSON: {e}') from None


def pdf_pages(path, what='file'):
    """Page count of a readable PDF. Anything else is a UserError that says what is wrong: missing, empty, not a PDF, locked with
    a password, damaged, or without pages. Every input PDF is checked with this before it is read."""
    if not os.path.isfile(path):
        raise UserError(f'{what} {path}: no such file')
    if os.path.getsize(path) == 0:
        raise UserError(f'{what} {path}: the file is empty')
    with open(path, 'rb') as f:
        if b'%PDF-' not in f.read(1024):
            raise UserError(f'{what} {path}: not a PDF (it does not start with %PDF-): export or convert it to PDF first')
    from pypdf import PdfReader
    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(''):
            raise UserError(f'{what} {path}: the PDF is locked with a password: ask the user for an unlocked copy')
        n = len(reader.pages)
    except UserError:
        raise
    except Exception as e:
        raise UserError(f'{what} {path}: the PDF is damaged and cannot be read ({type(e).__name__}: {e}): ask for a fresh export, '
                        'or repair it by printing it to a new PDF') from None
    if n == 0:
        raise UserError(f'{what} {path}: the PDF has no pages')
    return n


def save_image(img, path):
    """Write a Pillow image as a PNG, atomically."""
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    atomic_write(path, buf.getvalue())


# ---------------------------------------------------------------------------------------------------- page images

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
    """White (255) where a pixel differs from the page's background (its most common grey level) by more than threshold. With
    colour=True the background is the most common colour and a difference in any one channel counts: pale colour on white is ink."""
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


def shown_path(path, folder):
    """How a product names a file: relative to folder, with forward slashes; only the file name when it lies outside folder. So a
    product says nothing about the computer it was made on."""
    try:
        rel = os.path.relpath(path, folder)
    except ValueError:                                   # another drive on Windows
        return os.path.basename(path)
    return os.path.basename(path) if rel.startswith('..') else rel.replace(os.sep, '/')


def file_hash(path):
    """First 16 hex digits of the file's SHA-256."""
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()[:16]


class Staging:
    """The products of one run. Write each one to path(name). When the block ends without an error they are fsynced and moved into
    out_dir, the manifest last, so a manifest always describes a complete set. On an error the staging folder is deleted."""

    def __init__(self, out_dir, manifest=None):
        """out_dir = the final folder; manifest = the name of the file to move last, or None."""
        self.out, self.manifest, self.dir = os.path.abspath(out_dir), manifest, None

    def __enter__(self):
        """Create out_dir if needed, and the staging folder inside it (the same disk, so that moving a file is one rename)."""
        os.makedirs(self.out, exist_ok=True)
        self.dir = tempfile.mkdtemp(prefix='.staging-', dir=self.out)
        return self

    def path(self, name):
        """Where to write the product called name."""
        return os.path.join(self.dir, name)

    def __exit__(self, exc_type, exc, tb):
        """Without an error: check that every target can be replaced, then move the products into place. Always: delete the staging folder."""
        try:
            if exc_type is None:
                names = sorted(os.listdir(self.dir), key=lambda n: n == self.manifest)
                for n in names:                                  # refuse before moving anything if a target is locked (open in a viewer)
                    target = os.path.join(self.out, n)
                    if os.path.exists(target):
                        probe = target + '.lock-check'
                        try:
                            os.replace(target, probe)
                            os.replace(probe, target)
                        except OSError:
                            raise UserError(f'cannot replace {target}: close it in other programs and run again; nothing was changed') from None
                for n in names:
                    with open(self.path(n), 'rb+') as fh:
                        os.fsync(fh.fileno())
                    os.replace(self.path(n), os.path.join(self.out, n))
        finally:
            shutil.rmtree(self.dir, ignore_errors=True)
        return False


# ---------------------------------------------------------------------------------------------------- verification reports

@dataclass
class Finding:
    """One result of a check.
      level    'error' (must be fixed), 'warn' (look, then fix or accept) or 'info' (nothing to do)
      page     slide or page number, or None when it is about the whole document
      code     short name of the check (all are listed in references/readings.md)
      message  what was found and what to do about it"""
    level: str              # 'error' (must be fixed), 'warn' (look, then fix or accept) or 'info'
    page: Optional[int]
    code: str
    message: str


class Report:
    """What the checks of one run found. A warning is turned into info when its page was accepted ("checked": true) or, for a
    finding about the whole document, when its code was accepted with a reason ("accept": {code: reason})."""

    def __init__(self, name, pages=(), codes=None):
        """name = what was checked; pages = page numbers accepted with "checked": true; codes = {code: reason} accepted for the whole document."""
        self.name, self.pages, self.codes, self.findings = name, set(pages), dict(codes or {}), []

    def add(self, level, page, code, message):
        """Record a finding (see Finding). An accepted warning is recorded as info, with the reason."""
        if level == 'warn' and page is not None and page in self.pages:
            level, message = 'info', message + ' (accepted: checked)'
        elif level == 'warn' and page is None and code in self.codes:
            level, message = 'info', message + f' (accepted: {self.codes[code]})'
        self.findings.append(Finding(level, page, code, message))

    def of(self, level):
        """The findings of one level: 'error', 'warn' or 'info'."""
        return [f for f in self.findings if f.level == level]

    @property
    def clean(self):
        """True when there is no error and no warning left."""
        return not self.of('error') and not self.of('warn')

    def open_pages(self, skip=()):
        """Sorted page numbers that still have an error or a warning, leaving out the codes in skip."""
        return sorted({f.page for f in self.findings if f.level in ('error', 'warn') and f.page and f.code not in skip})

    def as_dict(self):
        """The report as plain data, for a JSON file."""
        return dict(name=self.name, clean=self.clean, findings=[asdict(f) for f in self.findings])

    def show(self, limit=30):
        """Print the counts and the first `limit` errors and warnings."""
        print(f"VERIFY {self.name}: {len(self.of('error'))} errors, {len(self.of('warn'))} warnings, {len(self.of('info'))} notes")
        shown = [f for f in self.findings if f.level != 'info']
        for f in shown[:limit]:
            print(f"  {f.level:5} {'p.' + str(f.page) if f.page else '-':7} {f.code:13} {f.message}")
        if len(shown) > limit:
            print(f'  ... {len(shown) - limit} more in the saved report')


def status(todo, done, strict=False):
    """Print the closing line every command ends with: STATUS: CLEAN, or NOT FINISHED with what is left to do."""
    print()
    if todo:
        print('STATUS: NOT FINISHED')
        for t in todo:
            print('  -', t)
        if strict:
            sys.exit(1)
    else:
        print(f'STATUS: CLEAN - {done}')


# ---------------------------------------------------------------------------------------------------- page numbers and labels

def page_range(spec):
    """(first, last) from (a, b), [a, b], 'pp. 12-18', 'p.12' or None."""
    if spec is None:
        return None
    if isinstance(spec, (tuple, list)):
        return int(spec[0]), int(spec[-1])
    nums = [int(n) for n in re.findall(r'\d+', str(spec))]
    return (nums[0], nums[-1]) if nums else None


def range_text(r):
    """'pp. a-b' or 'p. a'."""
    if not r:
        return ''
    return f'p. {r[0]}' if r[0] == r[1] else f'pp. {r[0]}-{r[1]}'


def pages_text(ps):
    """'p.3', 'p.3–5' or 'p.3, 7'."""
    if not ps:
        return ''
    ps = sorted(ps)
    if len(ps) > 1 and ps[-1] - ps[0] == len(ps) - 1:
        return f'p.{ps[0]}–{ps[-1]}'
    return 'p.' + ', '.join(map(str, ps))


def chapter_of(page, chapters):
    """Title of the chapter in [(title, first page)] that holds the page; None before the first chapter."""
    found = None
    for title, start in chapters:
        if start <= page:
            found = title
    return found


def one_line(text):
    """text without control characters: a bookmark's title may hold a line break or a vertical tab."""
    return re.sub(r'[\x00-\x1f\x7f]+', ' ', text).strip()


def natural(label):
    """Sort key that orders 'Q2' before 'Q10' and '4(a)' before '4(b)'."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', str(label))]
