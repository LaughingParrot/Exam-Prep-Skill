"""The rules that must hold for any subject and any language, tested on the functions that carry them."""

import os
import sys
import tempfile
import unittest

from fixture import SCRIPTS, make_course, run

sys.path.insert(0, SCRIPTS)
from examprep.core import dates  # noqa: E402
from examprep.core.errors import UserError  # noqa: E402
from examprep.core.labels import pages_text, range_text  # noqa: E402
from examprep.core.privacy import mask  # noqa: E402
from examprep.drawing import elements  # noqa: E402
from examprep.drawing.colours import readable  # noqa: E402
from examprep.drawing.elements import marker  # noqa: E402
from examprep.drawing.templates import register_template  # noqa: E402
from examprep.reading.slide_kinds import kind_of  # noqa: E402
from examprep.reading.slidemap import SlideMap  # noqa: E402
from examprep.reading.text import normal, run_together, words  # noqa: E402


class Titles(unittest.TestCase):
    """kind_of(): a title counts as boilerplate only when it is nothing else."""

    def test_boilerplate(self):
        for title, kind in {
            'Agenda': 'agenda',
            'Outline': 'agenda',
            'Learning objectives': 'agenda',
            'Summary': 'summary',
            'References': 'admin',
            'Questions?': 'admin',
            'Thank you': 'admin',
        }.items():
            with self.subTest(title):
                self.assertEqual(kind_of(title), kind)

    def test_subject_titles_are_content(self):
        for title in (
            'Reference frames',
            'Reference electrodes',
            'Overview of the nervous system',
            'Question-1',
            'Question 3: elasticity',
            'Outline of a proof',
            'Newton',
            'Le théorème de Pythagore',
            '勾股定理',
        ):
            with self.subTest(title):
                self.assertEqual(kind_of(title), 'content')


class Languages(unittest.TestCase):
    """words() and normal() keep the letters of every script."""

    def test_every_script_has_words(self):
        for text in (
            'supply and demand',
            'révolution française',
            'закон Ньютона',
            'νόμος του Νεύτωνα',
            '勾股定理',
            'ニュートンの法則',
            '뉴턴의 법칙',
            'قانون نيوتن',
            'न्यूटन का नियम',
            'กฎของนิวตัน',
        ):
            with self.subTest(text):
                self.assertTrue(list(words(text)))
                self.assertTrue(normal(text))

    def test_different_texts_differ(self):
        self.assertNotEqual(normal('勾股定理'), normal('牛顿定律'))
        self.assertNotEqual(normal('закон'), normal('масса'))

    def test_scripts_without_spaces_do_not_run_together(self):
        self.assertEqual(run_together('请说明温度变化怎样影响化学平衡的位置并举出一个工业生产中的例子' * 4)[0], [])

    def test_list_markers(self):
        for text, mark in {
            '(a) one': '(a)',
            'ii. two': 'ii.',
            '3) three': '3)',
            '① four': '①',
            '二、 five': '二、',
            'a cat': '',
            '<b>(b)</b> x': '(b)',
        }.items():
            with self.subTest(text):
                self.assertEqual(marker(text), mark)


class Helpers(unittest.TestCase):
    """Small shared functions."""

    def test_page_texts(self):
        self.assertEqual((range_text((3, 3)), range_text((3, 5))), ('p. 3', 'pp. 3-5'))
        self.assertEqual((pages_text([3]), pages_text([3, 4, 5]), pages_text([7, 3])), ('p.3', 'p.3–5', 'p.3, 7'))

    def test_readable_ink(self):
        self.assertEqual(readable('#FFFFFF', '#FFFFFF'), '#000000')
        self.assertEqual(readable('#000000', '#000000'), '#FFFFFF')
        self.assertEqual(readable('#1F3864', '#FFFFFF'), '#1F3864')

    def test_unknown_template_field(self):
        with self.assertRaises(UserError):
            register_template('t', colour='#000000')


