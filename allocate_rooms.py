"""Part 5: Room Allocation + Seat Plan
For every exam (date + slot) it chooses real rooms and gives each student a
room and a seat number.

Rules:
  - One room = one course in a time slot.
  - Room capacity is never exceeded.
  - Each (intake, section) stays together in ONE room whenever a room fits,
    and prefers the section's home exam room across all its exams.
  - A course/section that needs more than one room tries to stay in one building.
"""
from collections import defaultdict

from db import get_connection

CREATE_SEAT_PLAN = """
CREATE TABLE IF NOT EXISTS seat_plan (
  id INT AUTO_INCREMENT PRIMARY KEY,
  exam_room_id INT NOT NULL,
  student_id VARCHAR(20) NOT NULL,
  seat_no INT NOT NULL,
  UNIQUE (exam_room_id, seat_no),
  UNIQUE (exam_room_id, student_id),
  FOREIGN KEY (exam_room_id) REFERENCES exam_rooms(id),
  FOREIGN KEY (student_id) REFERENCES students(student_id)
)
"""


# ---------- Step 1: load data ----------
def load_data(conn):
    cur = conn.cursor()
    cur.execute(
        "SELECT e.exam_id, c.course_code, e.exam_date, e.slot_id, e.course_id "
        "FROM exams e JOIN courses c ON c.course_id = e.course_id "
        "WHERE e.exam_date IS NOT NULL ORDER BY e.exam_date, e.slot_id, c.course_code")
    exams = [dict(exam_id=r[0], code=r[1], date=r[2], slot=r[3], course_id=r[4])
             for r in cur.fetchall()]
    cur.execute(
        "SELECT r.room_id, b.building_no, r.room_no, r.capacity "
        "FROM rooms r JOIN buildings b ON b.building_id = r.building_id")
    rooms = [dict(room_id=r[0], building=r[1], room_no=r[2], capacity=r[3])
             for r in cur.fetchall()]
    cur.execute(
        "SELECT e.course_id, s.dept_id, s.intake, s.section, e.student_id "
        "FROM enrollments e JOIN students s ON s.student_id = e.student_id "
        "ORDER BY s.dept_id, s.intake, s.section, e.student_id")
    sections = defaultdict(lambda: defaultdict(list))
    for course_id, dept_id, intake, sec, student_id in cur.fetchall():
        sections[course_id][(dept_id, intake, sec)].append(student_id)
    return exams, rooms, sections


# ---------- Step 2: choose room(s) for one section/group ----------
def pick_rooms(free, size, preferred_id=None):
    """free = list of room dicts that are still empty. Returns chosen rooms or None."""
    if preferred_id is not None:
        for r in free:
            if r["room_id"] == preferred_id and r["capacity"] >= size:
                return [r]

    fits = [r for r in free if r["capacity"] >= size]
    if fits:                                            # smallest single room that fits
        return [min(fits, key=lambda r: (r["capacity"], r["building"], r["room_no"]))]

    best = None                                         # try to stay in one building
    for b in sorted({r["building"] for r in free}):
        in_b = sorted([r for r in free if r["building"] == b],
                      key=lambda r: -r["capacity"])
        chosen, total = [], 0
        for r in in_b:
            chosen.append(r)
            total += r["capacity"]
            if total >= size:
                key = (len(chosen), total - size)
                if best is None or key < best[0]:
                    best = (key, chosen)
                break
    if best:
        return best[1]

    chosen, total = [], 0                               # spread over buildings
    for r in sorted(free, key=lambda r: -r["capacity"]):
        chosen.append(r)
        total += r["capacity"]
        if total >= size:
            return chosen
    return None


def assign_seats(student_ids, chosen_rooms):
    """Fill rooms one by one. Returns [(room, student_id, seat_no)]."""
    seats, i = [], 0
    for room in sorted(chosen_rooms, key=lambda r: (r["building"], r["room_no"])):
        for seat_no in range(1, room["capacity"] + 1):
            if i >= len(student_ids):
                break
            seats.append((room, student_ids[i], seat_no))
            i += 1
    return seats


