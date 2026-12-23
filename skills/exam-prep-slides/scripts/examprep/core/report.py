"""Verification reports, and the STATUS line every command ends with."""

import sys
from dataclasses import asdict, dataclass


@dataclass
class Finding:
    """One result of a check.
    level    'error' (must be fixed), 'warn' (look, then fix or accept) or 'info' (nothing to do)
    page     slide or page number, or None when it is about the whole document
    code     short name of the check (all are listed in references/readings.md)
    message  what was found and what to do about it"""

    level: str  # 'error' (must be fixed), 'warn' (look, then fix or accept) or 'info'
    page: int | None
    code: str
    message: str


class Report:
    """What the checks of one run found. A warning is turned into info when its page was accepted ("checked": true) or,
    for a finding about the whole document, when its code was accepted with a reason ("accept": {code: reason})."""

    def __init__(self, name, pages=(), codes=None):
        """name = what was checked; pages = page numbers accepted with "checked": true; codes = {code: reason} accepted
        for the whole document."""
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
        print(
            f"VERIFY {self.name}: {len(self.of('error'))} errors, {len(self.of('warn'))} warnings, "
            f"{len(self.of('info'))} notes"
        )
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
