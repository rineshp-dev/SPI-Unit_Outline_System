# SPI Unit Outline Management System — Documentation

How the code works, folder by folder.

Written for someone already working on the project who needs to find out
what a particular part does. It assumes you know a little Python but
nothing about this codebase.

> **Setting up your computer, and fixing things that won't start, are in
> [README.md](README.md)** — install steps, the `.env` file, the Gmail
> App Password, and a troubleshooting table for the common errors.

---

## Contents

**[1. How the project is organised](#1-how-the-project-is-organised)**
  - [1.1 The folder tree](#11-the-folder-tree)
  - [1.2 Why it is split this way](#12-why-it-is-split-this-way)
  - [1.3 Words used in this document](#13-words-used-in-this-document)

**[2. The two root files](#2-the-two-root-files)**
  - [2.1 SPIStaffOutlineSystem.py](#21-spistaffoutlinesystempy)
  - [2.2 frontend_server.py](#22-frontend_serverpy)

**[3. auth/ — signing in](#3-auth--signing-in)** — Microsoft sign-in, sessions, roles

**[4. email_approval/ — approval emails](#4-email_approval--approval-emails)** — the Request a Change workflow

**[5. dashboard/ — the course list](#5-dashboard--the-course-list)** — course CRUD, role checks, ZIP export

**[6. editing/ — unit outlines](#6-editing--unit-outlines)** — loading and saving outline content

**[7. shared/ — the database layer](#7-shared--the-database-layer)** — every database read and write

**[8. frontend/ — what the user sees](#8-frontend--what-the-user-sees)** — the HTML, CSS and JavaScript

**[9. The database tables](#9-the-database-tables)**

**[10. What is not finished yet](#10-what-is-not-finished-yet)**

---

# 1. How the project is organised

## 1.1 The folder tree

```
COM134_Proj/
├── SPIStaffOutlineSystem.py   <- run this one
├── frontend_server.py          (serves the web pages)
├── auth/                       <- sign-in
│   ├── __init__.py
│   ├── login.py
│   └── server.py                (auth_bp)
├── email_approval/             <- approval emails
│   ├── __init__.py
│   ├── app.py                   (email_bp)
│   └── email_service.py
├── dashboard/                  <- the course list
│   ├── __init__.py
│   └── dashboard.py             (dashboard_bp)
├── editing/                    <- unit outlines
│   ├── __init__.py
│   ├── editing.py
│   ├── routes.py                (editing_bp)
│   └── CreateNewDoc.py
├── shared/                     <- used by everyone
│   ├── __init__.py
│   └── retrieve_database.py
├── frontend/                   <- static files, not Python
│   ├── index_1.html
│   ├── script.js
│   └── styles.css
├── SPI Unit Outline Systems.sql
├── requirements.txt
├── .env                        (your passwords — not in Git)
└── .env.example                (the template — is in Git)
```

## 1.2 Why it is split this way

Each folder belongs to one group in the team, so two people working on
different features are not editing the same file.

There is still only **one** running program. `SPIStaffOutlineSystem.py`
collects all the pieces together at startup. No other file starts a
server of its own.

Each folder has an empty `__init__.py`. That file is what makes Python
treat the folder as something you can import from, which is how
`from auth.login import UserRole` works. Don't delete them.

Because imports are written the long way (`from shared.retrieve_database
import ...`), **you must run the app from inside the project folder**.
Running it from somewhere else gives you `ModuleNotFoundError`.

## 1.3 Words used in this document

Four terms come up repeatedly.

**Route** — a web address the app answers, paired with the code that
answers it. `/dashboard/api/courses` is a route. When your browser asks
for that address, Flask runs the matching function.

**Blueprint** — a group of related routes kept in one file. Each folder
above defines one, named `auth_bp`, `email_bp`, `dashboard_bp` and
`editing_bp`. `SPIStaffOutlineSystem.py` registers all four at startup.
This is what lets each group own their own file instead of everyone
editing one enormous one.

**Frontend and backend** — the frontend is what runs in your browser
(HTML, CSS, JavaScript). The backend is the Python running on the
server. They only ever talk by sending messages over HTTP; they never
share variables.

**JSON** — a text format both Python and JavaScript understand, used for
every message between them. It looks like
`{"code": "ICT101", "name": "Introduction to Computing"}`.

---

# 2. The two root files

These sit at the top level because they don't belong to any one group.

## 2.1 SPIStaffOutlineSystem.py

**The file you run.** It does four things and then stops:

1. Calls `load_dotenv()` to read `.env` into memory. This happens at the
   very top of the file, before anything else is imported, because other
   files read those values as soon as they load.
2. Creates the Flask application in `create_app()`.
3. Sets the mail settings — server, port, and your username and password
   from `.env`.
4. Registers the four blueprints, then starts the server.

It is the only file with `app.run()` in it.

One detail worth knowing: it strips spaces out of `MAIL_PASSWORD`.
Google displays App Passwords in four groups, and copying one brings the
spaces along, which makes Gmail reject the login with an error that
looks exactly like a wrong password. Stripping them means either form
works.

## 2.2 frontend_server.py

Sends the browser the actual web pages — `index_1.html`, `script.js`,
`styles.css`.

It exists so that the pages and the API come from the **same address**
(`127.0.0.1:5000`). That matters because the browser only sends your
sign-in cookie back to the address it came from. If the pages were
opened as files, or served from a different port, you would appear
signed out on every request.

It is registered last, because its `/<path:filename>` route matches
almost anything and would otherwise swallow requests meant for the other
blueprints.

---

# 3. auth/ — signing in

Identity comes from Microsoft (Azure AD). The app has no password of its
own and no user table.

There are **four roles**:

| Role | Can do |
|---|---|
| `admin` | Manage courses and access requests; edit any outline |
| `academic_dean` | View all outlines; approve or reject change requests |
| `unit_coord` | Edit assigned outlines; request changes |
| `basic` | View and download approved outlines only |

### login.py

Understands Microsoft sign-in but knows nothing about the web. It never
reads a request or sets a cookie — that's `server.py`'s job. Keeping
them apart means the sign-in logic can be tested without a browser.

| Class | What it does |
|---|---|
| `MicrosoftAuthHandler` | Builds the Microsoft sign-in URL and swaps the returned code for a token |
| `TokenValidator` | Checks the token has not expired and was issued for this app |
| `UserLogin` | Puts those together and returns the user's name, email and role |
| `SessionManager` | Remembers who is signed in, in a plain Python dictionary |
| `UserRole` | Reads a role out of an already-signed-in user |
| `UserSignOut` | Clears a session |
| `LoginStateStore` | Holds a one-use random value that proves a sign-in came from this app |

> `SessionManager` keeps sessions in memory, so **everyone is signed out
> when the app restarts**. That is fine for development. A real
> deployment would store them in the database instead.

### server.py

The routes.

| Route | What it does |
|---|---|
| `GET /login` | Sends you to Microsoft |
| `GET /auth/callback` | Where Microsoft sends you back; creates your session |
| `GET /logout` | Ends your session |
| `GET /api/session` | Tells the frontend who is signed in |
| `GET /whoami` | Same thing, for checking by hand |
| `GET /api/dev-mode` | Tells the frontend whether to show the dev buttons |
| `GET /dev-login/<role>` | **Development only** — signs you in with no password |

`/dev-login/<role>` returns an error unless `DEV_MODE` is set. It
creates a real session exactly the way Microsoft sign-in does, so
everything downstream behaves identically.

**Still unfinished:** the `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET` and
`AZURE_TENANT_ID` values are placeholders. Real Microsoft sign-in does
not work until whoever owns the Azure registration fills them in. Also
confirm the Azure roles are named exactly `admin`, `academic_dean`,
`unit_coord` and `basic` — the frontend compares those strings letter for letter.

---

# 4. email_approval/ — approval emails

Used when someone needs a change they are not allowed to make
themselves. A Unit Coordinator cannot change assessment weightings, for
example, so they request it and a Course Coordinator approves by email.

### How it works from end to end

1. The user fills in the **Request a Change** form and submits.
2. `POST /api/change-requests` saves an approval record in the
   `approvals` table with a random `token` — a long unguessable string.
3. An email goes to the approver containing two links, each with that
   token in it.
4. The approver clicks **Approve** or **Reject**. That opens a
   confirmation page, and pressing the button on it sends a `POST`
   that updates the record.
5. Meanwhile the app checks `GET /api/change-requests/<token>` now and
   then, and the screen updates when the answer arrives.

The token is what connects the email back to the right request. It is
also the only thing protecting those links, which is why it is a random
UUID and not a number like `1`, `2`, `3`.

Note the order: **the database record is written before the email is
sent**, because the email needs the token. So if the database is not
working, no email is even attempted.

### app.py

| Route | What it does |
|---|---|
| `POST /api/change-requests` | Creates the request and sends the email |
| `GET /api/change-requests/<token>` | Reports whether it was approved yet |
| `GET /approve/<token>` | Shows a confirm button. Changes nothing |
| `POST /approve/<token>` | Records the approval |
| `GET /reject/<token>` | Shows the reason form. Changes nothing |
| `POST /reject/<token>` | Records the rejection and its reason |
| `GET /logs` | Every email the app has tried to send |
| `GET`/`POST /test-create` | A small form for sending a test email by hand |

The approve and reject links are deliberately split into a `GET` that
only shows a page and a `POST` that makes the change. Mail providers and
security scanners **fetch links inside emails** without anyone clicking
them, to check for malware — and a scanner opening a link that approved
on sight would silently approve a change nobody read. HTTP's rule is
that `GET` must be safe to repeat with no side effect, so a prefetch now
only ever sees the confirmation page.

Every value these pages print is HTML-escaped, including the rejection
reason. Without that, a reason containing `<script>` would be stored in
the database and then run in the browser of everyone who later opened
`/logs`.

### email_service.py

Builds the HTML email and sends it.

If sending fails it raises `EmailSendError`, and the route passes the
real reason back to the screen. This matters more than it sounds: an
earlier version caught every error, printed it to the terminal, and
carried on as though nothing had happened — so a failed email looked
exactly like a successful one. The request was created, the user was
told it was submitted, and no email ever arrived.

Anything the user typed is HTML-escaped before it goes in the email, so
a change description containing `<` or `&` can't break the message.

The Approve and Reject links use `APP_BASE_URL` from `.env`, falling
back to `http://127.0.0.1:5000`. Set it once this is hosted somewhere,
or the links will only work on the machine running the server.

---

# 5. dashboard/ — the course list

The screen you see after signing in. Courses come from the `courses`
table in MySQL.

| Route | Who can use it | What it does |
|---|---|---|
| `GET /dashboard/api/courses` | anyone signed in | Lists courses |
| `POST /dashboard/api/courses` | admin only | Adds a course |
| `PUT /dashboard/api/courses/<id>` | admin only | Edits a course |
| `DELETE /dashboard/api/courses/<id>` | admin only | Deletes a course |
| `GET /dashboard/api/courses/export` | anyone signed in | Downloads all courses as a ZIP |

**What you see depends on your role.** An admin gets every course.
Everyone else gets only the courses listed for their email address in
`staff_course_access`. So if a coordinator sees an empty dashboard, the
usual cause is a missing row in that table, not a bug.

**Roles are checked on the server, not just in the browser.** The
frontend hides the Add, Edit and Delete buttons for non-admins, but
that's only appearance — anyone could send the request by hand.
`_require_admin()` is the check that actually stops it.

**Export All** produces a ZIP with one JSON file per course —
`ICT101.json`, `ICT202.json` and so on — each including that unit's
saved outline. It is a ZIP rather than several downloads because a web
page is not allowed to start a series of downloads by itself: Chrome
interrupts with a permission prompt and other browsers drop all but the
first.

Previously this file also held `Dashboard`, `DisplayUserCourse` and
`CourseFilter` — three empty classes nothing ever used. They were
deleted, because an empty class with a descriptive name reads like a
feature that exists.

---

# 6. editing/ — unit outlines

The unit outline itself: the long form with learning outcomes,
assessments, weekly activities and policies.

### routes.py

| Route | What it does |
|---|---|
| `GET /editing/api/outlines/<unit_code>` | Loads a unit's saved outline |
| `POST /editing/api/outlines/<unit_code>` | Saves it |

**How saving works.** The first save for a unit creates a row in
`unit_outlines` at version 1. Every save after that updates the same row
and adds 1 to the version. Each save also writes a line to
`history_log` recording who saved it, when, and which version.

`GET` answers `404` when a unit has never been saved. That is not an
error — it is the normal answer for a new course, and the form shows the
blank template.

**The Save button does not need approval.** It calls
`SaveDoc.run_direct()`, which skips the approval check. Saving here is
an authorised editor saving their own work in a unit they already have
access to. The approval workflow belongs to *Request a Change*, which is
for people who don't have that access.

Permissions work like the dashboard: admins can save any unit, everyone
else only the units in their `staff_course_access` rows.

### editing.py

| Class | What it does |
|---|---|
| `CreateNewDoc` | Hands over a blank outline |
| `SaveDoc` | Saves an outline and records it in the history log |
| `ApprovalReq` | Creates an approval request and later checks its status |
| `DeleteDoc` | **Not working** — see section 10 |
| `PrintPDF` | **Not written** — waiting on the PDF group |

**How an outline is stored.** `unit_outlines.content` is a single text
column, so the whole form has to be flattened into one string. It is
stored as JSON — an object mapping each form field's id to its value:

```json
{"unit_code": "ICT101", "title": "Introduction to Computing",
 "lo1": "Explain core concepts", "credit_points": "6"}
```

JSON was chosen over storing the Word file because the browser has to
read it straight back into the form. A `.docx` would be write-only as
far as the app is concerned. The Word version is built on demand
instead, from these same fields.

### CreateNewDoc.py

One large class, `UnitOutline`, that builds the Word (`.docx`) version
of an outline using the `python-docx` package: the SPI logo, the tables,
the checkboxes, the policy text. You fill it in with `set_...` and
`add_...` methods and then call `.save(path)`.

---

# 7. shared/ — the database layer

### retrieve_database.py

**Every database read and write in the whole project goes through this
file.** No other file opens a connection or writes SQL. That is the
point of it: if a table changes, there is exactly one file to update.

`_get_connection()` reads `DB_HOST`, `DB_USER`, `DB_PASSWORD` and
`DB_NAME` from `.env` and opens a connection. If any of them are
missing it stops immediately with a clear message, rather than failing
confusingly somewhere deeper in a query.

Every method opens its own connection, runs one query, and closes it.
That is simple and correct for an app this size.

The `Retrieve_Database` methods, grouped by table:

| Table | Methods |
|---|---|
| `approvals` | `create_approval`, `get_approval`, `update_approval_status` |
| `email_logs` | `log_email_sent`, `update_email_log_status`, `get_all_email_logs` |
| `unit_outlines` | `save_doc`, `get_doc`, `get_doc_by_unit_code`, `delete_doc` |
| `history_log` | `log_history` |
| `courses` | `get_all_courses`, `get_course`, `create_course`, `update_course`, `delete_course` |
| `staff_course_access` | `get_courses_for_staff` |

The file also defines small classes like `CourseRecord` and
`ApprovalRecord`, marked `@dataclass`. Each one turns a database row
into an object with named fields, so the rest of the code can write
`course.code` instead of remembering which column number that was.

There is no `error.py` any more — it held one empty class and nothing
imported it.

---

# 8. frontend/ — what the user sees

Not Python. These four files run in the browser.

| File | What it is |
|---|---|
| `index_1.html` | Every screen in the app, in one page |
| `script.js` | All the behaviour — just under 2,000 lines |
| `styles.css` | The styling |

There is only one HTML page. "Screens" are `<div>` sections that
`showScreen()` shows and hides, which is why the address bar never
changes as you move around.

Useful functions in `script.js`:

| Function | What it does |
|---|---|
| `syncCoursesFromBackend()` | Fetches the course list |
| `openCourse()` | Opens an outline and loads its saved content |
| `collectOutlineData()` | Reads every form field into one object |
| `saveChanges()` | The Save Outline Changes button |
| `submitChangeRequest()` | The Request a Change form |
| `exportAllCourses()` | Downloads the ZIP |
| `importCourseData()` | Reads a JSON file and creates the courses |
| `updateRolePermissions()` | Locks fields the current role cannot edit |
| `showToast()` | The small black message at the bottom of the screen |

**The browser keeps a copy of the course list**, in something called
localStorage, so screens can appear instantly. It is only ever a copy —
the database is the real source. Saving writes to the browser first and
then the server, so nothing you typed is lost if the network call fails.
When that happens the message says *"Saved in this browser, but NOT to
the database"* rather than claiming success.

---

# 9. The database tables

Created by `SPI Unit Outline Systems.sql`.

| Table | What it holds |
|---|---|
| `courses` | The course list: code, name, semester, start date, description |
| `staff_course_access` | Which staff email can edit which course |
| `unit_outlines` | One row per unit — the outline content as JSON, plus version |
| `history_log` | One row per save: who, when, which version |
| `approvals` | Change requests and whether they were approved |
| `email_logs` | Every email the app tried to send |

Two things about this schema worth knowing:

**Table names are lowercase.** Windows treats `Courses` and `courses` as
the same table, but Linux and macOS do not. Lowercase works everywhere.

**`history_log` points at `unit_outlines`** through a foreign key with no
delete rule. That means MySQL refuses to delete an outline that has
history rows, and refuses to add a history row for an outline that no
longer exists. This is why deleting outlines does not work yet — see
below.

---

# 10. What is not finished yet

Honest list. None of these are hidden bugs; they are known gaps.

**Deleting an outline** — `DeleteDoc` raises an error on purpose. The
foreign key described above makes "delete the outline and record the
deletion" impossible in either order. Someone has to decide between
three options first:

- `ON DELETE CASCADE` — deleting an outline deletes its history too
  (simple, but the audit trail is gone)
- `ON DELETE SET NULL` — history survives without an outline id
  (keeps the audit trail)
- a `deleted` flag on `unit_outlines`, never really deleting the row
  (best fit for a system built around approvals)

**PDF export** — `PrintPDF.generate_pdf()` is empty, waiting on the PDF
group's conversion function. The Export / Print PDF button does not work
yet.

**Real Microsoft sign-in** — the `AZURE_*` values are placeholders.
Everyone is using `DEV_MODE` for now.

**Sessions do not survive a restart** — `SessionManager` keeps them in
memory.

**Dead code has been removed** — `error.py`, `unit.js`, the
`Dashboard`/`DisplayUserCourse`/`CourseFilter` classes and the
`user_roles` table are all gone. Git history has them if needed.

---
