# RoutineX: An Automated Class and Exam Routine Scheduling System

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![CustomTkinter](https://img.shields.io/badge/GUI-CustomTkinter-55B9C8)
![MySQL](https://img.shields.io/badge/Database-MySQL%20%2F%20XAMPP-4479A1?logo=mysql&logoColor=white)
![PDF](https://img.shields.io/badge/PDF%20Export-fpdf2-1B365D)
![Course](https://img.shields.io/badge/BUBT-CSE%20400%20(SDP--II)-2D6A4F)

**RoutineX** is a native Python desktop application built with **CustomTkinter** and **MySQL** that automates university-wide **weekly class timetables** and **examination routines** (including room allocation, sequential seat planning, and rank-balanced faculty invigilation) from bulk CSV datasets—complete with role-based portals for **Administrators**, **Teachers**, and **Students**, plus **BUBT-style print-ready PDF booklets**.

---

## Table of Contents

1. [Key Features](#key-features)
2. [Tech Stack & Prerequisites](#tech-stack--prerequisites)
3. [Installation & Quick Start](#installation--quick-start)
4. [Login Credentials & First-Time Registration](#login-credentials--first-time-registration)
5. [Step-by-Step Usage Guide](#step-by-step-usage-guide)
6. [CSV Input Format & Demo Dataset](#csv-input-format--demo-dataset)
7. [System Architecture & Scheduling Algorithms](#system-architecture--scheduling-algorithms)
8. [Project Structure](#project-structure)
9. [Verified Benchmark Results](#verified-benchmark-results)
10. [Development Team & Supervision](#development-team--supervision)

---

## Key Features

- **Validated 5-CSV Bulk Data Import:** Pre-validates columns, data types, academic designations, course/room types, and foreign-key integrity across `students.csv`, `courses.csv`, `enrollments.csv`, `teachers.csv`, and `rooms.csv` before writing to MySQL, automatically generating unique name-initial **Teacher Codes** (e.g., `KAK`, `IBF`).
- **4-Pass Automated Class Routine Solver (`class_scheduler.py`):**
  - Separates **Theory** courses (`1.5 hrs × 2 days/week` in `classroom` rooms) from **Laboratory** courses (`1.5 hrs × 2 consecutive periods = 3 hrs` once/week in dedicated `lab` rooms).
  - Packs daily classes into **compact, gap-free blocks** (zero idle empty periods within a section's day).
  - Maximizes **same-day classroom consistency** so students stay in the same room throughout the day whenever available.
- **DSATUR Automated Exam Routine Pipeline (`scheduler.py`, `allocate_rooms.py`, `assign_teachers.py`):**
  - Automatically **excludes laboratory courses** from written exam schedules (evaluated in regular lab sessions).
  - Enforces **at least 1 full calendar day break** (`MIN_DAY_DIFF = 2`) between any two exams for the same student/section.
  - Allocates **section-aware home exam rooms** (keeping each `Dept + Intake + Section` together in one consistent room across exam days) with sequential **seat numbers**.
  - Rotates faculty invigilators fairly (`max(2, ceil(students / 30))` teachers per room) while placing **at most 1 senior faculty member** (`Assistant Professor`, `Associate Professor`, or `Professor`) per exam room alongside `Lecturers` / `Senior Lecturers`.
- **Flexible Semesters, Bell Times & Optional Breaks:** Supports multiple semesters (with one active term), customizable class/exam durations and working days, and **optional** breaks (**Snacks**, **Lunch**, and up to **5 Prayer breaks**—all off by default and freely toggleable).
- **Role-Based Portals & Security:**
  - Salted **PBKDF2-HMAC-SHA256** (`150,000` iterations, `16-byte` random salt, constant-time `hmac.compare_digest`) password hashing and `100%` parameterized SQL queries.
  - Dedicated **Admin Panel** (guided 6-step drawer), **Teacher Portal** (4 pages), and **Student Portal** (3 pages).
- **BUBT-Style 12-Hour AM/PM PDF Exports (`fpdf2`):**
  - **Department Class Routine PDF** (A4 Landscape Days × Time-Slots matrix with breaks + Course & Faculty Legend per section) and **Section Class Routine PDF**.
  - **Department Exam Routine PDF** grouped by `Intake (Section)` with `Day No.`, `Date`, `Time (AM/PM)`, `Course Code & Title`, `Teacher Code`, `Room`, and auto-assigned `Invigilators`.
  - **Personal PDFs** for Student Class Routine, Student Exam & Seat Plan, Teacher Class Routine, and Teacher Exam Duty.
- **Polished Desktop UX:** Bundled **DM Sans** typography, instant **Light / Dark Mode** persistence (`prefs.json`), interactive calendar date picker, background worker threads (non-freezing UI), and smooth mouse-wheel + laptop **2-finger touchpad scrolling**.

---

## Tech Stack & Prerequisites

| Component | Technology / Package | Version |
| :--- | :--- | :--- |
| **Language** | Python | `3.10+` |
| **Desktop GUI** | `customtkinter` + `tkinter` / `ttk` | `5.2+` (tested on `6.0.0`) |
| **Database Server** | MySQL / MariaDB (via **XAMPP**) | MySQL `8.0+` / MariaDB `10.4+` |
| **MySQL Driver** | `mysql-connector-python` | `9.0+` |
| **PDF Engine** | `fpdf2` (+ `Pillow`) | `2.7+` |
| **Typography** | Bundled `DM Sans` (`Regular`, `SemiBold`, `Bold`) | Included in `fonts/` |

---

## Installation & Quick Start

### 1. Clone the Repository
```bash
git clone https://github.com/sadik-sayef/routineX.git
cd routineX
```

### 2. Start MySQL Server (XAMPP)
1. Open **XAMPP Control Panel** and click **Start** next to **MySQL**.
2. By default, RoutineX connects using standard XAMPP credentials defined in [`config.py`](config.py):
   ```python
   DB_HOST = "localhost"
   DB_USER = "root"
   DB_PASSWORD = ""          # Default XAMPP root password is empty
   DB_NAME = "exam_routine"
   ```
   *(Only edit `DB_PASSWORD` in `config.py` if your local MySQL root account uses a custom password. You do **not** need to create the database manually—RoutineX creates `exam_routine` and all 17 tables automatically on launch!)*

### 3. Install Python Dependencies
```bash
python -m pip install -r requirements.txt
```

### 4. Launch RoutineX
```bash
python app.py
```

---

## Login Credentials & First-Time Registration

For security, RoutineX **does not ship with hardcoded default passwords**. Instead, the `accounts` table starts empty and users create their own password (minimum **6 characters**) using the **Register** toggle on the launch screen.

> **Important Order of Setup:**
> 1. First, register and log in as **Admin**, then run **Step 1: Import Data** (using the included `university_demo_csv` folder) so student and teacher records exist in MySQL.
> 2. Once CSV data is imported, **Teachers** and **Students** can register and log in using their imported IDs below.

### Ready-to-Use Demo Credentials (with `university_demo_csv/`)

| Role | How to Register (First Time) | User ID to Enter | Sample IDs from `university_demo_csv/` | Password |
| :--- | :--- | :--- | :--- | :--- |
| **Admin** | Select `Admin` → Switch to `Register` → Enter password twice → `Create account` | `admin` *(auto-filled; single admin account)* | `admin` | Any password `≥ 6` chars *(e.g., `admin123`)* |
| **Teacher** | *(After CSV import)* Select `Teacher` → Switch to `Register` → Enter Teacher Code & password | **Teacher Code** *(auto-generated name initials, case-insensitive)* | `KAK` *(Dr. Kawsar Al Kabir, CSE)*<br>`IBF` *(Prof. Ishrat Bin Fakir, CSE)*<br>`SSA` *(Mr. Sohan Syed Ahmed, CSE)* | Any password `≥ 6` chars *(e.g., `teacher123`)* |
| **Student** | *(After CSV import)* Select `Student` → Switch to `Register` → Enter 11-digit Student ID & password | **11-Digit University Student ID** | `20285103001` *(Farhan Bhuiyan, CSE Intake 61, Sec 1)*<br>`20285101001` *(Farhan Bepari, BBA Intake 61, Sec 1)* | Any password `≥ 6` chars *(e.g., `student123`)* |

> **Tip — Finding Any Teacher's Login Code:** Titles (`Dr.`, `Prof.`, `Mr.`, `Ms.`) are ignored when forming initials (e.g., *Dr. Kawsar Al Kabir* → `KAK`; *Ferdaush Bin Islam* → `FBI`; duplicates become `KAK2`, etc.). You can also view every teacher's exact code inside **Admin → 4. Assign Courses** or on exported Class/Exam PDFs.
>
> **Resetting a Forgotten Password (Local Dev):** Delete the corresponding row from the `accounts` table in phpMyAdmin (`DELETE FROM accounts WHERE role='admin';`) and register again from the UI.

---

## Step-by-Step Usage Guide

### A. Administrator Workflow (Top-Left `Menu` Drawer → Steps 1 to 6)

1. **`1. Import Data`**
   - Select the dataset folder (defaults to `university_demo_csv`), preview any of the 5 CSV tabs in the table, and click **Import CSVs**.
2. **`2. Semesters`**
   - Enter a semester name (e.g., `Fall 2026`), pick **Start Date** and **End Date** from the pop-up calendar, click **Add**, then select it and click **Set active**.
3. **`3. Time Settings`**
   - Configure **Class Routine** timings (default `08:15` start, `01:30` duration, `6` periods/day, `2` classes/week, `Sun–Thu`).
   - Optionally tick checkboxes to enable **Snacks Break**, **Lunch Break**, or up to **5 Prayer Breaks**.
   - Configure **Exam Routine** timings (default `09:00` start, `02:00` duration, `00:30` gap, `4` slots/day, `Sat–Thu`) and click **Save Settings**.
4. **`4. Assign Courses`**
   - Click **Auto-assign teachers** for instant major-matched, load-balanced faculty assignment across all sections, or manually assign/override specific `(Department, Intake, Section, Course)` entries. Use the search bar for instant filtering.
5. **`5. Class Routine`**
   - Click **Generate Class Routine** to run the 4-pass solver.
   - Filter by **Department → Intake → Section** to inspect the interactive color-coded timetable grid, then click **Download Section PDF** or **Download Dept PDF**.
6. **`6. Exam Routine`**
   - Pick the **First Exam Date** and click **Generate Exam Routine** to run conflict analysis, DSATUR scheduling (`≥ 1` day break), home exam room & seat allocation, and invigilator rotation.
   - Filter by **Department / Intake / Section** and click **Download Dept PDF**.

### B. Teacher Portal (`Menu` Drawer → 4 Pages)
- **My Courses:** View all assigned theory and lab sections in the active semester.
- **Class Routine:** View personal weekly teaching grid and click **Download PDF**.
- **Exam Routine:** View scheduled exam dates, slots, and rooms for taught sections.
- **Exam Duty:** View personal invigilation duty dates, times, buildings, and rooms, and click **Download Duty PDF**.

### C. Student Portal (`Menu` Drawer → 3 Pages)
- **Class Routine:** View personal weekly class timetable (with rooms, teacher codes, and breaks) and click **Download PDF**.
- **Exam Routine & Seat Plan:** View personal theory exam dates, 12-hour AM/PM times, assigned building-room, and exact **Seat Number**, and click **Download PDF**.
- **My Courses:** View enrolled theory and lab courses along with assigned instructors.

---

## CSV Input Format & Demo Dataset

RoutineX expects five UTF-8 CSV files inside the selected import folder (a complete university-scale dataset is provided in [`university_demo_csv/`](university_demo_csv)):

| File Name | Required Columns | Optional Columns & Allowed Values | Demo Dataset Volume |
| :--- | :--- | :--- | :--- |
| `students.csv` | `student_id, name, dept, section, intake` | — | `9,960` students (`249` sections, `7` depts) |
| `courses.csv` | `course_code, course_name, dept` | `course_type` (`theory` or `lab`; auto-inferred if omitted) | `206` courses (`184` theory, `22` lab) |
| `enrollments.csv` | `student_id, course_code` | — | `44,160` enrollments |
| `teachers.csv` | `name, dept, rank_type` | `major` *(subject prefix, e.g., `CSE`, `EEE`, `BBA`)*<br>Valid ranks: `Lecturer`, `Senior Lecturer`, `Assistant Professor`, `Associate Professor`, `Professor` | `274` teachers (`5` academic ranks) |
| `rooms.csv` | `building_no, room_no, capacity` | `room_type` (`classroom` or `lab`; defaults to `classroom`) | `120` rooms (`105` classrooms, `15` labs across `5` buildings) |

---

## System Architecture & Scheduling Algorithms

RoutineX separates presentation, business rules, pure scheduling solvers, and MySQL persistence into four clean layers across **17 normalized MySQL tables** (`departments`, `students`, `courses`, `enrollments`, `teachers`, `buildings`, `rooms`, `time_slots`, `exams`, `exam_rooms`, `seat_plan`, `invigilations`, `semesters`, `settings`, `teacher_courses`, `class_routine`, and `accounts`):

1. **Conflict Graph Builder (`conflict_checker.py`):** Loads theory-only enrollments (`theory_only=True`) and connects any two courses sharing at least one enrolled student.
2. **DSATUR Exam Scheduler (`scheduler.py`):** Iteratively schedules the course with the highest saturation degree into the earliest slot with sufficient room capacity while banning any date within `|d1 - d2| < 2` calendar days of an already-scheduled neighbor, followed by an independent `verify()` audit.
3. **Section-Aware Room & Seat Allocator (`allocate_rooms.py`):** Assigns each `(dept, intake, section)` a consistent **home exam room** across exam days and generates sequential seat numbers.
4. **Rank-Balanced Invigilator Rotator (`assign_teachers.py`):** Assigns `max(2, ceil(students / 30))` invigilators per room using a fair round-robin cycle (`Lecturers` first, senior ranks capped at `≤ 1` per room) with zero same-slot double-booking.
5. **4-Pass Class Routine Solver (`class_scheduler.py`):**
   - *Pass 0:* Places 2-period consecutive lab courses in `room_type='lab'`.
   - *Pass 1:* Places theory courses in contiguous daily blocks reusing the section's same-day classroom.
   - *Passes 2–3:* Places remaining classes adjacently without clashes, verified by `verify()` prior to DB commit.

*(Optional CLI Pipeline: You can also run the backend exam pipeline directly from the terminal via `python run_all.py`.)*

---

## Project Structure

```text
routineX/
├── app.py                  # Main application entry point (App, LoginFrame, ErrorFrame, Seg)
├── ui_kit.py               # Light/Dark theme, Dashboard drawer, DataTable, TimetableGrid, SmoothScroll
├── fonts.py                # Bundled DM Sans TrueType font registration
├── screens_admin.py        # AdminFrame (6-step workflow, background worker queue & PDF triggers)
├── screens_teacher.py      # TeacherFrame (My Courses, Class Routine, Exam Routine, Exam Duty)
├── screens_student.py      # StudentFrame (Class Routine, Exam Routine & Seat Plan, My Courses)
├── config.py               # MySQL host, user, password & database name settings
├── db.py                   # Centralized MySQL connection factory
├── schema.sql              # Core MySQL database & master/exam relational schema (utf8mb4)
├── run_all.py              # Automatic schema initializer & CLI pipeline runner
├── auth.py                 # Role registration & salted PBKDF2-HMAC-SHA256 login verification
├── import_csv.py           # 5-CSV pre-validator, transactional loader & teacher code generator
├── academic.py             # Semesters, bell/break settings, major-aware assignments & timetable queries
├── queries.py              # KPI counters & user-scoped portal queries
├── textfmt.py              # 12-hour AM/PM time formatting & subject/code helpers
├── conflict_checker.py     # Theory-only enrollment loader & course conflict graph builder
├── scheduler.py            # DSATUR exam scheduler (MIN_DAY_DIFF = 2) & independent verifier
├── allocate_rooms.py       # Section-aware home exam room & seat plan allocator
├── assign_teachers.py      # Fair round-robin invigilator rotation (<= 1 senior faculty/room)
├── class_scheduler.py      # 4-pass class routine solver (2-period labs + same-day classrooms)
├── pdf_export.py           # BUBT-style A4 Class & Exam Routine PDF generator (fpdf2)
├── requirements.txt        # Python package dependencies
├── fonts/                  # DMSans-Regular.ttf, DMSans-SemiBold.ttf, DMSans-Bold.ttf
└── university_demo_csv/    # Full university-scale sample CSV dataset (5 files)
```

---

## Verified Benchmark Results

Tested on the included `university_demo_csv/` dataset (`9,960` students, `249` sections, `206` courses, `274` teachers, `120` rooms, `44,160` enrollments):

- **Class Routine Placement:** `2,208 / 2,208` weekly periods placed (**100%**, `0` unplaced), including `108` two-period consecutive lab sessions.
- **Schedule Compactness:** **0** internal idle gaps inside any section's daily schedule; **99.9%** same-day classroom consistency (`1,136 / 1,137` section-days stay in a single classroom all day).
- **Exam Routine & Gap Compliance:** `184 / 184` theory courses scheduled (`0` lab courses included) with **0** same-day or consecutive-day student clashes.
- **Home Exam Rooms & Invigilation:** `249 / 249` (**100%**) sections kept a single home exam room across all exams; invigilation duties balanced evenly at **7–8 rooms per teacher**.

---

## Development Team & Supervision

Developed for **CSE 400: Software Development Project II** at the **Department of Computer Science and Engineering, Bangladesh University of Business and Technology (BUBT)**.

| Name | Student ID | Intake & Section |
| :--- | :---: | :---: |
| **M. Sadik Sayef Rumon** | `20255103312` | Intake 55 (Sec: 06) |
| **Ferdaush Bin Islam** | `20255103298` | Intake 55 (Sec: 06) |
| **Shoyaib Hossain** | `20255103317` | Intake 55 (Sec: 06) |
| **MD. Jahangir Alam** | `20255103295` | Intake 55 (Sec: 06) |
| **Tasnim Hasan Seyam** | `20255103300` | Intake 55 (Sec: 06) |

**Supervised By:**  
**Sondip Poul Singha**  
Assistant Professor, Department of CSE, BUBT
