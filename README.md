# SWE6202 Attendance Management System

Group 4 web application for the University of Greater Manchester Academic Centre RAK, built with Django using Scrum.

- Backlog and sprints: Jira project **SCRUM** at `sarathlal.atlassian.net`
- Stack: Python 3.11+, Django 5.2, MySQL 8 (through PyMySQL)

## Set it up on your laptop (Windows)

Do steps 1 and 2 once. After that, step 4 is all you need each day.

### 1. Install MySQL 8

1. Download **MySQL Installer for Windows** from https://dev.mysql.com/downloads/installer/ (the bigger "offline" file; you can skip the Oracle login with "No thanks, just start my download").
2. Choose **Server only** (or Custom → MySQL Server 8.x plus MySQL Shell).
3. Keep the defaults: port **3306**, "Use Strong Password Encryption", run as a Windows Service that starts automatically.
4. Set a **root password** and write it down.

### 2. Create the database and its user

Open **MySQL 8.x Command Line Client** from the Start menu, type your root password, then paste this. Change `your-password` to a password of your own:

```sql
CREATE DATABASE attendance_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'attendance_user'@'localhost' IDENTIFIED BY 'your-password';
GRANT ALL PRIVILEGES ON attendance_db.* TO 'attendance_user'@'localhost';
-- Django's tests create and delete a separate test database:
GRANT ALL PRIVILEGES ON test_attendance_db.* TO 'attendance_user'@'localhost';
FLUSH PRIVILEGES;
```

Type `exit` to leave.

### 3. Get the project running

In **Command Prompt**, from the project folder:

```bat
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
copy .env.example .env
```

Open `.env` in VS Code and set:

- `DB_PASSWORD` to the password you chose in step 2
- `DJANGO_SECRET_KEY` to the output of `python -c "import secrets; print(secrets.token_urlsafe(50))"`

Then create the tables and your admin account:

```bat
python manage.py migrate
python manage.py createsuperuser
```

### 4. Run it

```bat
.venv\Scripts\activate.bat
python manage.py runserver
```

Open http://127.0.0.1:8000/ for the site and http://127.0.0.1:8000/admin/ for the admin panel. Log in with the superuser you created (it gets the Administrator role).

### Try the academic structure (SCRUM-14)

1. Sign in at `/admin/` with your local Administrator account. If you do not have one yet, run `python manage.py createsuperuser`.
2. Open `/academics/` or choose **Academics** in the menu.
3. Add a division named `BCS`, then add a course named `BSc Software Engineering` with code `SWE` under that division.
4. Add `Agile Programming` with code `SWE6202` to course `SWE` at level `6`. Search for `SWE6202` to check that the module appears.
5. Try **Edit** and **Remove** with a spare division and course. Remove the course first, since a division cannot be removed while it still has courses.

These records are example data. Enter them in your local database when testing the page.

### Try the class timetable (SCRUM-15)

1. Log in as an Administrator and choose **Timetable** in the menu (`/academics/timetable/`).
2. Under **Rooms**, click **Add room** and add `B-204` and `Lab 3`.
3. In **Users**, make sure there is a staff member whose level is **Lecturer**. Only Lecturer-level staff can teach a class.
4. Click **Add class**: pick module `SWE6202`, a date, 09:00 to 11:00, room `B-204` and the lecturer. Set **Repeat weekly for** to `12` to add the same class for 12 weeks in one go.
5. Try adding another class in `B-204` at 10:00 on the same day. It is refused with "Room B-204 is already booked". The same happens if the lecturer is already teaching then. Back-to-back classes (09:00–11:00, then 11:00–13:00) are fine.
6. Use **Edit** and **Remove** on a class. A room that still has classes cannot be removed.

Teammates: other apps can use the timetable through `academics.models.ClassSession` (fields `module`, `date`, `start_time`, `end_time`, `room`, `lecturer`), for example to take attendance for one class.

### Try the staff area (SCRUM-24)

1. As an Administrator, use **Users** to create a Lecturer, a Course Manager assigned to a course, and an Academic Coordinator assigned to a division. Use **Academics** to set up their course, division and modules.
2. In **Timetable**, assign the Lecturer to a class. In **Enrolments**, enrol a student on the class's module.
3. Sign in as the Lecturer, open **My Classes**, and choose **View students** next to the class. The list is based on module enrolments and the students' current course. A link to another lecturer's class returns 404.
4. Sign in as the Course Manager and open **My Area** to see all modules in the assigned course and their lecturers. Sign in as the Academic Coordinator and open **My Area** to see the courses, managers, modules and lecturers in the assigned division.

