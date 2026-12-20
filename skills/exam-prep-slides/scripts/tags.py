"""The corner tags, defined once. Every tag has a fixed colour, label and meaning; the legend page, the corner
triangles and the label prefixes all come from here. Do not restyle a tag in a config or add ad-hoc tags.

key  colour    label    drawn on                         meaning
K    green     KEY      original slide                   exam topic: past papers ask it
S    amber     SKIM     original slide                   background, or only 1-2 mark theory
X    grey      SKIP     original slide                   never asked, admin, or a repeat
V    blue      SOLVE    inserted question/solution page  solve set, question or solution (page labels <slide>-S<k>)
I    purple    IDEA     inserted idea slide              explains a step a slide leaves out (page labels <slide>-I<k>)
"""
TAGS = {
    'K': ('#2E7D32', 'KEY', 'Exam topic – solved questions follow this group of slides.', 7.5),
    'S': ('#F2A900', 'SKIM', 'Little use – background, or only 1–2 mark theory in past papers.', 7.5),
    'X': ('#9E9E9E', 'SKIP', 'No use for the exam – never asked, admin, or a repeat of an earlier section.', 7.5),
    'V': ('#1565C0', 'SOLVE', 'Inserted question or solution page.', 7.5),
    'I': ('#9575CD', 'IDEA', 'Inserted idea slide – explains a step the slide before it leaves out.', 7.5),
}
ORDER = 'KSXVI'
