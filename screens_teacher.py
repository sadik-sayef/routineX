"""Teacher dashboard: courses, class routine, exam routine and exam duty."""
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


class TeacherFrame(Dashboard):
    def __init__(self, app, teacher_id, name):
        super().__init__(app, "Teacher", name)
        self.teacher_id = int(teacher_id)
        self.name = name
        self.render()

    def load(self):
        conn = get_connection()
        try:
            d = dict(info=queries.teacher_info(conn, self.teacher_id),
                     duties=queries.teacher_duties(conn, self.teacher_id),
                     sem=academic.active_semester(conn),
                     settings=academic.get_settings(conn))
            sid = d["sem"]["id"] if d["sem"] else 0
            d["assign"] = academic.teacher_assignments(conn, self.teacher_id, sid) if sid else []
            d["timetable"] = academic.teacher_timetable(conn, self.teacher_id, sid) if sid else []
            d["exam_rooms"] = {a["id"]: academic.assignment_exam_rooms(conn, a["course_id"], a["intake"], a["section"])
                               for a in d["assign"]}
        finally:
            conn.close()
        return d

    def render(self):
        self.d = self.load()
        self.rebuild(self.build)

    def who(self):
        i = self.d["info"]
        return [("Teacher", self.name), ("ID", i["code"]), ("Major", i["major"] or "-"),
                ("Rank", i["rank"].title()), ("Department", i["dept"]),
                ("Semester", self.d["sem"]["name"] if self.d["sem"] else "")]

    def build(self):
        d = self.d
        info, sem = d["info"], d["sem"]
        if not info:
            self.header(f"Hello, {self.name}", "Teacher record not found in the database.", self.render)
            self.empty_state(self.body, "Your teacher record was not found. Please contact the admin.")
            return
        self.title_name = f"{self.name} ({info['major']})" if info["major"] else self.name
        sub = (f"Teacher ID {info['code']}   |   {info['rank'].title()}   |   Major {info['major'] or '-'}"
               f"   |   {info['dept']}")
        sub += ("\nSemester: " + academic.semester_text(sem)) if sem else "\nNo active semester yet"
        self.header(f"Hello, {self.title_name}", sub, self.render)
        self.stats_row([
            ("My courses", len(d["assign"]), 0),
            ("Students", sum(a["size"] for a in d["assign"]), 0),
            ("Classes per week", len(d["timetable"]), 0),
            ("Exam duties", len(d["duties"]), 0),
        ])
        self.make_pages({"My courses": self.courses_page, "Class routine": self.class_page,
                         "Exam routine": self.exam_page, "Exam duty": self.duty_page})

    def download(self, default_name, builder, msg_label):
        res = ui_kit.save_pdf(self, default_name, builder)
        if res:
            show_msg(msg_label, res[1], res[0])

    # ---------------------------------------------------------------- pages
    def courses_page(self, page):
        d = self.d
        section_head(page, "My courses", "Courses are given by your major: " + (d["info"]["major"] or "-"))
        lst = scroll(page)
        if not d["assign"]:
            self.empty_state(lst, "No course is assigned to you in this semester yet.\n"
                                  "The admin assigns courses to teachers.")
            return
        for a in d["assign"]:
            rows = [t for t in d["timetable"] if t["assignment"] == a["id"]]
            item = Card(lst)
            item.pack(fill="x", pady=6)
            item.grid_columnconfigure(1, weight=1)
            label(item, fmt_code(a["code"]), 18, True, ON_PRIMARY, fg_color=PRIMARY, corner_radius=12,
                  width=100, height=64).grid(row=0, column=0, padx=14, pady=14)
            mid = ctk.CTkFrame(item, fg_color="transparent")
            mid.grid(row=0, column=1, sticky="w")
            label(mid, a["course"], 16, True).pack(anchor="w")
            label(mid, f"Department: {fmt_code(a['dept']) or '-'}   |   Intake {a['intake']}   |   "
                       f"Section {a['section']}   |   {a['size']} students", 14, False, MUTED).pack(anchor="w")
            when = "   |   ".join(f"{academic.WEEKDAY_NAMES[r['day']]} {fmt_ampm(r['start'])}-{fmt_ampm(r['end'])} "
                                  f"(Room {r['room']})" for r in rows)
            label(mid, when or "Class time not published yet", 13, True, MUTED, wraplength=560,
                  justify="left").pack(anchor="w", pady=(4, 0))
            chip(item, f"{len(rows)} class/week", "mint").grid(row=0, column=2, padx=18)

    def class_page(self, page):
        d = self.d
        _, right = section_head(page, "Weekly class routine")
        msg = message(page, height=18)
        s = d["settings"]
        lines = lambda it: [fmt_code(it["code"]), f"Intake {it['intake']} Sec {it['section']}", f"Room {it['room']}"]
        if d["timetable"]:
            info = self.who() + [("My courses", len(d["assign"])), ("Classes per week", len(d["timetable"])),
                                 ("Class days", ", ".join(academic.WEEKDAY_NAMES[x] for x in academic.parse_days(s["class_days"]))),
                                 ("Printed on", date.today().strftime("%d %b %Y"))]

            def build(path):
                pdf_export.class_routine_pdf(path, "My Class Routine", info, d["timetable"],
                                             academic.class_periods(s), academic.class_breaks(s),
                                             academic.parse_days(s["class_days"]), lines)

            button(right, "Download PDF", lambda: self.download(
                f"class_routine_{d['info']['code']}.pdf", build, msg), "primary", width=150).pack()
        msg.pack(anchor="w")
        box = scroll(page)
        if not d["timetable"]:
            self.empty_state(box, "Your class routine is not published yet.")
            return
        TimetableGrid(box, academic.class_periods(s), academic.parse_days(s["class_days"]), d["timetable"],
                      lines, academic.class_breaks(s)).pack(fill="x", padx=2, pady=2)

    # ---------------------------------------------------------------- exam routine of my sections
    def exam_page(self, page):
        d = self.d
        section_head(page, "Exam routine of my sections")
        lst = scroll(page)
        if not d["assign"]:
            self.empty_state(lst, "No course is assigned to you yet.")
            return
        for a in d["assign"]:
            card = Card(lst)
            card.pack(fill="x", pady=6)
            label(card, f"{fmt_code(a['code'])}  -  {a['course']}   (Intake {a['intake']}, Section {a['section']})",
                  16, True).pack(anchor="w", padx=18, pady=(14, 4))
            rows = d["exam_rooms"].get(a["id"], [])
            if not rows:
                label(card, "Exam routine is not published yet.", 14, False, MUTED).pack(
                    anchor="w", padx=18, pady=(0, 14))
            for r in rows:
                line = ctk.CTkFrame(card, fg_color="transparent")
                line.pack(fill="x", padx=18, pady=(0, 10))
                label(line, r["date"].strftime("%a, %d %b %Y"), 14, True, TEXT, width=160, anchor="w").pack(
                    side="left")
                label(line, f"{fmt_ampm(r['start'])} - {fmt_ampm(r['end'])}", 14, False, MUTED, width=170, anchor="w").pack(
                    side="left")
                chip(line, f"Room {r['room']}", "primary").pack(side="left", padx=6)
                chip(line, f"Seats {r['first']}-{r['last']}  ({r['students']} students)", "info").pack(
                    side="left", padx=6)

    # ---------------------------------------------------------------- invigilation duty
    def duty_page(self, page):
        d = self.d
        duties = d["duties"]
        _, right = section_head(page, "Exam duty")
        msg = message(page, height=18)
        if duties:
            info = self.who() + [("Total duties", len(duties)),
                                 ("First duty", duties[0]["date"].strftime("%d %b %Y")),
                                 ("Last duty", duties[-1]["date"].strftime("%d %b %Y")),
                                 ("Printed on", date.today().strftime("%d %b %Y"))]

            def build(path):
                pdf_export.duty_pdf(path, info, duties)

            button(right, "Download PDF", lambda: self.download(
                f"exam_duty_{d['info']['code']}.pdf", build, msg), "primary", width=150).pack()
        msg.pack(anchor="w")
        lst = scroll(page)
        if not duties:
            self.empty_state(lst, "No exam duty has been assigned to you yet.")
            return
        upcoming = [x["date"] for x in duties if x["date"] >= date.today()]
        next_date = min(upcoming) if upcoming else None
        for x in duties:
            status = status_for(x["date"], next_date)
            done = status == "DONE"
            item = Card(lst)
            item.pack(fill="x", pady=6)
            item.grid_columnconfigure(1, weight=1)
            date_block(item, x["date"], done).grid(row=0, column=0, padx=14, pady=14)
            mid = ctk.CTkFrame(item, fg_color="transparent")
            mid.grid(row=0, column=1, sticky="w")
            top = ctk.CTkFrame(mid, fg_color="transparent")
            top.pack(anchor="w")
            label(top, fmt_code(x["code"]), 20, True, MUTED if done else TEXT).pack(side="left")
            if status:
                chip(top, status, "success" if status == "NEXT" else "muted").pack(side="left", padx=10)
            label(mid, x["course"], 14, False, MUTED).pack(anchor="w")
            label(mid, f"{fmt_ampm(x['start'])} - {fmt_ampm(x['end'])}     With: {x['partners']}", 14, True).pack(
                anchor="w", pady=(4, 0))
            side = ctk.CTkFrame(item, fg_color="transparent")
            side.grid(row=0, column=2, padx=18)
            chip(side, f"Room {x['building']}-{x['room']}", "primary").pack(pady=3, anchor="e")
            chip(side, f"{x['students']} students", "info").pack(pady=3, anchor="e")
