"""PDF downloads: BUBT-style Class Routine (single section & full university),
BUBT-style Exam Routine (grouped by Intake + Section with auto-assigned Invigilators),
student exam routine, and teacher exam duty.

Font: DM Sans (in the fonts folder).
"""
from collections import OrderedDict
from datetime import date, datetime
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace

import academic
from textfmt import fmt_ampm, fmt_code

FONTS = Path(__file__).parent / "fonts"
INK = (36, 55, 70)            # text  #243746
PRIMARY = (85, 185, 200)      # primary #55B9C8
SECONDARY = (145, 213, 223)   # secondary #91D5DF
MINT = (215, 245, 232)        # mint #D7F5E8
SIDEBAR = (234, 244, 247)     # sidebar #EAF4F7
BORDER = (220, 233, 237)      # border #DCE9ED
MUTED = (110, 130, 142)

# Sat..Fri order matching university timetable layout (Python weekday: Mon=0..Sun=6)
DAY_SHORT = {5: "SAT", 6: "SUN", 0: "MON", 1: "TUE", 2: "WED", 3: "THR", 4: "FRI"}
SAT_FIRST_ORDER = [5, 6, 0, 1, 2, 3, 4]


class Doc(FPDF):
    def __init__(self, title, subtitle="", landscape=True, auto_page=True):
        super().__init__(orientation="L" if landscape else "P", unit="mm", format="A4")
        self.doc_title, self.doc_subtitle = title, subtitle
        self.set_margins(10, 10, 10)
        self.set_auto_page_break(True, margin=14)
        self.add_font("DM Sans", "", str(FONTS / "DMSans-Regular.ttf"))
        self.add_font("DM Sans", "B", str(FONTS / "DMSans-Bold.ttf"))
        self.add_font("DM Sans SemiBold", "", str(FONTS / "DMSans-SemiBold.ttf"))
        self.alias_nb_pages()
        if auto_page:
            self.add_page()

    # ---- page parts
    def header(self):
        self.set_fill_color(*PRIMARY)
        self.rect(0, 0, self.w, 3, style="F")
        self.set_xy(10, 7)
        self.set_font("DM Sans", "", 9)
        self.set_text_color(*MUTED)
        self.cell(0, 4, "RoutineX: An Automated Class and Exam Routine Scheduling System",
                  new_x="LMARGIN", new_y="NEXT")
        self.set_font("DM Sans", "B", 16)
        self.set_text_color(*INK)
        self.cell(0, 8, self.doc_title, new_x="LMARGIN", new_y="NEXT")
        if self.doc_subtitle:
            self.set_font("DM Sans", "", 9.5)
            self.set_text_color(*MUTED)
            self.multi_cell(0, 4.5, self.doc_subtitle, new_x="LMARGIN", new_y="NEXT")
        self.ln(1.5)

    def footer(self):
        self.set_y(-10)
        self.set_font("DM Sans", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 5, f"Print Date and Time: {datetime.now().strftime('%d-%b-%Y / %I:%M %p')}", align="L")
        self.set_x(-40)
        self.cell(30, 5, f"Page {self.page_no()} / {{nb}}", align="R")

    # ---- information box at the top of every PDF
    def fit(self, text, width):
        text = str(text)
        self.set_font("DM Sans", "B", 9.5)
        while text and self.get_string_width(text) > width:
            text = text[:-2]
            if len(text) > 3:
                text = text[:-1] + "..." if not text.endswith("...") else text
        return text

    def info(self, pairs, per_row=4):
        """Small box with label + value pairs (who this paper is for, semester, totals)."""
        pairs = [(k, v) for k, v in pairs if str(v) != ""]
        if not pairs:
            return
        x0, width, row_h = 10, self.w - 20, 11
        col_w = width / per_row
        rows = (len(pairs) + per_row - 1) // per_row
        h = rows * row_h + 2.5
        y = self.get_y()
        self.set_draw_color(*BORDER)
        self.set_fill_color(*SIDEBAR)
        self.rect(x0, y, width, h, style="DF", round_corners=True, corner_radius=2)
        for i, (k, v) in enumerate(pairs):
            r, c = divmod(i, per_row)
            x, yy = x0 + c * col_w + 3, y + 1.8 + r * row_h
            self.set_xy(x, yy)
            self.set_font("DM Sans", "", 7)
            self.set_text_color(*MUTED)
            self.cell(col_w - 5, 3.2, str(k).upper())
            text = self.fit(v, col_w - 6)
            self.set_xy(x, yy + 3.6)
            self.set_font("DM Sans", "B", 9.5)
            self.set_text_color(*INK)
            self.cell(col_w - 5, 4.8, text)
        self.set_y(y + h + 2.5)

    # ---- helpers
    def section(self, text):
        self.ln(1.5)
        self.set_font("DM Sans SemiBold", "", 12)
        self.set_text_color(*INK)
        self.cell(0, 7, text, new_x="LMARGIN", new_y="NEXT")

    def face(self, text, bold=False, fill=None, color=INK, size=9):
        return FontFace(family="DM Sans", emphasis="BOLD" if bold else None, size_pt=size,
                        color=color, fill_color=fill)

    def data_table(self, headers, rows, widths, aligns=None, size=9):
        """One table. rows = list of lists of text. Header repeats on every page."""
        aligns = aligns or ["L"] * len(headers)
        head = FontFace(family="DM Sans", emphasis="BOLD", size_pt=size, color=INK, fill_color=SECONDARY)
        with self.table(col_widths=widths, text_align=tuple(aligns), headings_style=head,
                        line_height=5.0, borders_layout="ALL",
                        cell_fill_color=SIDEBAR, cell_fill_mode="ROWS", width=sum(widths)) as table:
            r = table.row()
            for h in headers:
                r.cell(h)
            for row in rows:
                r = table.row()
                for text in row:
                    text = str(text)
                    r.cell(text, style=self.face(text, size=size))


