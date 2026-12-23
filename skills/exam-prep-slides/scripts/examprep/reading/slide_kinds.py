"""What a slide's title says about it: its kind (content, agenda, summary, admin), in several languages, and its
terms."""

import re
from collections import Counter

from examprep.reading.text import words

KINDS = ('content', 'divider', 'agenda', 'summary', 'admin')


# A slide's kind from its title, in the languages decks are most often written in; the model corrects any other with
# "kind" in
# slide_reads.json or with retag(). A word that also starts ordinary titles ("Reference frames", "Overview of
# glycolysis",
# "Question types") counts only when it is the whole title, apart from _TAIL.
_TAIL = (
    r"(?:\s*(?:(?:and|&|et|y|und)\s+\w+|\([^)]*\)|(?:of|for)\s+(?:today|(?:the|this|today'?s)\s+(?:lecture|talk|"
    r"session|class|day|course|module|chapter|unit))|[?!.:…？！]+))*\s*$"
)
ADMIN = re.compile(
    r'^\s*(?:(?:thank\s*you|thanks|any\s+questions|acknowledg|bibliogra|merci\b|remerciements|gracias\b'
    r'|agradecimientos|danke\b|vielen\s+dank|danksagung'
    r'|literaturverzeichnis|grazie\b|obrigad|谢谢|謝謝|致谢|参考文献|參考文獻|ありがとう|ご清聴|質疑応答)'
    r'|(?:questions?|q\s*&\s*a|references?(?:\s+\d+)?|r[ée]f[ée]rences|referencias|literatur|fragen|preguntas)'
    + _TAIL
    + ')',
    re.I,
)
AGENDA = re.compile(
    r"^\s*(?:(?:today['’]?s|lecture|session|class|course)\s+(?:agenda|outline|contents|overview|plan)\b"
    r"|table\s+of\s+contents|plan\s+of\s+(?:the\s+)?(?:talk|lecture)"
    r"|points?\s+to\s+be\s+covered|topics?\s+(?:to\s+be\s+)?covered|learning\s+(?:objectives|outcomes|goals)"
    r"|plan\s+du\s+(?:cours|chapitre)|ordre\s+du\s+jour"
    r"|objectifs\s+d['’]apprentissage|objetivos\s+de\s+aprendizaje|lernziele|目录|目錄|目次|大纲|大綱|学习目标|學習目標|アジェンダ"
    r"|(?:agenda|outline|contents|overview|topics\s+covered|sommaire|plan|[íi]ndice|contenidos?|inhalt"
    r"|inhaltsverzeichnis|gliederung|[üu]bersicht)" + _TAIL + ")",
    re.I,
)
SUMMARY = re.compile(
    r'^\s*(?:(?:summary|recap|review|conclusions?|key\s+takeaways|r[ée]sum[ée]|r[ée]capitulatif|resumen'
    r'|conclusi[oó]n(?:es)?|zusammenfassung|fazit)\b|总结|總結|小结|小結|まとめ)',
    re.I,
)
STOP = set(
    '''
    a an the and or of to in on for with by from at as is are was were be been being this that these those it
    its which what when where who how why not no yes can will would should could may might must do does did
    has have had into than then there their them they we you your our us he she his her i if else so such each
    any all both either neither over under per via also more most less least only just very same other another
    between within without about above below up down out one two three four five six seven eight nine ten
    first second third use used using given find show let following example examples slide slides figure fig
    chapter module unit lecture part section page
    '''.split()
)


def kind_of(title):
    """The kind a slide's title states: 'admin' (thanks, questions, references), 'agenda', 'summary', else 'content'."""
    for kind, pattern in (('admin', ADMIN), ('agenda', AGENDA), ('summary', SUMMARY)):
        if pattern.search(title):
            return kind
    return 'content'


def terms(text):
    """Counter of the key terms of a text: its words without the STOP words."""
    return Counter(w for w in words(text) if w not in STOP)
