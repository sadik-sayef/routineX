"""Semesters, teacher-course assignments, time settings and routine queries."""
import json
import re
from collections import defaultdict
from datetime import datetime

from textfmt import subject_of

WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]   # Python weekday numbers
WEEK_ORDER = [6, 0, 1, 2, 3, 4, 5]                                   # week starts on Sunday

ACADEMIC_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS settings (
         skey VARCHAR(50) PRIMARY KEY,
         svalue TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS semesters (
         semester_id INT AUTO_INCREMENT PRIMARY KEY,
         name VARCHAR(60) UNIQUE NOT NULL,
         start_date DATE NOT NULL,
         end_date DATE NOT NULL,
         is_active TINYINT NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS teacher_courses (
         id INT AUTO_INCREMENT PRIMARY KEY,
         semester_id INT NOT NULL,
         teacher_id INT NOT NULL,
         course_id INT NOT NULL,
         intake INT NOT NULL DEFAULT 0,
         section VARCHAR(5) NOT NULL,
         UNIQUE KEY uq_tc_sem_course_intake_sec (semester_id, course_id, intake, section),
         FOREIGN KEY (semester_id) REFERENCES semesters(semester_id) ON DELETE CASCADE,
         FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id) ON DELETE CASCADE,
         FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE)""",
    """CREATE TABLE IF NOT EXISTS class_routine (
         id INT AUTO_INCREMENT PRIMARY KEY,
         semester_id INT NOT NULL,
         assignment_id INT NOT NULL,
         weekday TINYINT NOT NULL,
         period_no TINYINT NOT NULL,
         start_time TIME NOT NULL,
         end_time TIME NOT NULL,
         room_id INT NOT NULL,
         UNIQUE (semester_id, room_id, weekday, period_no),
         FOREIGN KEY (assignment_id) REFERENCES teacher_courses(id) ON DELETE CASCADE,
         FOREIGN KEY (room_id) REFERENCES rooms(room_id) ON DELETE CASCADE)""",
]


def _has_column(cur, table, column):
    cur.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() "
                "AND table_name = %s AND column_name = %s", (table, column))
    return cur.fetchone()[0] > 0


def ensure_teacher_columns(conn):
    """Teachers get a major (subject code), a teacher code (initials), and university designation."""
    cur = conn.cursor()
    if not _has_column(cur, "teachers", "major"):
        cur.execute("ALTER TABLE teachers ADD COLUMN major VARCHAR(10) NULL")
    if not _has_column(cur, "teachers", "teacher_code"):
        cur.execute("ALTER TABLE teachers ADD COLUMN teacher_code VARCHAR(20) NULL, "
                    "ADD UNIQUE KEY uq_teacher_code (teacher_code)")
    cur.execute("ALTER TABLE teachers MODIFY COLUMN rank_type VARCHAR(30) DEFAULT 'Lecturer'")
    conn.commit()


def ensure_teacher_courses_intake(conn):
    """Migrate older teacher_courses tables that lacked an intake column."""
    cur = conn.cursor()
    if not _has_column(cur, "teacher_courses", "intake"):
        cur.execute("ALTER TABLE teacher_courses ADD COLUMN intake INT NOT NULL DEFAULT 0 AFTER course_id")
        try:
            cur.execute(
                "UPDATE teacher_courses tc "
                "JOIN (SELECT e.course_id, s.section, MIN(s.intake) AS intake "
                "        FROM enrollments e JOIN students s ON s.student_id = e.student_id "
                "       GROUP BY e.course_id, s.section) x "
                "  ON x.course_id = tc.course_id AND x.section = tc.section "
                "SET tc.intake = x.intake WHERE tc.intake = 0"
            )
        except Exception:
            pass
        # Replace old UNIQUE(semester_id, course_id, section) with intake-aware unique key
        cur.execute(
            "SELECT DISTINCT index_name FROM information_schema.statistics "
            "WHERE table_schema = DATABASE() AND table_name = 'teacher_courses' "
            "AND non_unique = 0 AND index_name <> 'PRIMARY'"
        )
        indexes = [r[0] for r in cur.fetchall()]
        if "uq_tc_sem_course_intake_sec" not in indexes:
            try:
                cur.execute(
                    "ALTER TABLE teacher_courses "
                    "ADD UNIQUE KEY uq_tc_sem_course_intake_sec (semester_id, course_id, intake, section)"
                )
            except Exception:
                pass
            for idx in indexes:
                if idx != "uq_tc_sem_course_intake_sec":
                    try:
                        cur.execute(f"ALTER TABLE teacher_courses DROP INDEX `{idx}`")
                    except Exception:
                        pass
        conn.commit()


TITLES = {"mr", "mrs", "ms", "miss", "dr", "prof", "professor", "sir", "madam"}


def initials(name):
    """'Ferdaush Bin Islam' -> 'FBI' (titles like Mr. or Dr. are skipped)."""
    words = [w for w in re.split(r"[\s.]+", str(name).strip()) if w and w.lower() not in TITLES]
    letters = [w[0].upper() for w in words if w[0].isalpha()]
    return "".join(letters) or "T"


def generate_teacher_codes(conn):
    """Give every teacher without a code the initials of the name (FBI, FBI2 if taken)."""
    cur = conn.cursor()
    cur.execute("SELECT teacher_code FROM teachers WHERE teacher_code IS NOT NULL AND teacher_code <> ''")
    used = {r[0] for r in cur.fetchall()}
    cur.execute("SELECT teacher_id, name FROM teachers WHERE teacher_code IS NULL OR teacher_code = '' "
                "ORDER BY teacher_id")
    for tid, name in cur.fetchall():
        base = initials(name)
        code, n = base, 2
        while code in used:
            code, n = f"{base}{n}", n + 1
        used.add(code)
        cur.execute("UPDATE teachers SET teacher_code = %s WHERE teacher_id = %s", (code, tid))
    conn.commit()


def fill_teacher_defaults(conn):
    """Old data: major from the department name, codes from the names, old numeric logins kept."""
    cur = conn.cursor()
    cur.execute("UPDATE teachers t LEFT JOIN departments d ON d.dept_id = t.dept_id "
                "SET t.major = UPPER(LEFT(COALESCE(d.dept_code, 'GEN'), 3)) "
                "WHERE t.major IS NULL OR t.major = ''")
    conn.commit()
    generate_teacher_codes(conn)
    try:   # accounts made with the old numeric teacher ID now use the teacher code
        cur.execute("UPDATE accounts a JOIN teachers t ON CAST(a.user_id AS UNSIGNED) = t.teacher_id "
                    "SET a.user_id = t.teacher_code WHERE a.role = 'teacher' AND a.user_id REGEXP '^[0-9]+$'")
        conn.commit()
    except Exception:
        conn.rollback()


def ensure_course_room_types(conn):
    """Ensure courses.course_type (theory/lab) and rooms.room_type (classroom/lab) exist."""
    cur = conn.cursor()
    if not _has_column(cur, "courses", "course_type"):
        cur.execute("ALTER TABLE courses ADD COLUMN course_type VARCHAR(10) NOT NULL DEFAULT 'theory'")
        cur.execute("UPDATE courses SET course_type = 'lab' WHERE LOWER(course_name) LIKE '%lab%'")
    if not _has_column(cur, "rooms", "room_type"):
        cur.execute("ALTER TABLE rooms ADD COLUMN room_type VARCHAR(15) NOT NULL DEFAULT 'classroom'")
    conn.commit()


def ensure_tables(conn):
    cur = conn.cursor()
    for stmt in ACADEMIC_SCHEMA:
        cur.execute(stmt)
    cur.execute("ALTER TABLE settings MODIFY svalue TEXT NOT NULL")
    conn.commit()
    ensure_teacher_columns(conn)
    ensure_course_room_types(conn)
    ensure_teacher_courses_intake(conn)
    fill_teacher_defaults(conn)


# ---------------------------------------------------------------- settings
DEFAULT_BREAKS = []

DEFAULTS = {
    "exam_start": "09:00", "exam_duration": "02:00", "exam_gap": "00:30", "exam_slots": "4",
    "exam_days": "6,0,1,2,3,5",
    "class_start": "08:15", "class_duration": "01:30", "class_gap": "00:00", "class_periods": "6",
    "class_days": "6,0,1,2,3", "classes_per_week": "2",
    "class_breaks": json.dumps(DEFAULT_BREAKS),
}


def get_settings(conn):
    cur = conn.cursor()
    cur.execute("SELECT skey, svalue FROM settings")
    data = dict(DEFAULTS)
    data.update(dict(cur.fetchall()))
    return data


def set_settings(conn, values):
    cur = conn.cursor()
    for k, v in values.items():
        cur.execute("INSERT INTO settings (skey, svalue) VALUES (%s,%s) "
                    "ON DUPLICATE KEY UPDATE svalue = %s", (k, str(v), str(v)))
    conn.commit()


def parse_days(text):
    days = [int(x) for x in str(text).split(",") if x.strip() != ""]
    return [d for d in WEEK_ORDER if d in days]


def parse_hhmm(text):
    h, m = str(text).strip().split(":")
    h, m = int(h), int(m)
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ValueError("time must be HH:MM")
    return h * 60 + m


def parse_duration(text):
    """'02:00' -> 120 minutes. A plain number (old settings) means minutes."""
    t = str(text).strip()
    if ":" in t:
        h, m = t.split(":")
        h, m = int(h), int(m)
        if h < 0 or not (0 <= m < 60):
            raise ValueError("duration must be HH:MM")
        return h * 60 + m
    return int(t)


def fmt_hhmm(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def to_hhmm(text):
    """Show any stored duration as HH:MM."""
    try:
        return fmt_hhmm(parse_duration(text))
    except ValueError:
        return str(text)


def make_periods(start, duration, gap, count, breaks=()):
    """[(1, '09:00', '11:00'), ...]. breaks = [(name, start_min, end_min)] are skipped."""
    t = parse_hhmm(start)
    dur, gp, count = parse_duration(duration), parse_duration(gap), int(count)
    if dur <= 0 or gp < 0 or count <= 0:
        raise ValueError("duration, gap and number of periods must be positive")
    out = []
    while len(out) < count:
        end = t + dur
        clash = [b for b in breaks if b[1] < end and b[2] > t]
        if clash:
            t = max(b[2] for b in clash)
            continue
        if end >= 24 * 60:
            raise ValueError("these times go past midnight")
        out.append((len(out) + 1, fmt_hhmm(t), fmt_hhmm(end)))
        t = end + gp
    return out


def get_breaks(settings):
    """[(name, start_min, end_min)] from the saved break list (empty start = not used)."""
    try:
        items = json.loads(settings.get("class_breaks") or "[]")
    except ValueError:
        items = []
    out = []
    for it in items:
        if not str(it.get("start", "")).strip():
            continue
        a = parse_hhmm(it["start"])
        out.append((it.get("name", "Break"), a, a + parse_duration(it["dur"])))
    return sorted(out, key=lambda b: b[1])


def class_breaks(settings):
    """Breaks as text for the timetable: [(name, 'HH:MM', 'HH:MM')]."""
    return [(n, fmt_hhmm(a), fmt_hhmm(b)) for n, a, b in get_breaks(settings)]


def build_breaks(snacks_start, snacks_dur, lunch_start, lunch_dur, prayers):
    """Check the break inputs and return the list to save. prayers = [(start, dur)], at most 5."""
    if len(prayers) > 5:
        raise ValueError("at most 5 prayer breaks")
    items = []
    for name, a, d in (("Snacks break", snacks_start, snacks_dur), ("Lunch break", lunch_start, lunch_dur)):
        if str(a).strip():
            items.append({"name": name, "start": a.strip(), "dur": d.strip()})
    for i, (a, d) in enumerate(prayers, start=1):
        if str(a).strip():
            items.append({"name": f"Prayer break {i}", "start": a.strip(), "dur": d.strip()})
    spans = []
    for it in items:
        a = parse_hhmm(it["start"])
        d = parse_duration(it["dur"])
        if d <= 0:
            raise ValueError(f"{it['name']} duration must be more than 00:00")
        it["dur"] = fmt_hhmm(d)
        spans.append((it["name"], a, a + d))
    spans.sort(key=lambda b: b[1])
    for x, y in zip(spans, spans[1:]):
        if y[1] < x[2]:
            raise ValueError(f"{x[0]} and {y[0]} overlap")
    return items


def class_periods(settings):
    return make_periods(settings["class_start"], settings["class_duration"],
                        settings["class_gap"], settings["class_periods"], get_breaks(settings))


def apply_exam_slots(conn, settings):
    """Write the exam time slots (time_slots table) from the settings."""
    slots = make_periods(settings["exam_start"], settings["exam_duration"],
                         settings["exam_gap"], settings["exam_slots"])
    cur = conn.cursor()
    n = len(slots)
    cleared = False
    cur.execute("SELECT COUNT(*) FROM exams WHERE slot_id > %s", (n,))
    if cur.fetchone()[0]:
        for table in ("seat_plan", "invigilations", "exam_rooms", "exams"):
            try:
                cur.execute(f"DELETE FROM {table}")
            except Exception:
                pass
        cleared = True
    for no, a, b in slots:
        cur.execute("INSERT INTO time_slots (slot_id, start_time, end_time) VALUES (%s,%s,%s) "
                    "ON DUPLICATE KEY UPDATE start_time=%s, end_time=%s", (no, a, b, a, b))
    cur.execute("DELETE FROM time_slots WHERE slot_id > %s", (n,))
    conn.commit()
    return slots, cleared


# --------------------------------------------------------------- semesters
def parse_date(text):
    return datetime.strptime(text.strip(), "%Y-%m-%d").date()


def create_semester(conn, name, start_text, end_text):
    name = name.strip()
    if not name:
        return False, "Please enter a semester name."
    try:
        start, end = parse_date(start_text), parse_date(end_text)
    except ValueError:
        return False, "Dates must look like 2026-01-01."
    if end <= start:
        return False, "End date must be after the start date."
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM semesters WHERE name=%s", (name,))
    if cur.fetchone():
        return False, "A semester with this name already exists."
    cur.execute("SELECT COUNT(*) FROM semesters")
    first = cur.fetchone()[0] == 0
    cur.execute("INSERT INTO semesters (name, start_date, end_date, is_active) VALUES (%s,%s,%s,%s)",
                (name, start, end, 1 if first else 0))
    conn.commit()
    return True, f"Semester '{name}' created" + (" and set active." if first else ".")


def list_semesters(conn):
    cur = conn.cursor()
    cur.execute("SELECT semester_id, name, start_date, end_date, is_active "
                "FROM semesters ORDER BY start_date DESC")
    return [dict(id=r[0], name=r[1], start=r[2], end=r[3], active=bool(r[4]))
            for r in cur.fetchall()]


def active_semester(conn):
    cur = conn.cursor()
    cur.execute("SELECT semester_id, name, start_date, end_date FROM semesters "
                "WHERE is_active = 1 LIMIT 1")
    r = cur.fetchone()
    return dict(id=r[0], name=r[1], start=r[2], end=r[3]) if r else None


def set_active_semester(conn, semester_id):
    cur = conn.cursor()
    cur.execute("UPDATE semesters SET is_active = 0")
    cur.execute("UPDATE semesters SET is_active = 1 WHERE semester_id = %s", (semester_id,))
    conn.commit()


def delete_semester(conn, semester_id):
    cur = conn.cursor()
    cur.execute("DELETE FROM semesters WHERE semester_id = %s", (semester_id,))
    conn.commit()


def semester_text(sem):
    return (f"{sem['name']}  |  {sem['start'].strftime('%d %b %Y')} to "
            f"{sem['end'].strftime('%d %b %Y')}")


# ------------------------------------------------------------- assignments
def sections_for_course(conn, course_id):
    """Returns [(intake, section, student_count)] for a course."""
    cur = conn.cursor()
    cur.execute("SELECT s.intake, s.section, COUNT(*) FROM enrollments e "
                "JOIN students s ON s.student_id = e.student_id "
                "WHERE e.course_id = %s GROUP BY s.intake, s.section ORDER BY s.intake, s.section",
                (course_id,))
    return cur.fetchall()


def add_assignment(conn, semester_id, teacher_id, course_id, intake, section):
    cur = conn.cursor()
    cur.execute("INSERT INTO teacher_courses (semester_id, teacher_id, course_id, intake, section) "
                "VALUES (%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE teacher_id = %s",
                (semester_id, teacher_id, course_id, int(intake), section, teacher_id))
    conn.commit()


def remove_assignment(conn, assignment_id):
    cur = conn.cursor()
    cur.execute("DELETE FROM teacher_courses WHERE id = %s", (assignment_id,))
    conn.commit()


def clear_assignments(conn, semester_id):
    cur = conn.cursor()
    cur.execute("DELETE FROM teacher_courses WHERE semester_id = %s", (semester_id,))
    conn.commit()


def list_assignments(conn, semester_id, text=""):
    cur = conn.cursor()
    cur.execute(
        "SELECT a.id, t.teacher_id, t.name, c.course_code, c.course_name, "
        "       COALESCE(c.course_type, 'theory'), a.intake, a.section, "
        "       COALESCE(cnt.n, 0), COALESCE(t.teacher_code, ''), COALESCE(t.major, '') "
        "FROM teacher_courses a "
        "JOIN teachers t ON t.teacher_id = a.teacher_id "
        "JOIN courses c ON c.course_id = a.course_id "
        "LEFT JOIN (SELECT e.course_id, s.intake, s.section, COUNT(*) AS n "
        "             FROM enrollments e JOIN students s ON s.student_id = e.student_id "
        "            GROUP BY e.course_id, s.intake, s.section) cnt "
        "  ON cnt.course_id = a.course_id AND cnt.intake = a.intake AND cnt.section = a.section "
        "WHERE a.semester_id = %s ORDER BY c.course_code, a.intake, a.section, t.teacher_id", (semester_id,))
    rows = [dict(id=r[0], teacher_id=r[1], teacher=r[2], code=r[3], course=r[4],
                 ctype=r[5].title(), intake=r[6], section=r[7], size=r[8],
                 teacher_code=r[9], major=r[10]) for r in cur.fetchall()]
    text = text.strip().lower().replace(" ", "")
    if text:
        rows = [r for r in rows if text in r["teacher"].lower().replace(" ", "")
                or text in r["code"].lower() or text in r["course"].lower().replace(" ", "")
                or text == r["ctype"].lower() or text == str(r["intake"])
                or text == r["section"].lower() or text == r["teacher_code"].lower()
                or text == r["major"].lower()]
    return rows


def teachers_for_course(conn, course_id):
    """Teachers whose major matches the subject of the course (CSE111 -> major CSE).
    Returns (teachers, matched). If nobody matches, every teacher is returned and matched is False."""
    cur = conn.cursor()
    cur.execute("SELECT course_code FROM courses WHERE course_id = %s", (course_id,))
    r = cur.fetchone()
    subject = subject_of(r[0]) if r else ""
    cur.execute("SELECT teacher_id, COALESCE(teacher_code,''), name, COALESCE(major,''), rank_type "
                "FROM teachers ORDER BY teacher_code, teacher_id")
    allt = cur.fetchall()
    match = [t for t in allt if t[3].upper() == subject]
    return (match, True) if match else (allt, False)


def auto_assign(conn, semester_id):
    """Give a teacher to every course + intake + section that has none, matching the teacher's major
    with the course subject (CSE111 -> teachers with major CSE) and sharing the work fairly.
    Returns (added, without_major_match)."""
    cur = conn.cursor()
    cur.execute("SELECT teacher_id, COALESCE(major,'') FROM teachers ORDER BY teacher_id")
    teachers = cur.fetchall()
    if not teachers:
        return 0, 0
    cur.execute("SELECT course_id, course_code FROM courses")
    code_of = dict(cur.fetchall())
    subject = {cid: subject_of(code) for cid, code in code_of.items()}
    cur.execute("SELECT e.course_id, s.intake, s.section FROM enrollments e "
                "JOIN students s ON s.student_id = e.student_id GROUP BY e.course_id, s.intake, s.section")
    pairs = sorted(cur.fetchall(), key=lambda p: (code_of[p[0]], p[1], p[2]))
    cur.execute("SELECT teacher_id, course_id, intake, section FROM teacher_courses WHERE semester_id=%s",
                (semester_id,))
    load = defaultdict(int)
    done = set()
    for tid, cid, intake, sec in cur.fetchall():
        load[tid] += 1
        done.add((cid, intake, sec))

    by_major = defaultdict(list)
    for tid, major in teachers:
        by_major[major.upper()].append(tid)
    everyone = [t[0] for t in teachers]

    rows, unmatched = [], 0
    for cid, intake, sec in pairs:
        if (cid, intake, sec) in done:
            continue
        pool = by_major.get(subject[cid])
        if not pool:
            pool = everyone
            unmatched += 1
        tid = min(pool, key=lambda t: (load[t], t))
        load[tid] += 1
        rows.append((semester_id, tid, cid, intake, sec))
    cur.executemany("INSERT INTO teacher_courses (semester_id, teacher_id, course_id, intake, section) "
                    "VALUES (%s,%s,%s,%s,%s)", rows)
    conn.commit()
    return len(rows), unmatched


def exam_routine_rows(conn, dept=None, intake=None, section=None):
    """Exam routine rows (one row per exam room). Optionally filtered by dept, intake, and/or section."""
    cur = conn.cursor()
    if not (dept or intake is not None or section):
        cur.execute(
            "SELECT er.exam_date, ts.start_time, ts.end_time, c.course_code, c.course_name, "
            "       COALESCE(d.dept_code,''), b.building_no, r.room_no, "
            "       (SELECT COUNT(*) FROM seat_plan sp WHERE sp.exam_room_id = er.id), "
            "       (SELECT MIN(seat_no) FROM seat_plan sp WHERE sp.exam_room_id = er.id), "
            "       (SELECT MAX(seat_no) FROM seat_plan sp WHERE sp.exam_room_id = er.id), "
            "       (SELECT GROUP_CONCAT(t.name ORDER BY t.teacher_id SEPARATOR ', ') "
            "          FROM invigilations i JOIN teachers t ON t.teacher_id = i.teacher_id "
            "         WHERE i.exam_room_id = er.id) "
            "FROM exam_rooms er JOIN exams e ON e.exam_id = er.exam_id "
            "JOIN courses c ON c.course_id = e.course_id "
            "LEFT JOIN departments d ON d.dept_id = c.dept_id "
            "JOIN rooms r ON r.room_id = er.room_id JOIN buildings b ON b.building_id = r.building_id "
            "JOIN time_slots ts ON ts.slot_id = er.slot_id "
            "ORDER BY er.exam_date, er.slot_id, c.course_code, b.building_no, r.room_no")
    else:
        where, params = [], []
        if dept:
            where.append("sd.dept_code = %s")
            params.append(dept)
        if intake is not None:
            where.append("s.intake = %s")
            params.append(int(intake))
        if section:
            where.append("s.section = %s")
            params.append(section)
        cur.execute(
            "SELECT er.exam_date, ts.start_time, ts.end_time, c.course_code, c.course_name, "
            "       COALESCE(d.dept_code,''), b.building_no, r.room_no, "
            "       COUNT(sp.id), MIN(sp.seat_no), MAX(sp.seat_no), "
            "       (SELECT GROUP_CONCAT(t.name ORDER BY t.teacher_id SEPARATOR ', ') "
            "          FROM invigilations i JOIN teachers t ON t.teacher_id = i.teacher_id "
            "         WHERE i.exam_room_id = er.id) "
            "FROM exam_rooms er JOIN exams e ON e.exam_id = er.exam_id "
            "JOIN courses c ON c.course_id = e.course_id "
            "LEFT JOIN departments d ON d.dept_id = c.dept_id "
            "JOIN rooms r ON r.room_id = er.room_id JOIN buildings b ON b.building_id = r.building_id "
            "JOIN time_slots ts ON ts.slot_id = er.slot_id "
            "JOIN seat_plan sp ON sp.exam_room_id = er.id "
            "JOIN students s ON s.student_id = sp.student_id "
            "JOIN departments sd ON sd.dept_id = s.dept_id "
            f"WHERE {' AND '.join(where)} "
            "GROUP BY er.id, er.exam_date, er.slot_id, ts.start_time, ts.end_time, "
            "         c.course_code, c.course_name, d.dept_code, b.building_no, r.room_no "
            "ORDER BY er.exam_date, er.slot_id, c.course_code, b.building_no, r.room_no",
            tuple(params))
    return [dict(date=r[0], start=_t(r[1]), end=_t(r[2]), code=r[3], course=r[4], dept=r[5],
                 room=f"{r[6]}-{r[7]}", students=r[8], first=r[9] or 0, last=r[10] or 0,
                 teachers=r[11] or "-") for r in cur.fetchall()]


# ------------------------------------------------------------------- views
def _t(td):
    secs = int(td.total_seconds())
    return f"{secs // 3600:02d}:{(secs % 3600) // 60:02d}"


def student_timetable(conn, student_id, semester_id):
    cur = conn.cursor()
    cur.execute(
        "SELECT cr.weekday, cr.period_no, cr.start_time, cr.end_time, c.course_code, c.course_name, "
        "       t.name, COALESCE(t.teacher_code,''), b.building_no, r.room_no "
        "FROM students s "
        "JOIN enrollments e ON e.student_id = s.student_id "
        "JOIN teacher_courses a ON a.course_id = e.course_id AND a.intake = s.intake AND a.section = s.section "
        "     AND a.semester_id = %s "
        "JOIN class_routine cr ON cr.assignment_id = a.id "
        "JOIN courses c ON c.course_id = a.course_id "
        "JOIN teachers t ON t.teacher_id = a.teacher_id "
        "JOIN rooms r ON r.room_id = cr.room_id JOIN buildings b ON b.building_id = r.building_id "
        "WHERE s.student_id = %s ORDER BY cr.weekday, cr.period_no", (semester_id, student_id))
    return [dict(day=r[0], period=r[1], start=_t(r[2]), end=_t(r[3]), code=r[4], course=r[5],
                 teacher=r[6], teacher_code=r[7], room=f"{r[8]}-{r[9]}") for r in cur.fetchall()]


def student_courses(conn, student_id, semester_id):
    """Every course of the student with the teacher (None if not assigned yet)."""
    cur = conn.cursor()
    cur.execute(
        "SELECT c.course_id, c.course_code, c.course_name, t.name "
        "FROM students s JOIN enrollments e ON e.student_id = s.student_id "
        "JOIN courses c ON c.course_id = e.course_id "
        "LEFT JOIN teacher_courses a ON a.course_id = e.course_id AND a.intake = s.intake AND a.section = s.section "
        "     AND a.semester_id = %s "
        "LEFT JOIN teachers t ON t.teacher_id = a.teacher_id "
        "WHERE s.student_id = %s ORDER BY c.course_code", (semester_id, student_id))
    return [dict(course_id=r[0], code=r[1], course=r[2], teacher=r[3]) for r in cur.fetchall()]


def teacher_assignments(conn, teacher_id, semester_id):
    cur = conn.cursor()
    cur.execute(
        "SELECT a.id, a.course_id, c.course_code, c.course_name, a.intake, a.section, "
        "       COALESCE(d.dept_code,''), "
        "       (SELECT COUNT(*) FROM enrollments e JOIN students s ON s.student_id = e.student_id "
        "         WHERE e.course_id = a.course_id AND s.intake = a.intake AND s.section = a.section) "
        "FROM teacher_courses a JOIN courses c ON c.course_id = a.course_id "
        "LEFT JOIN departments d ON d.dept_id = c.dept_id "
        "WHERE a.teacher_id = %s AND a.semester_id = %s ORDER BY c.course_code, a.intake, a.section",
        (teacher_id, semester_id))
    return [dict(id=r[0], course_id=r[1], code=r[2], course=r[3], intake=r[4], section=r[5],
                 dept=r[6], size=r[7]) for r in cur.fetchall()]


def teacher_timetable(conn, teacher_id, semester_id):
    cur = conn.cursor()
    cur.execute(
        "SELECT cr.weekday, cr.period_no, cr.start_time, cr.end_time, c.course_code, c.course_name, "
        "       a.intake, a.section, b.building_no, r.room_no, a.id "
        "FROM teacher_courses a JOIN class_routine cr ON cr.assignment_id = a.id "
        "JOIN courses c ON c.course_id = a.course_id "
        "JOIN rooms r ON r.room_id = cr.room_id JOIN buildings b ON b.building_id = r.building_id "
        "WHERE a.teacher_id = %s AND a.semester_id = %s ORDER BY cr.weekday, cr.period_no",
        (teacher_id, semester_id))
    return [dict(day=r[0], period=r[1], start=_t(r[2]), end=_t(r[3]), code=r[4], course=r[5],
                 intake=r[6], section=r[7], room=f"{r[8]}-{r[9]}", assignment=r[10]) for r in cur.fetchall()]


def assignment_exam_rooms(conn, course_id, intake, section):
    """Exam date, time and the rooms where this intake + section's students sit."""
    cur = conn.cursor()
    cur.execute(
        "SELECT er.exam_date, ts.start_time, ts.end_time, b.building_no, r.room_no, "
        "       COUNT(*), MIN(sp.seat_no), MAX(sp.seat_no) "
        "FROM exams e JOIN exam_rooms er ON er.exam_id = e.exam_id "
        "JOIN seat_plan sp ON sp.exam_room_id = er.id "
        "JOIN students s ON s.student_id = sp.student_id AND s.intake = %s AND s.section = %s "
        "JOIN rooms r ON r.room_id = er.room_id JOIN buildings b ON b.building_id = r.building_id "
        "JOIN time_slots ts ON ts.slot_id = er.slot_id "
        "WHERE e.course_id = %s "
        "GROUP BY er.id, er.exam_date, ts.start_time, ts.end_time, b.building_no, r.room_no "
        "ORDER BY er.exam_date", (int(intake), section, course_id))
    return [dict(date=r[0], start=_t(r[1]), end=_t(r[2]), room=f"{r[3]}-{r[4]}",
                 students=r[5], first=r[6], last=r[7]) for r in cur.fetchall()]


def section_timetable(conn, dept, intake, section, semester_id):
    """Weekly timetable of one student department + intake + section (includes cross-dept courses)."""
    cur = conn.cursor()
    cur.execute(
        "SELECT cr.weekday, cr.period_no, cr.start_time, cr.end_time, c.course_code, c.course_name, "
        "       t.name, COALESCE(t.teacher_code,''), b.building_no, r.room_no "
        "FROM teacher_courses a JOIN class_routine cr ON cr.assignment_id = a.id "
        "JOIN courses c ON c.course_id = a.course_id "
        "JOIN teachers t ON t.teacher_id = a.teacher_id "
        "JOIN rooms r ON r.room_id = cr.room_id JOIN buildings b ON b.building_id = r.building_id "
        "WHERE a.semester_id = %s AND a.intake = %s AND a.section = %s "
        "  AND EXISTS (SELECT 1 FROM enrollments e "
        "                JOIN students s ON s.student_id = e.student_id "
        "                JOIN departments d ON d.dept_id = s.dept_id "
        "               WHERE e.course_id = a.course_id AND s.intake = a.intake "
        "                 AND s.section = a.section AND d.dept_code = %s) "
        "ORDER BY cr.weekday, cr.period_no", (semester_id, int(intake), section, dept))
    return [dict(day=r[0], period=r[1], start=_t(r[2]), end=_t(r[3]), code=r[4], course=r[5],
                 teacher=r[6], teacher_code=r[7], room=f"{r[8]}-{r[9]}") for r in cur.fetchall()]


def full_class_routine(conn, semester_id, dept=None):
    """All scheduled class routine entries grouped by student (dept, intake, section).
    Optionally filtered to one department (`dept`). Includes cross-department courses."""
    cur = conn.cursor()
    dept_sql = "AND sd.dept_code = %s " if dept else ""
    params = (semester_id, dept) if dept else (semester_id,)
    cur.execute(
        "SELECT sd.dept_code, a.intake, a.section, cr.weekday, cr.period_no, cr.start_time, cr.end_time, "
        "       c.course_code, c.course_name, t.name, COALESCE(t.teacher_code,''), b.building_no, r.room_no "
        "FROM teacher_courses a JOIN class_routine cr ON cr.assignment_id = a.id "
        "JOIN courses c ON c.course_id = a.course_id "
        "JOIN teachers t ON t.teacher_id = a.teacher_id "
        "JOIN rooms r ON r.room_id = cr.room_id JOIN buildings b ON b.building_id = r.building_id "
        "JOIN (SELECT DISTINCT e.course_id, s.intake, s.section, d.dept_code "
        "        FROM enrollments e JOIN students s ON s.student_id = e.student_id "
        "        JOIN departments d ON d.dept_id = s.dept_id) sd "
        "  ON sd.course_id = a.course_id AND sd.intake = a.intake AND sd.section = a.section "
        f"WHERE a.semester_id = %s {dept_sql}"
        "ORDER BY sd.dept_code, a.intake, a.section, cr.weekday, cr.period_no", params)
    grouped = defaultdict(list)
    for r in cur.fetchall():
        grouped[(r[0], r[1], r[2])].append(
            dict(day=r[3], period=r[4], start=_t(r[5]), end=_t(r[6]), code=r[7], course=r[8],
                 teacher=r[9], teacher_code=r[10], room=f"{r[11]}-{r[12]}")
        )
    cur.execute(
        "SELECT d.dept_code, s.intake, s.section, COUNT(*) "
        "FROM students s JOIN departments d ON d.dept_id = s.dept_id "
        "GROUP BY d.dept_code, s.intake, s.section"
    )
    sizes = {(r[0], r[1], r[2]): r[3] for r in cur.fetchall()}
    return [dict(dept=k[0], intake=k[1], section=k[2], students=sizes.get(k, 0), items=grouped[k])
            for k in sorted(grouped, key=lambda x: (x[0], x[1], x[2]))]


def exam_routine_by_section(conn, semester_id=None, dept=None, intake=None, section=None):
    """Exam routine grouped by (dept, intake, section) for BUBT-style per-section Exam Routine PDF."""
    cur = conn.cursor()
    cur.execute("SELECT MIN(exam_date) FROM exams WHERE exam_date IS NOT NULL")
    first_row = cur.fetchone()
    first_date = first_row[0] if first_row and first_row[0] else None
    if first_date is None:
        return []

    where, params = [], []
    if dept:
        where.append("sd.dept_code = %s")
        params.append(dept)
    if intake is not None:
        where.append("s.intake = %s")
        params.append(int(intake))
    if section:
        where.append("s.section = %s")
        params.append(section)
    where_sql = ("WHERE " + " AND ".join(where) + " ") if where else ""

    tc_join = ""
    tc_col = "''"
    if semester_id:
        tc_join = (
            "LEFT JOIN teacher_courses tc ON tc.semester_id = %s "
            "  AND tc.course_id = e.course_id AND tc.intake = s.intake AND tc.section = s.section "
            "LEFT JOIN teachers ct ON ct.teacher_id = tc.teacher_id "
        )
        tc_col = "COALESCE(ct.teacher_code, '')"
        params = [semester_id] + params

    cur.execute(
        f"SELECT sd.dept_code, s.intake, s.section, er.exam_date, ts.start_time, ts.end_time, "
        f"       c.course_code, c.course_name, {tc_col}, COUNT(sp.id), b.building_no, r.room_no, "
        f"       (SELECT GROUP_CONCAT(COALESCE(NULLIF(t.teacher_code,''), t.name) "
        f"                ORDER BY t.teacher_id SEPARATOR ', ') "
        f"          FROM invigilations i JOIN teachers t ON t.teacher_id = i.teacher_id "
        f"         WHERE i.exam_room_id = er.id) "
        f"FROM exam_rooms er JOIN exams e ON e.exam_id = er.exam_id "
        f"JOIN courses c ON c.course_id = e.course_id "
        f"JOIN rooms r ON r.room_id = er.room_id JOIN buildings b ON b.building_id = r.building_id "
        f"JOIN time_slots ts ON ts.slot_id = er.slot_id "
        f"JOIN seat_plan sp ON sp.exam_room_id = er.id "
        f"JOIN students s ON s.student_id = sp.student_id "
        f"JOIN departments sd ON sd.dept_id = s.dept_id "
        f"{tc_join}"
        f"{where_sql}"
        f"GROUP BY sd.dept_code, s.intake, s.section, er.id, er.exam_date, er.slot_id, "
        f"         ts.start_time, ts.end_time, c.course_code, c.course_name, {tc_col}, "
        f"         b.building_no, r.room_no "
        f"ORDER BY sd.dept_code, s.intake, s.section, er.exam_date, er.slot_id, c.course_code",
        tuple(params))

    grouped = defaultdict(list)
    for r in cur.fetchall():
        day_no = f"D{(r[3] - first_date).days + 1}"
        grouped[(r[0], r[1], r[2])].append(dict(
            day_no=day_no, date=r[3], start=_t(r[4]), end=_t(r[5]), code=r[6], course=r[7],
            teacher_code=r[8] or "-", students=r[9], room=f"{r[10]}-{r[11]}", invigilators=r[12] or "-",
        ))
    return [dict(dept=k[0], intake=k[1], section=k[2], rows=grouped[k])
            for k in sorted(grouped, key=lambda x: (x[0], x[1], x[2]))]


def dept_intake_sections(conn):
    """{dept_code: {intake: [sections]}} for the admin preview boxes."""
    cur = conn.cursor()
    cur.execute("SELECT d.dept_code, s.intake, s.section FROM students s JOIN departments d "
                "ON d.dept_id = s.dept_id GROUP BY d.dept_code, s.intake, s.section ORDER BY 1, 2, 3")
    out = {}
    for dept, intake, sec in cur.fetchall():
        out.setdefault(dept, {}).setdefault(intake, []).append(sec)
    return out


def section_size(conn, dept, intake, section):
    """Number of students of one department + intake + section (for the admin PDF)."""
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM students s JOIN departments d ON d.dept_id = s.dept_id "
                "WHERE d.dept_code = %s AND s.intake = %s AND s.section = %s",
                (dept, int(intake), section))
    return cur.fetchone()[0]