No new database migration is required for this feature.

### Try taking attendance (SCRUM-16)

1. Run `python manage.py migrate` (new attendance table and student ID column).
2. As an Administrator, set a 7-digit **Student ID** for a student in **Users → Edit**, enrol the student on a module, and add a class for that module today or earlier.
3. Log in as the class's Lecturer and choose **Take Attendance**. It opens on today; use **Date** to pick another day.
4. Mark every student Present, Absent or Late, add a remark if needed, and save. Late counts as attended. If someone is not marked, nothing is saved.
5. Open the same class again: the saved marks are shown, and saving again changes them instead of adding a second set.
6. A class that has not started yet can be seen but not marked. Another lecturer's class returns 404.

Teammates: marks are in `attendance.models.AttendanceRecord` (fields `session`, `student`, `status`, `remark`).

### Try attendance reports (SCRUM-25)

1. Mark attendance for a few classes first (see SCRUM-16 above).
2. Choose **Reports** in the menu (`/reports/`). Administrators and every staff level have it; students get 403.
3. Pick a module, a date range, a class or a student, or leave them empty for everything, then click **Show report**.
4. Each row shows a student on a module: classes, Present, Late, Absent and attendance %. Late counts as attended. Rows below 80% are yellow and listed first. The cards on top show the total %, classes, absences and late arrivals.
5. Each level only sees its own area: a lecturer their own classes, a course manager their course, a coordinator their division, an administrator everything. A module, class or student from outside the area is refused.

Teammates: exports (SCRUM-20) and charts (SCRUM-22) can reuse `reports.views.report_sessions(user)` and `reports.views.report_rows(records)`.

### Try attendance corrections (SCRUM-17)

1. Run `python manage.py migrate` (new history table).
2. As a lecturer, mark a class (see SCRUM-16). Open it again, change a mark and click **Save attendance** without a reason: nothing is saved. Fill in **Reason for changes** and save again. The change shows under **Changes to this class**.
3. As an administrator, choose **Corrections** in the menu (`/attendance/changes/`) to see every change: who, when, old → new and the reason. Click **Correct a mark**, search for a student or module and click **Correct**. A reason is always required.
4. Marks can't be changed in the Django admin any more, so every change has a reason and a history entry.

Teammates: to change a saved mark in code, call `record.correct(status=..., remark=..., reason=..., user=...)` inside `transaction.atomic()`. It saves the mark and adds an `attendance.models.AttendanceChange` (fields `record`, `changed_by`, `changed_at`, `old_status`, `new_status`, `old_remark`, `new_remark`, `reason`).

### Try "I'm Present" check-in (SCRUM-82)

1. Run `python manage.py migrate` (new check-in table).
2. As an administrator, add a class for **today** that has already started and hasn't ended yet, and enrol a student on its module.
3. Log in as the student (a phone works best) and choose **Check In** in the menu. Press **I'm Present**. The page shows "Waiting for your lecturer…" and checks for the answer every few seconds.
4. In another browser (or a private window), log in as the class's lecturer and open **Take Attendance** for that class. The **Pending requests** panel shows the request with a counter. It refreshes every 5 seconds, and a pop-up appears for each new request, without reloading the page.
5. **Approve** marks the student Present (the sheet ticks Present straight away). **Decline** leaves them unmarked, and they can't ask again for that class. The lecturer can still change any mark by hand on the sheet.
6. The button only shows during a running class the student is enrolled on. Classes that haven't started, have ended or were cancelled have no button.

Teammates: requests are in `attendance.models.CheckIn` (fields `session`, `student`, `status`, `requested_at`, `decided_at`, `decided_by`). Approving a student who was already marked by hand goes through `record.correct(...)`, so it appears in the corrections history.

### If something goes wrong

| Error | Fix |
|---|---|
| `Can't connect to MySQL server on 'localhost'` | MySQL isn't running. Open **Services**, find **MySQL80**, click Start. |
| `Access denied for user 'attendance_user'` | The password in `.env` doesn't match step 2. |
| `Unknown database 'attendance_db'` | Step 2 wasn't run. |
| `No module named 'pymysql'` / `'dotenv'` | The virtual environment isn't active. Run `.venv\Scripts\activate.bat`. |

## Run the tests

```bat
python manage.py test
```

GitHub runs the same tests against a real MySQL database on every pull request (see `.github/workflows/ci.yml`). A pull request with failing tests must not be merged.