def _d(d):
    return d.strftime("%d %b %Y")


def _render_timetable_grid(doc, items, periods, breaks, days, lines_fn):
    """University-style weekly timetable: Days (SAT..FRI) as rows, Time slots (AM/PM) as columns."""
    periods = list(periods)
    known = {p[0] for p in periods}
    for it in items:
        if it["period"] not in known:
            periods.append((it["period"], it["start"], it["end"]))
            known.add(it["period"])
    periods.sort()
    by = {(it["day"], it["period"]): it for it in items}

    entries = [("p", p[1], p) for p in periods] + [("b", b[1], b) for b in breaks]
    entries.sort(key=lambda e: e[1])

    width = doc.w - 20
    day_col = 18
    break_w = 18
    n_breaks = sum(1 for k, _, _ in entries if k == "b")
    n_periods = sum(1 for k, _, _ in entries if k == "p")
    p_col = (width - day_col - n_breaks * break_w) / max(n_periods, 1)
    widths = [day_col] + [break_w if k == "b" else p_col for k, _, _ in entries]

    head = FontFace(family="DM Sans", emphasis="BOLD", size_pt=8.2, color=INK, fill_color=SECONDARY)
    day_style = FontFace(family="DM Sans", emphasis="BOLD", size_pt=8.5, color=INK, fill_color=SIDEBAR)
    brk_style = FontFace(family="DM Sans", emphasis="BOLD", size_pt=7.2, color=MUTED, fill_color=MINT)

    with doc.table(col_widths=widths, headings_style=head, line_height=4.2, text_align="C",
                   borders_layout="ALL", width=width) as table:
        r = table.row()
        r.cell("Day/Time")
        for kind, _, e in entries:
            if kind == "b":
                r.cell(f"{e[0]}\n{fmt_ampm(e[1])}")
            else:
                r.cell(f"{fmt_ampm(e[1])} to\n{fmt_ampm(e[2])}")
        for d in SAT_FIRST_ORDER:
            r = table.row()
            r.cell(DAY_SHORT[d], style=day_style)
            for kind, _, e in entries:
                if kind == "b":
                    r.cell("Break", style=brk_style)
                    continue
                no = e[0]
                it = by.get((d, no))
                if not it:
                    r.cell("")
                    continue
                text = "\n".join(lines_fn(it))
                r.cell(text, style=doc.face(text, size=8.0, fill=(255, 255, 255)))


def _render_course_legend(doc, items):
    """Course Code | Course Title | Faculty Code | Faculty Name table below the class timetable."""
    seen = OrderedDict()
    for it in sorted(items, key=lambda x: x["code"]):
        key = (it["code"], it.get("teacher_code", ""), it.get("teacher", ""))
        if key not in seen:
            seen[key] = [fmt_code(it["code"]), it["course"], it.get("teacher_code") or "-", it.get("teacher") or "-"]
    if not seen:
        return
    doc.ln(3)
    doc.data_table(
        ["Course Code", "Course Title", "Faculty Code", "Faculty Name"],
        list(seen.values()),
        [28, 92, 28, 72],
        ["L", "L", "L", "L"],
        size=8.2,
    )


