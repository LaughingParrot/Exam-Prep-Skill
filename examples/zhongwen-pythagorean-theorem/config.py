import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'skills', 'exam-prep-slides', 'scripts'))
from plan import *
from checks import HYP, LADDER

SLIDES = 'slides.pdf'
OUTPUT_PDF = '勾股定理 复习讲义.pdf'
OUTPUT_INDEX = '勾股定理 题目索引.xlsx'
# Chinese text is drawn with a CJK font installed on the machine (Microsoft YaHei, SimHei or Noto Sans CJK).

# ---- sources: the paper holds its own answers (参考答案) below the questions
source('qizhong24', 'shiti_2024.pdf', 'exam', title='期中考试 数学', date='2024年11月', total=20)

# ---- topics
topic('dingli', '勾股定理', slides=(2, 3))
topic('ni', '逆定理', slides=(4, 4))
topic('yingyong', '实际应用', slides=(5, 5))

# ---- questions
question('dingli', [At('qizhong24', '1', 1, marks=5)],
    q=[T('直角三角形的两条直角边分别为 6 和 8，求斜边的长。')],
    a=[T('10'), AI(rf'由勾股定理：$c = \sqrt{{6^2 + 8^2}} = \sqrt{{100}} = {HYP:g}$。')],
    answer=Key('qizhong24', 1), by='key+ai', hint='两条直角边的平方和等于斜边的平方。')

question('ni', [At('qizhong24', '2', 1, marks=5)],
    q=[T('三角形三边长为 9、12、15，判断它是不是直角三角形，并说明理由。')],
    a=[T(r'是，因为 $81 + 144 = 225$'),
       N(r'即 $9^2 + 12^2 = 15^2$，由勾股定理的逆定理，它是直角三角形。')],
    answer=Key('qizhong24', 1))

question('yingyong', [At('qizhong24', '3', 1, marks=10)],
    q=[T('一架 5 米长的梯子靠在墙上，梯子底端离墙 3 米，梯子顶端离地面多高？')],
    a=[T('4 米'),
       Diagram({'top': dict(at=(0.2, 0.08), text='梯子顶端', shape='none'),
                'corner': dict(at=(0.2, 0.92), text='墙角', shape='none'),
                'foot': dict(at=(0.8, 0.92), text='梯子底端', shape='none')},
               [('top', 'corner', '墙 ? 米'), ('corner', 'foot', '3 米'), ('foot', 'top', '梯子 5 米')], h=160, size=13),
       AI(rf'墙、地面和梯子构成直角三角形，梯子是斜边：$h = \sqrt{{5^2 - 3^2}} = \sqrt{{16}} = {LADDER:g}$ 米。')],
    answer=Key('qizhong24', 1), by='key+ai', taught=[2])