## How the project is organised

| Path | What it is |
|---|---|
| `manage.py` | Command-line tool for running the server, migrations and tests |
| `config/settings.py` | Project settings: installed apps, MySQL database, time zone, custom user model |
| `config/__init__.py` | Lets Django use PyMySQL as its MySQL driver |
| `config/urls.py` | Top-level URL routes |
| `.env.example` | Template for your own `.env` file (passwords and secret key; never committed) |
| `accounts/` | App for users and roles |
| `accounts/models.py` | `User`: Django's user plus a `role` (Administrator, Staff, Student) and, for staff, a `staff_level` (Academic Coordinator, Course Manager, Lecturer) |
| `accounts/admin.py` | Shows users, roles and staff levels in the admin panel |
| `accounts/tests.py` | Automated tests for the setup and the user model |
| `templates/` | HTML pages shared across the site (`base.html` is the layout every page extends) |
| `templates/partials/` | Ready-made table, form, button and message pieces (see below) |
| `static/css/theme.css` | University colours and styles, kept as CSS variables |
| `core/` | Small app for site-wide helpers, e.g. the `bootstrap` form filter used by the form partial |
| `requirements.txt` | Exact package versions, so everyone installs the same thing |

### Where new work goes

Each story owner adds their own models, migrations and tests in the app for their story. Create the app the first time it's needed, for example `python manage.py startapp academics`, then add it to `INSTALLED_APPS` in `config/settings.py`.

| App | What belongs in it | Stories |
|---|---|---|
| `accounts` | Users, roles, login | SCRUM-12, SCRUM-13 |
| `academics` | Divisions, courses, modules, enrolments, classes (timetable) | SCRUM-14, SCRUM-23, SCRUM-15, SCRUM-24, SCRUM-83 |
| `attendance` | Attendance records, corrections, "I'm Present" check-ins | SCRUM-16, SCRUM-17, SCRUM-82, SCRUM-19 |
| `reports` | Reports, Excel and PDF exports, charts | SCRUM-25, SCRUM-20, SCRUM-22 |
| `notifications` | Alerts, cancellation notices, email designs | SCRUM-21, SCRUM-26, SCRUM-84 |

If you change a model, run `python manage.py makemigrations` and commit the new migration file together with your change.

## Page layout and reusable parts (SCRUM-81)

Every page extends `templates/base.html`. It already gives you the top menu (it changes by role), the university name, the colours, the footer and messages. It also loads Bootstrap 5.3, Chart.js 4 and HTMX 1.9 once for the whole site, so **don't add them again in your page**.

### A new page

```django
{% extends "base.html" %}

{% block title %}My Classes{% endblock %}

{% block content %}
  <h1>My Classes</h1>
  ...
{% endblock %}
```

