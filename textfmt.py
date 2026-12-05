"""Small text helpers shared by the screens and the PDF files."""
import re

_CODE = re.compile(r"^([A-Za-z]+)\s*(\d+)$")


def fmt_code(code):
    """CSE101 -> 'CSE 101'. Other text is unchanged."""
    code = str(code or "")
    m = _CODE.match(code.strip())
    return f"{m.group(1)} {m.group(2)}" if m else code


def raw_code(text):
    """'CSE 101' -> 'CSE101' (back to the stored value)."""
    return str(text or "").replace(" ", "")


def subject_of(course_code):
    """CSE111 -> 'CSE' (the letters before the course number)."""
    m = re.match(r"^([A-Za-z]+)", str(course_code or "").strip())
    return m.group(1).upper() if m else ""


def fmt_ampm(hhmm):
    """'08:15' -> '08:15 AM', '14:45' -> '02:45 PM'."""
    try:
        h, m = map(int, str(hhmm).strip().split(":"))
    except ValueError:
        return str(hhmm)
    ap = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12:02d}:{m:02d} {ap}"
