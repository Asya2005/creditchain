"""Спільна бібліотека збирання звітів .docx на основі зразка (стилі, поля, титульний аркуш).
Нумерація рисунків і таблиць наскрізна; посилання на них розв'язуються за ключем (два проходи)."""
import copy
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
import docx
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = r"C:\Users\nasni\OneDrive\Рабочий стол\уник 4\мультимедіа\пз1_Никифорова_А.Д._ПЗПІ-23-7.docx"
OUTDIR = r"C:\Users\nasni\OneDrive\Рабочий стол\уник 4\блокчейн"
SCR = os.path.join(ROOT, "docs", "screens")
REPO = "https://github.com/Asya2005/creditchain"
DISCIPLINE = "Технології блокчейн"


def fmt(x, nd=3):
    return f"{x:.{nd}f}".replace(".", ",")


def sep(n):
    return f"{n:,.0f}".replace(",", "\u00a0")


class Report:
    def __init__(self, lab_no, topic, numbers=None, dry=False, discipline=DISCIPLINE):
        self.dry = dry
        self.numbers = numbers if numbers is not None else {}
        self.newnum = {}
        self.nfig = self.ntab = 0
        if dry:
            return
        d = self.d = docx.Document(SAMPLE)
        body = d.element.body
        self.tpl_tblPr = copy.deepcopy(d.tables[0]._tbl.tblPr)
        for el in list(body)[42:-1]:
            body.remove(el)
        for rid, rel in list(d.part.rels.items()):
            if rel.reltype.endswith("/image"):
                d.part.drop_rel(rid)
        tp = d.paragraphs
        self._set(tp[13], f"Лабораторна робота №{lab_no}")
        self._set(tp[14], f"з дисципліни: «{discipline}»")
        self._set(tp[15], f"на тему: «{topic}»")
        self._set(tp[28], "Команда: Никифорова А.Д., внесок 100 %")
        self._set(tp[41], "Харків 2026")

    @staticmethod
    def _set(par, text):
        runs = par.runs
        if not runs:
            par.add_run(text)
            return
        runs[0].text = text
        for r in runs[1:]:
            r._r.getparent().remove(r._r)

    # ---------------------------------------------------------- посилання
    def fig(self, key):
        return f"рисунок {self.numbers.get(key, '?')}"

    def tab(self, key):
        return f"таблиця {self.numbers.get('t:' + key, '?')}"

    # ---------------------------------------------------------- текст
    def H1(self, text, page_break=False):
        if self.dry:
            return
        p = self.d.add_paragraph(text, style=self.d.styles["Heading 1"])
        if page_break:
            p.paragraph_format.page_break_before = True

    def H2(self, text):
        if not self.dry:
            self.d.add_paragraph(text, style=self.d.styles["Heading 2"])

    def H3(self, text):
        if not self.dry:
            self.d.add_paragraph(text, style=self.d.styles["Heading 3"])

    def P(self, text):
        if not self.dry:
            return self.d.add_paragraph(text)

    def BUL(self, items):
        if self.dry:
            return
        for it in items:
            self.d.add_paragraph("– " + it)

    def CODE(self, text, size=8):
        if self.dry:
            return
        lines = text.strip("\n").splitlines()
        wrapped = []
        for ln in lines:
            while len(ln) > 98:
                wrapped.append(ln[:98])
                ln = "        " + ln[98:]
            wrapped.append(ln)
        p = self.d.add_paragraph(style=self.d.styles["Code"])
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(6)
        p.add_run("\n".join(wrapped)).font.size = Pt(size)

    def CODE_FILE(self, path, start, end, size=8):
        """Фрагмент файлу репозиторію за номерами рядків (1-based, включно)."""
        lines = open(os.path.join(ROOT, path), encoding="utf-8").read().splitlines()[start - 1:end]
        base = min((len(l) - len(l.lstrip()) for l in lines if l.strip()), default=0)
        self.CODE("\n".join(l[base:] for l in lines), size)

    def CODE_FN(self, path, name, size=8):
        """Функція Solidity з NatSpec-коментарем зверху."""
        import re as _re
        lines = open(os.path.join(ROOT, path), encoding="utf-8").read().splitlines()
        start = next(i for i, l in enumerate(lines) if _re.search(rf"\bfunction {name}\b", l))
        s_ = start
        while s_ > 0 and lines[s_ - 1].strip().startswith(("///", "// slither")):
            s_ -= 1
        depth, out, seen = 0, lines[s_:start], False
        for l in lines[start:]:
            out.append(l)
            depth += l.count("{") - l.count("}")
            seen = seen or "{" in l
            if seen and depth == 0:
                break
        self.CODE("\n".join(l for l in out), size)

    def CODE_PYFN(self, path, name, size=8):
        """Метод Python за назвою (до наступного методу того ж рівня)."""
        lines = open(os.path.join(ROOT, path), encoding="utf-8").read().splitlines()
        start = next(i for i, l in enumerate(lines) if l.lstrip().startswith(f"def {name}("))
        ind = len(lines[start]) - len(lines[start].lstrip())
        out = [lines[start]]
        for l in lines[start + 1:]:
            if l.strip() and (len(l) - len(l.lstrip())) <= ind and not l.lstrip().startswith(("#", ")")):
                break
            out.append(l)
        while out and not out[-1].strip():
            out.pop()
        base = min(len(l) - len(l.lstrip()) for l in out if l.strip())
        self.CODE("\n".join(l[base:] for l in out), size)

    # ---------------------------------------------------------- рисунок
    def FIG(self, key, caption, width=16.0, fname=None):
        self.nfig += 1
        self.newnum[key] = f"{self.nfig}"
        if self.dry:
            return
        path = os.path.join(SCR, (fname or key) + ".png")
        p = self.d.add_paragraph(style=self.d.styles["Picture"])
        p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(path, width=Cm(width))
        self.d.add_paragraph(f"Рисунок {self.nfig} – {caption}", style=self.d.styles["Figure caption"])

    def CONCL(self, text):
        """Висновок під графіком (обов'язковий за методичкою)."""
        self.P("Висновок: " + text)

    # ---------------------------------------------------------- таблиця
    def TABLE(self, key, caption, headers, data, widths_cm, center_cols=(), size=None):
        self.ntab += 1
        self.newnum["t:" + key] = f"{self.ntab}"
        self.numbers.setdefault("t:" + key, f"{self.ntab}")
        if self.dry:
            return
        d = self.d
        d.add_paragraph(f"Таблиця {self.ntab} – {caption}", style=d.styles["Table caption"])
        t = d.add_table(rows=1 + len(data), cols=len(headers))
        tbl = t._tbl
        tbl.remove(tbl.tblPr)
        tbl.insert(0, copy.deepcopy(self.tpl_tblPr))
        tw = [int(w * 567) for w in widths_cm]
        for gc, w in zip(tbl.tblGrid.findall(qn("w:gridCol")), tw):
            gc.set(qn("w:w"), str(w))
        for ri, row in enumerate([headers] + data):
            tr = t.rows[ri]._tr
            trPr = tr.get_or_add_trPr()
            trPr.append(OxmlElement("w:cantSplit"))
            if ri == 0:
                trPr.append(OxmlElement("w:tblHeader"))
            if isinstance(row, tuple):
                merged = t.rows[ri].cells[0].merge(t.rows[ri].cells[len(headers) - 1])
                par = merged.paragraphs[0]
                par.style = d.styles["Cell"]
                par.add_run(row[1]).bold = True
                par.paragraph_format.keep_with_next = True
                continue
            for ci, val in enumerate(row):
                cell = t.rows[ri].cells[ci]
                cell.width = docx.shared.Twips(tw[ci])
                par = cell.paragraphs[0]
                par.style = d.styles["Cell"]
                run = par.add_run(str(val))
                if size:
                    run.font.size = Pt(size)
                if ri == 0:
                    par.paragraph_format.keep_with_next = True
                    par.alignment = 1
                elif ci in center_cols:
                    par.alignment = 1
        d.add_paragraph()

    def finish(self, out_name, title):
        if self.dry:
            return
        self.d.core_properties.title = title
        self.d.core_properties.author = "Никифорова А.Д."
        path = os.path.join(OUTDIR, out_name)
        self.d.save(path)
        print("збережено", path)


def build(lab_no, topic, out_name, content):
    """Два проходи: перший збирає номери рисунків і таблиць, другий формує документ."""
    r1 = Report(lab_no, topic, dry=True)
    content(r1)
    nums = {**{k: v for k, v in r1.newnum.items()}}
    r2 = Report(lab_no, topic, numbers=nums)
    content(r2)
    r2.finish(out_name, f"Лабораторна робота №{lab_no}. {topic}")
    assert r2.newnum == nums, "нумерація змінилась між проходами"
