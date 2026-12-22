"""The rules that must hold for any subject and any language, tested on the functions that carry them."""
import os
import sys
import tempfile
import unittest

from fixture import SCRIPTS, make_course, run

sys.path.insert(0, SCRIPTS)
from base import UserError, pages_text, range_text  # noqa: E402
from elements import marker  # noqa: E402
from looks import readable, register_template  # noqa: E402
from reading import normal, run_together, words  # noqa: E402
from slidemap import SlideMap, kind_of  # noqa: E402


class Titles(unittest.TestCase):
    """kind_of(): a title counts as boilerplate only when it is nothing else."""

    def test_boilerplate(self):
        for title, kind in {'Agenda': 'agenda', 'Outline': 'agenda', 'Learning objectives': 'agenda', 'Summary': 'summary', 'References': 'admin',
                            'Questions?': 'admin', 'Thank you': 'admin'}.items():
            with self.subTest(title):
                self.assertEqual(kind_of(title), kind)

    def test_subject_titles_are_content(self):
        for title in ('Reference frames', 'Reference electrodes', 'Overview of the nervous system', 'Question-1', 'Question 3: elasticity', 'Outline of a proof',
                      'Newton', 'Le théorème de Pythagore', '勾股定理'):
            with self.subTest(title):
                self.assertEqual(kind_of(title), 'content')


class Languages(unittest.TestCase):
    """words() and normal() keep the letters of every script."""

    def test_every_script_has_words(self):
        for text in ('supply and demand', 'révolution française', 'закон Ньютона', 'νόμος του Νεύτωνα', '勾股定理', 'ニュートンの法則', '뉴턴의 법칙',
                     'قانون نيوتن', 'न्यूटन का नियम', 'กฎของนิวตัน'):
            with self.subTest(text):
                self.assertTrue(list(words(text)))
                self.assertTrue(normal(text))

    def test_different_texts_differ(self):
        self.assertNotEqual(normal('勾股定理'), normal('牛顿定律'))
        self.assertNotEqual(normal('закон'), normal('масса'))

    def test_scripts_without_spaces_do_not_run_together(self):
        self.assertEqual(run_together('请说明温度变化怎样影响化学平衡的位置并举出一个工业生产中的例子' * 4)[0], [])

    def test_list_markers(self):
        for text, mark in {'(a) one': '(a)', 'ii. two': 'ii.', '3) three': '3)', '① four': '①', '二、 five': '二、', 'a cat': '', '<b>(b)</b> x': '(b)'}.items():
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


if __name__ == '__main__':
    unittest.main()
