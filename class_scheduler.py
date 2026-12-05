"""Class routine generator (weekly timetable).

For the active semester it places every course + intake + section into a day, period(s), and room.

Rules:
  - Theory courses: placed `classes_per_week` times on separate days in regular classrooms.
  - Lab courses: placed ONCE per week as 2 CONSECUTIVE periods (e.g. 1.5h x 2 = 3h) in a Lab room.
  - The classes of a section on one day come one after another (no empty period between them).
  - A teacher is never in two classes at the same day and period.
  - A student (section) never has two classes at the same day and period.
  - A room holds one class at a time and must be big enough for the section.
  - A section tries to keep the same classroom (home room) for theory courses.
Class days, period times, breaks and classes per week come from the admin's Time settings.
"""
from collections import defaultdict

import academic
from db import get_connection


def load_inputs(conn, semester_id):
    cur = conn.cursor()
    cur.execute(
        "SELECT a.id, a.teacher_id, a.course_id, COALESCE(c.course_type, 'theory'), "
        "       COALESCE(sd.dept_id, c.dept_id), a.intake, a.section "
        "FROM teacher_courses a JOIN courses c ON c.course_id = a.course_id "
        "LEFT JOIN (SELECT e.course_id, s.intake, s.section, MIN(s.dept_id) AS dept_id "
        "             FROM enrollments e JOIN students s ON s.student_id = e.student_id "
        "            GROUP BY e.course_id, s.intake, s.section) sd "
        "  ON sd.course_id = a.course_id AND sd.intake = a.intake AND sd.section = a.section "
        "WHERE a.semester_id = %s ORDER BY a.id", (semester_id,))
    assignments = {
        r[0]: dict(id=r[0], teacher=r[1], course=r[2], ctype=r[3].lower(),
                   dept=r[4], intake=r[5], section=r[6])
        for r in cur.fetchall()
    }
    cur.execute(
        "SELECT a.id, e.student_id FROM teacher_courses a "
        "JOIN enrollments e ON e.course_id = a.course_id "
        "JOIN students s ON s.student_id = e.student_id AND s.intake = a.intake AND s.section = a.section "
        "WHERE a.semester_id = %s", (semester_id,))
    students = defaultdict(set)
    for aid, sid in cur.fetchall():
        students[aid].add(sid)
    cur.execute("SELECT room_id, capacity, COALESCE(room_type, 'classroom') FROM rooms ORDER BY capacity, room_id")
    rooms = [(r[0], r[1], r[2].lower()) for r in cur.fetchall()]
    return assignments, students, rooms