Optional blocks: `extra_css` (extra `<link>` or `<style>` for one page) and `extra_js` (your page's `<script>`, which runs after Bootstrap, Chart.js and HTMX have loaded).

If your story builds a page that's in the menu (Timetable, Users, Reports, My Classes, Take Attendance, My Attendance, Check In, Login), change its `href="#"` in `base.html` to `{% url 'your-url-name' %}`.

### Messages

Nothing to add in the template. In your view:

```python
from django.contrib import messages
messages.success(request, 'Attendance saved.')   # green
messages.warning(request, 'Class starts in 5 minutes.')  # yellow
messages.error(request, 'You are not enrolled on this module.')  # red
```

### Table

Scrolls sideways inside its own box on phones, so the page never does.

```python
# view
headers = ['Student', 'Module', 'Status']
rows = [[s.name, s.module, s.status] for s in records]
```

```django
{% include "partials/table.html" with headers=headers rows=rows empty_text="No records yet." %}
```

### Form

Draws any Django form with labels, help text, red errors, the CSRF token and a submit button.

```django
{% include "partials/form.html" with form=form submit_text="Save module" cancel_href="/modules/" %}
```

Other options: `action="/some/url/"`, and `method="get"` for search or filter forms. To style a single field yourself, use `{% load ui %}` and `{{ form.email|bootstrap }}`.

### Button

```django
{% include "partials/button.html" with text="Save" type="submit" only %}
{% include "partials/button.html" with text="Check In" href="/check-in/" style="accent" size="lg" only %}
```

Styles: `primary` (navy, default), `accent` (gold), `outline-primary`, `secondary`, `danger`, `success`. Adding `only` at the end stops variables from your page leaking into the button.

### Colours

Use the CSS variables in `static/css/theme.css` instead of typing colour codes: `var(--uni-navy)` `#1F2A44`, `var(--uni-gold)` `#C9A227`, `var(--uni-white)`, `var(--uni-light)`. Bootstrap's `primary` classes (`btn-primary`, `text-primary`, `bg-primary`) are already navy.

### Charts and HTMX

```django
{% block content %}<canvas id="attendance-chart"></canvas>{% endblock %}
{% block extra_js %}
<script>
  new Chart(document.getElementById('attendance-chart'), {
    type: 'bar',
    data: { labels: ['Mon', 'Tue'], datasets: [{ label: 'Present', data: [24, 19], backgroundColor: '#1F2A44' }] },
  });
</script>
{% endblock %}
```

HTMX works on any element, e.g. `<button hx-post="/check-in/" hx-target="#status">Check In</button>`. The CSRF token is already sent with every HTMX request.

## How we work

1. Pick up a Jira item and move it to **In Progress**.
2. Get the latest code and make a branch named after it: `git checkout main`, `git pull`, `git checkout -b SCRUM-12-login`
3. Commit with the Jira key in the message: `git commit -m "SCRUM-12 add login page"`
4. Push and open a pull request. **Someone else reviews it before it's merged.**
5. Move the Jira card to **Done** once it's merged, then tell the next person in the group chat.

### Definition of Done

- Acceptance criteria in the Jira item are met
- Automated tests are written and pass locally and in CI
- Code reviewed by another team member through a pull request
- Merged to `main`

### Automatic absence emails, simulated (SCRUM-85)

Nothing is emailed. When a mark is saved, the system checks each student's record in that module:

- **Absent 2 days in a row:** absent from every class on 2 class days in a row. The student gets the "2 days absent" email.
- **Absent for more than 4 weeks:** the same absence run covers more than 28 days. The student gets the "4 weeks absent" email as well.

Each email is built from the SCRUM-84 designs and stored once per absence run. A Present or Late mark ends the run. Administrators read them in the **Email outbox** (link on the administrator home page, or `/notifications/outbox/`). After pulling this change, run `python manage.py migrate`.

### Export module attendance to Excel and PDF (SCRUM-20)

Open Reports, choose a module, then select **Excel** or **PDF**. Both downloads use the same class-list template. The PDF is the print version of the Excel workbook. If there are more than 13 classes or 28 students, the export continues on additional sheets and PDF pages.

Install the Python dependencies with `pip install -r requirements.txt`. Both downloads are generated by Django using the same populated template.

P = present, L = late, A = absent, and a dash means the class is unmarked. Present and late count towards attendance. Unmarked and cancelled classes are excluded from percentages.

### System settings (SCRUM-27)

Administrators open **Settings** in the menu to change:

- **Low-attendance limit** (default 75%). Alerts, Reports, Charts and My Attendance all use it, so a student below it is flagged everywhere in the same way.
- **Semester start and end dates** (optional). When set, Reports open on the current semester, and Charts, My Attendance and alerts count only classes in it. A date chosen on the Reports page always wins. Leave both empty to count every class.

Changes apply straight away. After pulling this change, run `python manage.py migrate`.

### New look and demo data (SCRUM-103)

The whole site uses one shared layout and one style file, so every page, including pages built in earlier stories, has the same look:

- `templates/base.html`: top bar (University logo, notifications bell, your name, Log out) and a sidebar menu for each role. On phones the sidebar becomes a slide-out menu.
- `static/css/theme.css`: colours, cards, tables, forms and buttons. Change a style here and it changes everywhere.
- `templates/partials/stat.html`, `at_risk.html`, `today_classes.html`: dashboard pieces used by the home pages.

The stylesheet link carries a version stamp (`{% versioned_static 'css/theme.css' %}`), so after `git pull` your browser loads the new look straight away. No hard refresh is needed.

**Demo data.** To see the same pages as everyone else, fill your local database with made-up demo data:

```powershell
python manage.py seed_demo --password <choose a password>
```

or set `DEMO_PASSWORD=<choose a password>` in your `.env` and run `python manage.py seed_demo`. It only runs while developing (`DJANGO_DEBUG=1`), is safe to run again, and creates `demo_admin`, `demo_coordinator`, `demo_manager`, `demo_lecturer`, `demo_lecturer2` and `demo_student1` to `demo_student8`, with DEMO modules and classes. Every name and student ID is made up.