# ------------------------------------------------------------------ exam routine (BUBT per-section PDF)
def exam_routine_by_section_pdf(path, sections, info, title="Exam Routine"):
    """BUBT-style Exam Routine PDF grouped per Intake + Section with auto-assigned Invigilators."""
    doc = Doc(title, landscape=False)
    doc.info(info, per_row=4)
    head = FontFace(family="DM Sans", emphasis="BOLD", size_pt=8.2, color=INK, fill_color=SECONDARY)
    widths = [13, 30, 31, 20, 19, 15, 20, 42]   # total = 190 mm (portrait A4 width - 20mm margins)
    aligns = ("C", "L", "C", "C", "C", "C", "C", "L")

    for idx, sec in enumerate(sections):
        # Estimate space needed so a section header isn't orphaned at bottom of page
        est_h = 16 + len(sec["rows"]) * 10
        if idx > 0 and doc.get_y() + min(est_h, 45) > doc.h - 18:
            doc.add_page()
        doc.section(f"{sec['dept']}  —  Intake: {sec['intake']} (Sec: {sec['section']})")
        with doc.table(col_widths=widths, text_align=aligns, headings_style=head,
                       line_height=4.4, borders_layout="ALL",
                       cell_fill_color=SIDEBAR, cell_fill_mode="ROWS", width=sum(widths)) as table:
            r = table.row()
            for h in ("Day No.", "Date & Day", "Time", "Course", "Teacher Code",
                      "Total Student", "Room No.", "Invigilators"):
                r.cell(h)
            for row in sec["rows"]:
                r = table.row()
                cells = [
                    row["day_no"],
                    f"{_d(row['date'])}\n{row['date'].strftime('%A')}",
                    f"{fmt_ampm(row['start'])} to\n{fmt_ampm(row['end'])}",
                    fmt_code(row["code"]),
                    row["teacher_code"],
                    str(row["students"]),
                    row["room"],
                    row["invigilators"],
                ]
                for text in cells:
                    r.cell(text, style=doc.face(text, size=8.0))
        doc.ln(2)
    doc.output(path)


# ------------------------------------------------------------------ class routine (single timetable)
def class_routine_pdf(path, title, info, items, periods, breaks, days, lines_fn, show_legend=False):
    """items = [{'day','period',...}]. lines_fn(item) -> list of text lines for a cell."""
    doc = Doc(title)
    doc.info(info)
    _render_timetable_grid(doc, items, periods, breaks, days, lines_fn)
    if show_legend:
        _render_course_legend(doc, items)
    doc.output(path)


# ------------------------------------------------------------------ full university class routine (admin)
def full_class_routine_pdf(path, sem_name, sem_dates, sections, periods, breaks, days):
    """Export the full university class routine: one BUBT-style timetable + legend page per
    Department + Intake + Section."""
    doc = Doc("Full Class Routine", auto_page=False)
    printed = date.today().strftime("%d %b %Y")
    lines_fn = lambda it: [fmt_code(it["code"]), f"FC: {it.get('teacher_code') or it['teacher']}",
                           f"R: {it['room']}"]
    for sec in sections:
        doc.doc_title = f"Class Routine  —  {sec['dept']}  |  Intake: {sec['intake']} - {sec['section']}"
        doc.add_page()
        items = sec["items"]
        info = [
            ("Department", sec["dept"]),
            ("Intake & Section", f"{sec['intake']} - {sec['section']}"),
            ("Semester", sem_name),
            ("Semester dates", sem_dates),
            ("Students", sec["students"]),
            ("Classes / week", len(items)),
            ("Printed on", printed),
        ]
        doc.info(info)
        _render_timetable_grid(doc, items, periods, breaks, days, lines_fn)
        _render_course_legend(doc, items)
    doc.output(path)


# ------------------------------------------------------------------ student exam routine
def student_exam_pdf(path, info, exams):
    doc = Doc("My Exam Routine")
    doc.info(info)
    doc.data_table(["Date", "Day", "Time", "Course", "Course name", "Room", "Seat"],
                   [[_d(e["date"]), e["date"].strftime("%a"), f"{fmt_ampm(e['start'])} - {fmt_ampm(e['end'])}",
                     fmt_code(e["code"]), e["course"], f"{e['building']}-{e['room']}", e["seat"]]
                    for e in exams],
                   [28, 16, 44, 24, 86, 26, 20], ["L", "L", "L", "L", "L", "L", "R"], size=9.5)
    doc.output(path)


# ------------------------------------------------------------------ teacher exam duty
def duty_pdf(path, info, duties):
    doc = Doc("My Exam Duty")
    doc.info(info)
    doc.data_table(["Date", "Day", "Time", "Course", "Course name", "Room", "Students", "With"],
                   [[_d(x["date"]), x["date"].strftime("%a"), f"{fmt_ampm(x['start'])} - {fmt_ampm(x['end'])}",
                     fmt_code(x["code"]), x["course"], f"{x['building']}-{x['room']}",
                     x["students"], x["partners"]] for x in duties],
                   [26, 14, 40, 22, 50, 22, 18, 85], ["L", "L", "L", "L", "L", "L", "R", "L"], size=8.5)
    doc.output(path)