def build_plan(assignments, students, rooms, days, periods, per_week):
    """Compact timetable supporting both Theory (single periods across days in classrooms)
    and Lab (2 consecutive periods on 1 day in a lab room).
    Returns (meetings, unplaced). meetings = [(assignment_id, day, period_no, room_id)]."""
    P, D = len(periods), len(days)
    size = {a: len(students[a]) for a in assignments}
    by_student = defaultdict(list)
    for aid, sids in students.items():
        for sid in sids:
            by_student[sid].append(aid)
    conflicts = defaultdict(set)
    for lst in by_student.values():
        group = set(lst)
        for a in lst:
            conflicts[a] |= group
    for a in assignments:
        conflicts[a].discard(a)
    key_of = {a: (assignments[a]["dept"], assignments[a]["intake"], assignments[a]["section"])
              for a in assignments}
    groups = defaultdict(list)
    for a in sorted(assignments):
        groups[key_of[a]].append(a)
    group_keys = sorted(groups)

    capacity = {rid: cap for rid, cap, _ in rooms}
    lab_rooms = [(rid, cap) for rid, cap, rt in rooms if rt == "lab"]
    class_rooms = [(rid, cap) for rid, cap, rt in rooms if rt != "lab"]
    if not lab_rooms:
        lab_rooms = [(rid, cap) for rid, cap, _ in rooms]
    if not class_rooms:
        class_rooms = [(rid, cap) for rid, cap, _ in rooms]

    placed_at = defaultdict(set)          # (day, period) -> assignment ids
    teacher_busy = set()                  # (teacher, day, period)
    room_busy = set()                     # (room, day, period)
    class_load = defaultdict(int)         # (day, period) -> theory classes
    lab_load = defaultdict(int)           # (day, period) -> lab classes
    used_days = defaultdict(set)          # assignment -> days
    remaining = {a: (1 if assignments[a]["ctype"] == "lab" else per_week) for a in assignments}
    home = {}                             # section -> preferred theory classroom
    day_room = {}                         # (section, day) -> classroom already used by section on that day
    blocks = defaultdict(dict)            # (section, day) -> {period: assignment}
    meetings = []

    def is_lab(a):
        return assignments[a]["ctype"] == "lab"

    def free_room(a, day, p, key, forced_room=None):
        if (assignments[a]["teacher"], day, p) in teacher_busy:
            return None
        if conflicts[a] & placed_at[(day, p)]:
            return None
        if forced_room is not None:
            if capacity[forced_room] >= size[a] and (forced_room, day, p) not in room_busy:
                return forced_room
            return None
        pool = lab_rooms if is_lab(a) else class_rooms
        if not is_lab(a):
            # 1) Strongly prefer the classroom already used by this section on the SAME day
            same_day = day_room.get((key, day))
            if same_day is not None and capacity[same_day] >= size[a] and (same_day, day, p) not in room_busy:
                return same_day
            # 2) Otherwise prefer the section's weekly home classroom
            pref = home.get(key)
            if pref is not None and capacity[pref] >= size[a] and (pref, day, p) not in room_busy:
                return pref
        for rid, cap in pool:
            if cap >= size[a] and (rid, day, p) not in room_busy:
                return rid
        return None

    def free_lab_pair(a, day, p):
        """Find one lab room free for both consecutive periods p and p+1."""
        if p < 1 or p + 1 > P:
            return None
        t = assignments[a]["teacher"]
        for q in (p, p + 1):
            if (t, day, q) in teacher_busy:
                return None
            if conflicts[a] & placed_at[(day, q)]:
                return None
        for rid, cap in lab_rooms:
            if cap >= size[a] and (rid, day, p) not in room_busy and (rid, day, p + 1) not in room_busy:
                return rid
        return None

    def commit(a, day, p, room, key, decrement=True):
        placed_at[(day, p)].add(a)
        teacher_busy.add((assignments[a]["teacher"], day, p))
        room_busy.add((room, day, p))
        if is_lab(a):
            lab_load[(day, p)] += 1
        else:
            class_load[(day, p)] += 1
        used_days[a].add(day)
        if decrement:
            remaining[a] -= 1
        blocks[(key, day)][p] = a
        if not is_lab(a):
            home.setdefault(key, room)
            day_room.setdefault((key, day), room)
        meetings.append((a, day, p, room))

    # ---- Pass 0: place LAB courses (2 consecutive periods on 1 day in a lab room)
    lab_day_load = defaultdict(int)
    for gi, key in enumerate(group_keys):
        labs = [a for a in groups[key] if is_lab(a)]
        for li, a in enumerate(labs):
            if remaining[a] <= 0:
                continue
            day_order = sorted(days, key=lambda d: (len(blocks[(key, d)]), lab_day_load[d],
                                                    (days.index(d) + gi + li) % D))
            placed = False
            for day in day_order:
                blk = blocks[(key, day)]
                if blk:
                    # Keep compact: adjacent to existing block
                    cand_starts = [min(blk) - 2, max(blk) + 1]
                else:
                    cand_starts = sorted(range(1, P), key=lambda s: (lab_load[(day, s)] + lab_load[(day, s + 1)], s))
                for p in cand_starts:
                    rid = free_lab_pair(a, day, p)
                    if rid is not None:
                        commit(a, day, p, rid, key, decrement=False)
                        commit(a, day, p + 1, rid, key, decrement=True)
                        lab_day_load[day] += 1
                        placed = True
                        break
                if placed:
                    break

    def can_use_day(a, day):
        return (not is_lab(a)) and remaining[a] > 0 and not (day in used_days[a] and D >= per_week)

    def pick(cands, day, periods_list, key):
        """Choose one theory class for every period of the block (depth first, small search).
        Strongly prefers keeping ALL periods of the block in ONE single classroom."""
        max_need = max((size[a] for a in cands), default=0)
        # Candidate single classrooms free for the ENTIRE daily block (home room first)
        single_rooms = []
        pref = day_room.get((key, day)) or home.get(key)
        if pref is not None and capacity[pref] >= max_need and all((pref, day, q) not in room_busy for q in periods_list):
            single_rooms.append(pref)
        for rid, cap in class_rooms:
            if rid != pref and cap >= max_need and all((rid, day, q) not in room_busy for q in periods_list):
                single_rooms.append(rid)
                break  # one free classroom for the whole block is enough to try

        def run(forced_room):
            chosen, budget = [], [3000]

            def go(i):
                if i == len(periods_list):
                    return True
                budget[0] -= 1
                if budget[0] < 0:
                    return False
                p = periods_list[i]
                for a in cands:
                    if any(c[0] == a for c in chosen):
                        continue
                    room = free_room(a, day, p, key, forced_room=forced_room)
                    if room is None:
                        continue
                    chosen.append((a, p, room))
                    if go(i + 1):
                        return True
                    chosen.pop()
                return False

            return chosen if go(0) else None

        for rid in single_rooms:
            res = run(rid)
            if res is not None:
                return res
        return run(None)

    # ---- Pass 1: place THEORY courses day by day, section by section (compact blocks)
    for di, day in enumerate(days):
        order = group_keys[di % len(group_keys):] + group_keys[:di % len(group_keys)] if group_keys else []
        for key in order:
            members = [a for a in groups[key] if not is_lab(a)]
            total = sum(remaining[a] for a in members)
            if total <= 0:
                continue
            blk = blocks[(key, day)]
            # If this day already has a 2-period lab for this section, prefer placing theory on other days first
            days_left = max(1, sum(1 for dj in range(di, D) if not blocks[(key, days[dj])]))
            if blk:
                continue
            want = -(-total // days_left)
            cands = [a for a in members if can_use_day(a, day)]
            cands.sort(key=lambda a: (-remaining[a], a))
            n = min(want, len(cands), P)
            while n > 0:
                starts = sorted(range(1, P - n + 2), key=lambda s: (sum(class_load[(day, q)] for q in range(s, s + n)), s))
                done = None
                for s in starts:
                    done = pick(cands, day, list(range(s, s + n)), key)
                    if done:
                        break
                if done:
                    for a, p, room in done:
                        commit(a, day, p, room, key)
                    break
                n -= 1

    # ---- Pass 2: place any leftover theory classes adjacent to an existing block (still no gaps)
    progress = True
    while progress:
        progress = False
        for key in group_keys:
            for a in groups[key]:
                if is_lab(a):
                    continue
                while remaining[a] > 0:
                    placed = False
                    for day in days:
                        if not can_use_day(a, day):
                            continue
                        blk = blocks.get((key, day), {})
                        if blk:
                            options = [min(blk) - 1, max(blk) + 1]
                        else:
                            options = sorted(range(1, P + 1), key=lambda q: (class_load[(day, q)], q))
                        for p in options:
                            if 1 <= p <= P:
                                room = free_room(a, day, p, key)
                                if room is not None:
                                    commit(a, day, p, room, key)
                                    placed = progress = True
                                    break
                        if placed:
                            break
                    if not placed:
                        break

    # ---- Pass 3: fallback for any rare remaining theory class (try any free slot on an unused day)
    for key in group_keys:
        for a in groups[key]:
            if is_lab(a):
                continue
            while remaining[a] > 0:
                placed = False
                for day in days:
                    if not can_use_day(a, day):
                        continue
                    for p in sorted(range(1, P + 1), key=lambda q: (class_load[(day, q)], q)):
                        room = free_room(a, day, p, key)
                        if room is not None:
                            commit(a, day, p, room, key)
                            placed = True
                            break
                    if placed:
                        break
                if not placed:
                    break
    unplaced = [a for a in assignments for _ in range(remaining[a])]
    return meetings, unplaced


def check_compact(assignments, students, meetings):
    """Number of section-days that have an empty period between two classes (should be 0)."""
    key_of = {a: (assignments[a]["dept"], assignments[a]["intake"], assignments[a]["section"])
              for a in assignments}
    rows = defaultdict(list)
    for a, d, p, _ in meetings:
        rows[(key_of[a], d)].append(p)
    return sum(1 for ps in rows.values() if sorted(ps) != list(range(min(ps), max(ps) + 1)))


def verify(assignments, students, rooms, meetings):
    """Independent check of all rules. Returns a list of problems (empty = fine)."""
    cap = {rid: c for rid, c, _ in rooms}
    rtype = {rid: rt for rid, _, rt in rooms}
    has_labs = any(rt == "lab" for _, _, rt in rooms)
    errors = []
    teacher_slot, room_slot, student_slot = set(), set(), set()
    lab_slots = defaultdict(list)
    for a, d, p, room in meetings:
        t = assignments[a]["teacher"]
        if (t, d, p) in teacher_slot:
            errors.append(f"teacher {t} double booked on day {d} period {p}")
        teacher_slot.add((t, d, p))
        if (room, d, p) in room_slot:
            errors.append(f"room {room} double booked on day {d} period {p}")
        room_slot.add((room, d, p))
        if cap[room] < len(students[a]):
            errors.append(f"room {room} is too small for assignment {a}")
        if assignments[a]["ctype"] == "lab":
            if has_labs and rtype[room] != "lab":
                errors.append(f"lab assignment {a} placed in non-lab room {room}")
            lab_slots[a].append((d, p, room))
        for sid in students[a]:
            if (sid, d, p) in student_slot:
                errors.append(f"student {sid} has two classes on day {d} period {p}")
                break
            student_slot.add((sid, d, p))
    for a, items in lab_slots.items():
        if len(items) != 2 or items[0][0] != items[1][0] or abs(items[0][1] - items[1][1]) != 1 or items[0][2] != items[1][2]:
            errors.append(f"lab assignment {a} is not 2 consecutive periods in 1 lab room on 1 day")
    return errors


def generate(conn, semester_id):
    """Build and save the class routine. Returns (placed_count, unplaced_count, message)."""
    settings = academic.get_settings(conn)
    periods = academic.class_periods(settings)
    days = academic.parse_days(settings["class_days"])
    per_week = int(settings["classes_per_week"])
    if not days:
        return 0, 0, "Choose at least one class day in Time settings."
    assignments, students, rooms = load_inputs(conn, semester_id)
    if not assignments:
        return 0, 0, "No teacher is assigned yet. Assign courses to teachers first."
    if not rooms:
        return 0, 0, "No rooms found. Import the CSV data first."
    meetings, unplaced = build_plan(assignments, students, rooms, days, periods, per_week)
    problems = verify(assignments, students, rooms, meetings)
    if problems:
        return 0, len(unplaced), "Internal check failed: " + problems[0]
    gaps = check_compact(assignments, students, meetings)
    times = {no: (a, b) for no, a, b in periods}
    cur = conn.cursor()
    cur.execute("DELETE FROM class_routine WHERE semester_id = %s", (semester_id,))
    cur.executemany(
        "INSERT INTO class_routine (semester_id, assignment_id, weekday, period_no, "
        "start_time, end_time, room_id) VALUES (%s,%s,%s,%s,%s,%s,%s)",
        [(semester_id, a, d, p, times[p][0], times[p][1], room) for a, d, p, room in meetings])
    conn.commit()
    lab_count = sum(1 for a in assignments if assignments[a]["ctype"] == "lab")
    msg = (f"Placed {len(meetings)} class periods ({lab_count} lab sessions of 2 consecutive periods; "
           f"empty periods inside a day: {gaps}).")
    if unplaced:
        msg += (f" {len(unplaced)} session(s) could not be placed. Add more periods, days or "
                f"rooms/labs, or reduce classes per week.")
    return len(meetings), len(unplaced), msg


def main():
    conn = get_connection()
    try:
        sem = academic.active_semester(conn)
        if not sem:
            print("No active semester. Create one first.")
            return
        print(f"Semester: {academic.semester_text(sem)}")
        print(generate(conn, sem["id"])[2])
    finally:
        conn.close()


if __name__ == "__main__":
    main()