def allocate_slot_sections(group, sections, rooms, home_room):
    """Allocate rooms for one (date, slot) keeping each (dept, intake, section) together in 1 room
    and preferring each section's home exam room. Falls back to course-level packing if needed."""
    free = list(rooms)
    seat_map = {}   # exam_id -> [(room, student_id, seat_no)]
    # Try section-by-section first (keeps each section in its own single room!)
    section_ok = True
    temp_free = list(rooms)
    temp_seats = {}
    temp_home = dict(home_room)
    for e in sorted(group, key=lambda x: -sum(len(v) for v in sections[x["course_id"]].values())):
        sec_dict = sections[e["course_id"]]
        e_seats = []
        for skey in sorted(sec_dict):
            sids = sec_dict[skey]
            chosen = pick_rooms(temp_free, len(sids), preferred_id=temp_home.get(skey))
            if chosen is None:
                section_ok = False
                break
            for r in chosen:
                temp_free.remove(r)
            if len(chosen) == 1:
                temp_home.setdefault(skey, chosen[0]["room_id"])
            e_seats.extend(assign_seats(sids, chosen))
        if not section_ok:
            break
        temp_seats[e["exam_id"]] = e_seats

    if section_ok:
        home_room.update(temp_home)
        return temp_seats

    # Fallback: pack entire course together (if there are fewer rooms than sections)
    for e in sorted(group, key=lambda x: -sum(len(v) for v in sections[x["course_id"]].values())):
        sids = [sid for skey in sorted(sections[e["course_id"]]) for sid in sections[e["course_id"]][skey]]
        chosen = pick_rooms(free, len(sids))
        if chosen is None:
            raise RuntimeError(f"No rooms left for {e['code']} ({len(sids)} students) in this slot")
        for r in chosen:
            free.remove(r)
        seat_map[e["exam_id"]] = assign_seats(sids, chosen)
    return seat_map


# ---------- Step 4: save ----------
def save(conn, plan):
    cur = conn.cursor()
    cur.execute(CREATE_SEAT_PLAN)
    cur.execute("DELETE FROM seat_plan")        # old room plan is replaced
    cur.execute("DELETE FROM invigilations")
    cur.execute("DELETE FROM exam_rooms")
    for exam, seats in plan:
        by_room = defaultdict(list)
        for room, student_id, seat_no in seats:
            by_room[room["room_id"]].append((student_id, seat_no))
        for room_id, items in by_room.items():
            cur.execute(
                "INSERT INTO exam_rooms (exam_id, room_id, exam_date, slot_id) "
                "VALUES (%s,%s,%s,%s)",
                (exam["exam_id"], room_id, exam["date"], exam["slot"]))
            er_id = cur.lastrowid
            cur.executemany(
                "INSERT INTO seat_plan (exam_room_id, student_id, seat_no) VALUES (%s,%s,%s)",
                [(er_id, s, n) for s, n in items])
    conn.commit()


def main():
    conn = get_connection()
    try:
        exams, rooms, sections = load_data(conn)
        if not exams:
            print("No exams found. Run scheduler.py first.")
            return

        groups = defaultdict(list)
        for e in exams:
            groups[(e["date"], e["slot"])].append(e)

        plan = []
        home_room = {}   # (dept_id, intake, section) -> preferred exam room_id
        print("\n=== ROOM ALLOCATION ===")
        print(f"{'Date':<12}{'Slot':<6}{'Course':<9}{'Students':<10}Rooms (building-room: seats used/capacity)")
        for (d, s), group in sorted(groups.items()):
            seat_map = allocate_slot_sections(group, sections, rooms, home_room)
            for e in sorted(group, key=lambda x: x["code"]):
                seats = seat_map[e["exam_id"]]
                total_students = sum(len(v) for v in sections[e["course_id"]].values())
                assert len(seats) == total_students, "some student has no seat"
                plan.append((e, seats))
                used = defaultdict(int)
                room_objs = {}
                for room, _, _ in seats:
                    used[room["room_id"]] += 1
                    room_objs[room["room_id"]] = room
                txt = ", ".join(f"{r['building']}-{r['room_no']}: {used[r['room_id']]}/{r['capacity']}"
                                for r in sorted(room_objs.values(),
                                                key=lambda r: (r["building"], r["room_no"])))
                print(f"{d.isoformat():<12}{s:<6}{e['code']:<9}{total_students:<10}{txt}")

        save(conn, plan)
        print("\nRoom allocation and seat plan saved (tables: exam_rooms, seat_plan).")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
