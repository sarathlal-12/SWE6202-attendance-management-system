# Security note (SCRUM-18: keep student data safe)

How the Attendance Management System protects student information.

## Passwords are never stored in a readable form
- Django stores only a salted PBKDF2-SHA256 hash of each password (it starts with `pbkdf2_sha256$`).
  Nobody, not even an administrator, can read a password back.
- New passwords must pass Django's four password checks (length, common words, all numbers,
  too close to the username).
- There is no email password reset. An administrator sets a new password on the Users page.
- Test: `accounts.tests_security.SecurityTests.test_passwords_are_hashed`.

## Secret settings stay out of the shared project files
- The secret key and database password are read from `.env`, which Git ignores.
  `.env.example` shows the names with dummy values only.
- If `DJANGO_DEBUG=0` and no real `DJANGO_SECRET_KEY` is set, the system refuses to start.
- Never paste `.env`, passwords or tokens into chat apps or AI tools.

## Only a secure connection when the system goes live
Put these in the live server's `.env`:

```
DJANGO_DEBUG=0
DJANGO_HTTPS=1
DJANGO_SECRET_KEY=<a long random value>
DJANGO_ALLOWED_HOSTS=<the real site name>
```

`DJANGO_HTTPS=1` sends every http request to https, marks the login and form cookies as
https-only, and tells browsers to use https for a year (HSTS). Check with:

```
python manage.py check --deploy
```

## Students never see other students' records
- Every page needs a login (`LoginRequiredMiddleware`).
- Each page checks the role: students get "403 Forbidden" on the attendance sheet,
  corrections, reports and staff pages.
- A lecturer only sees their own classes; a course manager their course; a coordinator
  their division. Someone else's class shows "not found".
- Notifications are only ever shown to the user they belong to.
- Tests: `accounts.tests_security`.

## Also on
- Cookies cannot be read by page scripts (`HttpOnly`), forms carry a CSRF token,
  pages cannot be framed by other sites, and logging out is a POST.

`check --deploy` still shows one warning (W021, HSTS preload). That is on purpose:
preloading is only for a real public domain and is hard to undo.