class Suggestions(unittest.TestCase):
    """The slide map of a small deck."""

    def test_deck(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_course(tmp)
            smap = SlideMap.open(os.path.join(tmp, 'deck.pdf'), os.path.join(tmp, 'work'))
            self.assertEqual((smap.n, smap.outline), (8, [('Equilibrium', 1), ('Kinetics', 5)]))
            self.assertEqual(smap.title(6), 'Kinetics part 2')
            self.assertIn(smap.suggest('a common mistake in kinetics')[0][0], range(5, 9))
            self.assertIsNotNone(smap.find_text(6, 'Worked example'))
            with self.subTest('output on a console that is not UTF-8'):
                got = run(tmp, 'scan.py', 'slides', 'deck.pdf', 'work', '--style', '2', PYTHONIOENCODING='ascii')
                self.assertEqual(got.outcome, 'clean', got.output)


class Dates(unittest.TestCase):
    """Dates as printed, in several languages."""

    def test_readings(self):
        for text, expected in (
            ('5 May 2026', (2026, 5, 5)),
            ('10/Oct/2023', (2023, 10, 10)),
            ('13.12.2025', (2025, 12, 13)),
            ('2024年11月', (2024, 11, 0)),
            ('mardi 5 mars 2024', (2024, 3, 5)),
            ('12 février 2025', (2025, 2, 12)),
            ('2026-03-05', (2026, 3, 5)),
            ('10/2023', (2023, 10, 0)),
            ('Session 2025-26', (2025, 0, 0)),
            ('2026', (2026, 0, 0)),
        ):
            with self.subTest(text):
                self.assertEqual(dates.readings(text), [expected])
        self.assertEqual(dates.readings('no year'), [])

    def test_day_or_month_first(self):
        self.assertEqual(dates.settle({'a': '18/02/2026', 'b': '6/10/2026'})[0]['b'], (2026, 10, 6))
        self.assertEqual(dates.settle({'a': '02/18/2026', 'b': '6/10/2026'})[0]['b'], (2026, 6, 10))
        self.assertEqual(dates.settle({'b': '6/10/2026'}), ({'b': (2026, 0, 0)}, ['b']))


class Cutting(unittest.TestCase):
    """A text cut in two keeps its markup and its equations whole."""

    def test_cut_text(self):
        for text, room, expected in (
            ('one <b>two three</b> four', 16, ('one <b>two</b>', '<b>three</b> four')),
            ('光合作用是植物的过程', 5, ('光合作用是', '植物的过程')),
            ('a $x y$ b', 6, ('a', '$x y$ b')),
            ('word', 2, None),
        ):
            with self.subTest(text):
                self.assertEqual(elements.cut_text(text, lambda t, room=room: len(t) <= room), expected)


class Masking(unittest.TestCase):
    """mask(): personal data goes, the description of the problem stays."""

    def test_personal_data_goes(self):
        for text, expected in {
            'write to jane.doe+x@uni.example.edu please': 'write to [e-mail] please',
            r'see D:\Study\Jane Doe\My Course\quiz 2.pdf now': 'see [path] now',
            'in /srv/jane/course/out it fails': 'in [path] it fails',
            'the table in midsem_2024.pdf overlaps': 'the table in [file] overlaps',
            'call +91 98765 43210 today': 'call [number] today',
            'roll 2023A7PS0965P and 20230965': 'roll [id] and [number]',
            'key ' + 'sk-' + 'x1' * 12: 'key [key]',
            'at https://uni.example.edu/a?u=jane': 'at [link]',
        }.items():
            with self.subTest(expected):
                self.assertEqual(mask(text), expected)

    def test_private_words_go(self):
        self.assertEqual(mask('Jane Doe takes ECON 101.', ['jane doe', 'ECON 101']), '[private] takes [private].')

    def test_the_problem_stays(self):
        for text in (
            'KEY/SKIM/SKIP and 1/2 of slide 12 in 2024, q0 -> q1',
            r'$\frac{a}{b}$ is cut off on page 12-S1, build.py warns shrunk',
            '光合作用 overlaps the table',
        ):
            with self.subTest(text):
                self.assertEqual(mask(text), text)


if __name__ == '__main__':
    unittest.main()
