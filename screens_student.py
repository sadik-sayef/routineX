"""Student dashboard: class routine, exam routine and courses (PDF downloads)."""
from collections import defaultdict
from datetime import date

import customtkinter as ctk

import academic
import pdf_export
import queries
import ui_kit
from db import get_connection
from textfmt import fmt_ampm, fmt_code
from ui_kit import (MUTED, ON_PRIMARY, PRIMARY, TEXT, Card, Dashboard, TimetableGrid, button, chip,
                    date_block, label, message, scroll, section_head, show_msg, status_for)


class StudentFrame(Dashboard):
    def __init__(self, app, student_id, name):
        super().__init__(app, "Student", name)
        self.student_id = student_id
        self.name = name
        self.render()

    # ---------------------------------------------------------------- data
    def load(self):
        conn = get_connection()
        try:
            d = dict(info=queries.student_info(conn, self.student_id),
                     exams=queries.student_exams(conn, self.student_id),
                     sem=academic.active_semester(conn),
                     settings=academic.get_settings(conn))
            sid = d["sem"]["id"] if d["sem"] else 0
            d["courses"] = academic.student_courses(conn, self.student_id, sid)
            d["timetable"] = academic.student_timetable(conn, self.student_id, sid) if sid else []
        finally:
            conn.close()
        return d

    def render(self):
        self.d = self.load()
        self.rebuild(self.build)

    def who(self):
        i = self.d["info"]
        return [("Student", self.name), ("ID", self.student_id), ("Department", fmt_code(i["dept"])),
                ("Intake", i["intake"]), ("Section", i["section"]),
                ("Semester", self.d["sem"]["name"] if self.d["sem"] else "")]

    def build(self):
        d = self.d
        exams, sem, i = d["exams"], d["sem"], d["info"]
        if not i:
            self.header(f"Hello, {self.name}", "Student record not found in the database.", self.render)
            self.empty_state(self.body, "Your student record was not found. Please contact the admin.")
            return
        sub = f"ID {self.student_id}   |   {fmt_code(i['dept'])}   |   Intake {i['intake']}   |   Section {i['section']}"
        sub += ("\nSemester: " + academic.semester_text(sem)) if sem else "\nNo active semester yet"
        self.header(f"Hello, {self.name}", sub, self.render)
        upcoming = [e["date"] for e in exams if e["date"] >= date.today()]
        self.next_date = min(upcoming) if upcoming else None
        self.stats_row([
            ("Courses", len(d["courses"]), 0),
            ("Classes / week", len(d["timetable"]), 0),
            ("Exams", len(exams), 0),
            ("Next exam", self.next_date.strftime("%d %b %Y") if self.next_date else "-", 0),
        ])
        self.make_pages({"Class routine": self.class_page, "Exam routine": self.exam_page,
                         "My courses": self.courses_page})

    def download(self, default_name, builder, msg_label):
        res = ui_kit.save_pdf(self, default_name, builder)
        if res:
            show_msg(msg_label, res[1], res[0])

    # ---------------------------------------------------------------- pages
    def class_page(self, page):
        d = self.d
        _, right = section_head(page, "Weekly class routine")
        msg = message(page, height=18)
        s = d["settings"]
        lines = lambda it: [fmt_code(it["code"]), it["teacher"], f"Room {it['room']}"]
        if d["timetable"]:
            info = self.who() + [("Classes per week", len(d["timetable"])),
                                 ("Class days", ", ".join(academic.WEEKDAY_NAMES[x] for x in academic.parse_days(s["class_days"]))),
                                 ("Printed on", date.today().strftime("%d %b %Y"))]

            def build(path):
                pdf_export.class_routine_pdf(
                    path, "My Class Routine", info, d["timetable"],
                    academic.class_periods(s), academic.class_breaks(s),
                    academic.parse_days(s["class_days"]),
                    lambda it: [fmt_code(it["code"]), f"FC: {it.get('teacher_code') or it['teacher']}",
                                f"R: {it['room']}"],
                    show_legend=True)

            button(right, "Download PDF", lambda: self.download(
                f"class_routine_{self.student_id}.pdf", build, msg), "primary", width=150).pack()
        msg.pack(anchor="w")
        box = scroll(page)
        if not d["timetable"]:
            self.empty_state(box, "Your class routine is not published yet.\n"
                                  "The admin will publish it after assigning teachers.")
            return
        TimetableGrid(box, academic.class_periods(s), academic.parse_days(s["class_days"]), d["timetable"],
                      lines, academic.class_breaks(s)).pack(fill="x", padx=2, pady=2)

    def exam_page(self, page):
        exams = self.d["exams"]
        _, right = section_head(page, "Exam routine")
        msg = message(page, height=18)
        if exams:
            info = self.who() + [("Exams", len(exams)),
                                 ("First exam", exams[0]["date"].strftime("%d %b %Y")),
                                 ("Last exam", exams[-1]["date"].strftime("%d %b %Y")),
                                 ("Printed on", date.today().strftime("%d %b %Y"))]

            def build(path):
                pdf_export.student_exam_pdf(path, info, exams)

            button(right, "Download PDF", lambda: self.download(
                f"exam_routine_{self.student_id}.pdf", build, msg), "primary", width=150).pack()
        msg.pack(anchor="w")
        lst = scroll(page)
        if not exams:
            self.empty_state(lst, "Your exam routine is not published yet.\n"
                                  "Please check again after the admin generates the routine.")
            return
        for e in exams:
            status = status_for(e["date"], self.next_date)
            done = status == "DONE"
            item = Card(lst)
            item.pack(fill="x", pady=6)
            item.grid_columnconfigure(1, weight=1)
            date_block(item, e["date"], done).grid(row=0, column=0, padx=14, pady=14)
            mid = ctk.CTkFrame(item, fg_color="transparent")
            mid.grid(row=0, column=1, sticky="w")
            top = ctk.CTkFrame(mid, fg_color="transparent")
            top.pack(anchor="w")
            label(top, fmt_code(e["code"]), 20, True, MUTED if done else TEXT).pack(side="left")
            if status:
                chip(top, status, "success" if status == "NEXT" else "muted").pack(side="left", padx=10)
            label(mid, e["course"], 14, False, MUTED).pack(anchor="w")
            label(mid, f"{fmt_ampm(e['start'])} - {fmt_ampm(e['end'])}", 14, True, TEXT).pack(anchor="w", pady=(4, 0))
            right_box = ctk.CTkFrame(item, fg_color="transparent")
            right_box.grid(row=0, column=2, padx=18)
            chip(right_box, f"Room {e['building']}-{e['room']}", "info").pack(pady=3, anchor="e")
            chip(right_box, f"Seat {e['seat']}", "primary").pack(pady=3, anchor="e")

    def courses_page(self, page):
        d = self.d
        section_head(page, "My courses")
        lst = scroll(page)
        if not d["courses"]:
            self.empty_state(lst, "No courses found for you.")
            return
        slots = defaultdict(list)
        for t in d["timetable"]:
            slots[t["code"]].append(t)
        for c in d["courses"]:
            item = Card(lst)
            item.pack(fill="x", pady=6)
            item.grid_columnconfigure(1, weight=1)
            label(item, fmt_code(c["code"]), 18, True, ON_PRIMARY, fg_color=PRIMARY, corner_radius=12,
                  width=100, height=64).grid(row=0, column=0, padx=14, pady=14)
            mid = ctk.CTkFrame(item, fg_color="transparent")
            mid.grid(row=0, column=1, sticky="w")
            label(mid, c["course"], 16, True).pack(anchor="w")
            label(mid, ("Teacher: " + c["teacher"]) if c["teacher"] else "Teacher not assigned yet",
                  14, False, MUTED).pack(anchor="w")
            rows = slots.get(c["code"], [])
            when = "   |   ".join(f"{academic.WEEKDAY_NAMES[r['day']]} {fmt_ampm(r['start'])}-{fmt_ampm(r['end'])} "
                                  f"(Room {r['room']})" for r in rows)
            label(mid, when or "Class time not published yet", 13, True, MUTED, wraplength=560,
                  justify="left").pack(anchor="w", pady=(4, 0))
            side = ctk.CTkFrame(item, fg_color="transparent")
            side.grid(row=0, column=2, padx=18)
            chip(side, f"{len(rows)} class/week", "mint").pack(pady=3, anchor="e")
