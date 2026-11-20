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
