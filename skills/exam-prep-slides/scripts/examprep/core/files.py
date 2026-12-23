"""Files: checked PDFs, atomic writes, JSON, hashes, and the staging folder a build publishes from.

Every run follows four transaction rules (the ACID properties):
  Atomic      A run's products are written into a private staging folder and moved into place only when the whole run
              succeeds (Staging). A single file is written under a temporary name and renamed (atomic_write). A failed
              run leaves the previous products exactly as they were.
  Consistent  Inputs are validated as a whole before anything is drawn (planning/plan.py), and products are verified
              before they are published (output/checks.py). build.json records the hash of every input and product.
  Isolated    Each run keeps its intermediate files in its own temporary folder. Caches are keyed by the content hash of
              their input, so a changed input never hits a stale cache.
  Durable     Every file is flushed and fsynced before it is renamed into place.
"""

import hashlib
import json
import os
import shutil
import tempfile

from examprep.core.errors import UserError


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
    """The content of a JSON file. what = the name of the file's role in the error message. Raises a UserError when it
    is not valid JSON; a missing file raises FileNotFoundError, so a caller checks for it first."""
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except json.JSONDecodeError as e:
        raise UserError(f'{path} ({what}) is not valid JSON: {e}') from None


def pdf_pages(path, what='file'):
    """Page count of a readable PDF. Anything else is a UserError that says what is wrong: missing, empty, not a PDF,
    locked with a password, damaged, or without pages. Every input PDF is checked with this before it is read."""
    if not os.path.isfile(path):
        raise UserError(f'{what} {path}: no such file')
    if os.path.getsize(path) == 0:
        raise UserError(f'{what} {path}: the file is empty')
    with open(path, 'rb') as f:
        if b'%PDF-' not in f.read(1024):
            raise UserError(
                f'{what} {path}: not a PDF (it does not start with %PDF-): export or convert it to PDF first'
            )
    from pypdf import PdfReader

    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(''):
            raise UserError(f'{what} {path}: the PDF is locked with a password: ask the user for an unlocked copy')
        n = len(reader.pages)
    except UserError:
        raise
    except Exception as e:
        raise UserError(
            f'{what} {path}: the PDF is damaged and cannot be read ({type(e).__name__}: {e}): ask for a fresh export, '
            'or repair it by printing it to a new PDF'
        ) from None
    if n == 0:
        raise UserError(f'{what} {path}: the PDF has no pages')
    return n


def shown_path(path, folder):
    """How a product names a file: relative to folder, with forward slashes; only the file name when it lies outside
    folder. So a product says nothing about the computer it was made on."""
    try:
        rel = os.path.relpath(path, folder)
    except ValueError:  # another drive on Windows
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
    """The products of one run. Write each one to path(name). When the block ends without an error they are fsynced and
    moved into out_dir, the manifest last, so a manifest always describes a complete set. On an error the staging folder
    is deleted."""

    def __init__(self, out_dir, manifest=None):
        """out_dir = the final folder; manifest = the name of the file to move last, or None."""
        self.out, self.manifest, self.dir = os.path.abspath(out_dir), manifest, None

    def __enter__(self):
        """Create out_dir if needed, and the staging folder inside it (the same disk, so that moving a file is one
        rename)."""
        os.makedirs(self.out, exist_ok=True)
        self.dir = tempfile.mkdtemp(prefix='.staging-', dir=self.out)
        return self

    def path(self, name):
        """Where to write the product called name."""
        return os.path.join(self.dir, name)

    def __exit__(self, exc_type, exc, tb):
        """Without an error: check that every target can be replaced, then move the products into place. Always: delete
        the staging folder."""
        try:
            if exc_type is None:
                names = sorted(os.listdir(self.dir), key=lambda n: n == self.manifest)
                for n in names:  # refuse before moving anything if a target is locked (open in a viewer)
                    target = os.path.join(self.out, n)
                    if os.path.exists(target):
                        probe = target + '.lock-check'
                        try:
                            os.replace(target, probe)
                            os.replace(probe, target)
                        except OSError:
                            raise UserError(
                                f'cannot replace {target}: close it in other programs and run again; nothing was '
                                'changed'
                            ) from None
                for n in names:
                    with open(self.path(n), 'rb+') as fh:
                        os.fsync(fh.fileno())
                    os.replace(self.path(n), os.path.join(self.out, n))
        finally:
            shutil.rmtree(self.dir, ignore_errors=True)
        return False
