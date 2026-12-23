"""Dates as documents print them: '5 May 2026', '10/Oct/2023', '13.12.2025', '2024年11月', 'Juin 2023', '2026'.

readings()  what one printed date can mean
settle()    the one meaning of each date of a course, where '6/10/2026' is read the way the other dates are written
"""

import re
import unicodedata

YEAR = re.compile(r'(?<!\d)(?:19|20)\d\d(?!\d)')
_YEAR_FIRST = re.compile(r'(?<!\d)((?:19|20)\d\d)\s*[-/.年년]\s*(\d{1,2})(?!\d)(?:\s*[-/.月월]\s*(\d{1,2})(?!\d))?')
_YEAR_LAST = re.compile(r'(?<!\d)(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*((?:19|20)\d\d)(?!\d)')
_MONTH_YEAR = re.compile(r'(?<![\d/.-])(\d{1,2})\s*[-/.]\s*((?:19|20)\d\d)(?!\d)')
_DAY = re.compile(r'(?<!\d)(\d{1,2})(?!\d)')
# English, French, German, Spanish, Italian and Portuguese, without accents; a word of 3 or more letters that starts one
# counts
MONTHS = [
    name.split()
    for name in (
        'january janvier januar enero gennaio janeiro',
        'february fevrier februar febrero febbraio fevereiro',
        'march mars marz maerz marzo marco',
        'april avril abril aprile',
        'may mai mayo maggio maio',
        'june juin juni junio giugno junho',
        'july juillet juli julio luglio julho',
        'august aout agosto',
        'september septembre septiembre settembre setembro',
        'october octobre oktober octubre ottobre outubro',
        'november novembre noviembre novembro',
        'december decembre dezember diciembre dicembre dezembro',
    )
]


def _month(word):
    """The number of the month a word names, in full or shortened to 3 or more letters; None for any other word."""
    return next(
        (i for i, names in enumerate(MONTHS, 1) if len(word) >= 3 and any(name.startswith(word) for name in names)),
        None,
    )


def _valid(year, month, day=0):
    """[(year, month, day)] when the month and the day can exist, else []."""
    return [(int(year), int(month), int(day))] if 1 <= int(month) <= 12 and 0 <= int(day) <= 31 else []


def readings(text):
    """Every meaning of a printed date, as [(year, month, day)] with 0 for a part it does not state. Two meanings when
    day and month cannot be told apart ('6/10/2026': the day-first one comes first); [] when it has no 4-digit year."""
    text = str(text or '')
    years = YEAR.findall(text)
    if not years:
        return []
    m = _YEAR_LAST.search(text)
    if m:
        a, b, year = m.groups()
        found = _valid(year, b, a) + _valid(year, a, b)
        if found:
            return list(dict.fromkeys(found))
    m = _YEAR_FIRST.search(text)
    if m and not (
        m.group(3) is None and int(m.group(2)) == (int(m.group(1)) + 1) % 100
    ):  # 2025-26 is a session, not a month
        found = _valid(m.group(1), m.group(2), m.group(3) or 0)
        if found:
            return found
    plain = ''.join(ch for ch in unicodedata.normalize('NFKD', text) if not unicodedata.combining(ch)).casefold()
    month = next(filter(None, map(_month, re.findall(r'[^\W\d_]+', plain))), None)
    if month:
        day = _DAY.search(plain)
        return _valid(years[0], month, day.group(1) if day else 0) or [(int(years[0]), month, 0)]
    m = _MONTH_YEAR.search(text)
    return (_valid(m.group(2), m.group(1)) if m else []) or [(int(years[0]), 0, 0)]


def settle(texts):
    """({key: (year, month, day)}, [keys still ambiguous]) of the printed dates {key: text}. A date with two meanings is
    read as the course's other all-number dates are written: '6/10/2026' is 6 October next to '18/02/2026'. With no such
    date, or with both ways of writing among them, only its year is certain. A text without a year is left out."""
    found = {key: readings(text) for key, text in texts.items()}
    day_first = month_first = False
    for key, means in found.items():
        m = _YEAR_LAST.search(str(texts[key] or ''))
        if m and len(means) == 1:
            day_first |= int(m.group(1)) > 12
            month_first |= int(m.group(2)) > 12
    settled, unclear = {}, []
    for key, means in found.items():
        if len(means) == 2 and day_first == month_first:
            settled[key] = (means[0][0], 0, 0)
            unclear.append(key)
        elif means:
            settled[key] = means[-1 if month_first and len(means) == 2 else 0]
    return settled, unclear
