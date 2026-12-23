"""The words around a question: its label, where it was asked, its marks, its footer and its footnote."""

import os

from examprep.core.labels import pages_text
from examprep.drawing import typeset as ts
from examprep.drawing.elements import Text

MAX_PLACES = 3  # places listed in a label or footer; more are counted and left to the index
FOOTER_CHARS = 150  # a question's footer takes one line up to this length, two lines beyond it


def asked(plan, p):
    """Where a place is, in a few words: 'Tutorial 3, Q2', 'Final 2024, Q7(b)', 'Slide 32'. The
    name and the label are escaped (typeset.literal): they are shown as typed, whatever characters they hold."""
    s = plan.sources[p.source]
    if s.kind == 'slides':
        plain = p.label.strip().lower() in (str(p.page), f'slide {p.page}', f'p.{p.page}')
        return f'Slide {p.page}' + ('' if plain else f', {ts.literal(p.shown)}')
    return ts.literal(f'{s.name}, {p.shown}')


def marks_of(p):
    """' [6 marks]' for a place, or '' when it states none."""
    return f' [{p.marks:g} mark{"" if p.marks == 1 else "s"}]' if p.marks is not None else ''


def label(plan, q):
    """The question's label on its slide: where it was asked (the newest place first), with the marks printed there."""
    first = asked(plan, q.places[0]) + marks_of(q.places[0])
    more = [asked(plan, p) for p in q.places[1:]]
    if len(more) > MAX_PLACES - 1:
        more = more[: MAX_PLACES - 1] + [f'{len(q.places) - MAX_PLACES} more']
    return first + (f' (also {"; ".join(more)})' if more else '')


def with_label(elements, text):
    """The question's elements with its label in bold in front: inside the first paragraph when it is plain text, else
    on a line of its own."""
    head = elements[0] if elements else None
    if isinstance(head, Text) and not head.bullet and not head.ai and not head.bold:
        return [head.prefixed(f'<b>{text}.</b> ')] + list(elements[1:])
    return [Text(f'<b>{text}</b>', after=6)] + list(elements)


def footer(plan, q):
    """The source line(s) of a question's slides: every place it was asked (newest source first) with its file and page,
    then where its answer is. One line when both parts are short."""

    def where(p):
        s = plan.sources[p.source]
        file = '' if s.name == s.stem or s.kind == 'slides' else f' – {ts.literal(os.path.basename(s.file))}'
        return (
            f'{asked(plan, p)}{(f" [{p.marks:g} m]" if p.marks is not None else "")}{file} p.{p.page}'
            if s.kind != 'slides'
            else asked(plan, p)
        )

    places = [where(p) for p in q.places]
    if len(places) > MAX_PLACES:
        places = places[: MAX_PLACES - 1] + [f'{len(places) - MAX_PLACES + 1} more in the question index']
    question = ('Asked in: ' if len(q.places) > 1 else 'Question: ') + ' · '.join(places)
    if q.by == 'ai':
        answer = 'Answer: solved by AI*'
    else:
        s = plan.sources[q.answer.source]
        answer = (
            f'Answer: {ts.literal(os.path.splitext(os.path.basename(s.answers))[0])} {pages_text(q.answer.pages)}'
            + (' + AI-completed steps*' if q.by == 'key+ai' else '')
        )
    return [f'{question}   |   {answer}'] if len(question) + len(answer) <= FOOTER_CHARS else [question, answer]


def footnote(q):
    """The footnote that explains the * of an AI answer or an AI-completed one; None for an official answer."""
    return {
        'ai': '* Solved by AI: no source answers it. The method is the one these slides teach.',
        'key+ai': '* Lines marked * were completed by AI; everything else is the official answer.',
    }.get(q.by)
