RoutineX: An Automated Class and Exam Routine Scheduling System
===============================================================

Automated Full Class Routine and Exam Routine scheduling system for universities.

Setup & Run
-----------
1. Start MySQL in XAMPP Control Panel.
2. Install dependencies (once):
       python -m pip install -r requirements.txt
3. Run the application:
       python app.py

If your MySQL has a password, set DB_PASSWORD in config.py.

Admin Workflow (Menu -> top left)
---------------------------------
  1. Import Data:    Choose a CSV folder containing students, courses, enrollments,
                     teachers, and rooms. The university_demo_csv folder contains only
                     course and room samples; personal records are excluded.
  2. Semesters:      Create and activate the current semester.
  3. Time Settings:  Configure class times/days, exam times/days (Sat-Thu or all 7 days;
                     every section gets at least a 1-day break between exams), and
                     optional breaks (Snacks, Lunch, Prayer).
  4. Assign Courses: Auto-assign teachers by major or assign manually per
                     Course + Intake + Section.
  5. Class Routine:  Generate the weekly class routine, preview by Department + Intake +
                     Section, download a Section PDF, or download a Department PDF.
  6. Exam Routine:   Select first exam date, generate exam schedule + room seat plan +
                     invigilator duties, filter by Department / Intake / Section, and
                     download a Department (or Intake/Section) Exam PDF.

Other Roles
-----------
- Teachers: Register once with Teacher ID (name initials, e.g. FBI) and password.
  View My Courses, Class Routine (PDF), Exam Routine, and Exam Duty (PDF).
- Students: Register once with Student ID and password.
  View Class Routine (PDF), Exam Routine (PDF), and My Courses.

Architecture & Algorithms (Project Overview)
--------------------------------------------
1. Data & Auth Layer:
   - schema.sql, db.py, config.py, import_csv.py, auth.py, academic.py, queries.py
   - Relational MySQL database with CSV pre-validation and salted PBKDF2 password hashing.
2. Scheduling Algorithms:
   - conflict_checker.py : Builds the course conflict graph (edge if courses share a student).
   - scheduler.py        : DSATUR graph coloring with a minimum 1-day break between exams
                           per student/section (MIN_DAY_DIFF = 2 calendar days).
   - allocate_rooms.py   : Best-fit room allocation (prefers single room, then same building)
                           and sequential seat numbering.
   - assign_teachers.py  : Fair round-robin invigilator rotation (max 1 senior per room,
                           balanced duty counts across all teachers).
   - class_scheduler.py  : Backtracking constraint solver placing compact, gap-free daily
                           class blocks with zero student, teacher, or room clashes.
3. UI & Reporting:
   - app.py, ui_kit.py, screens_admin.py, screens_teacher.py, screens_student.py, pdf_export.py
   - CustomTkinter desktop UI (light/dark mode, DM Sans font) and fpdf2 PDF export.
