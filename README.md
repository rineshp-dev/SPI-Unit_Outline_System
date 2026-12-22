# SPI Unit Outline Management System

A web application for Sydney Polytechnic Institute staff to create, edit
and approve unit outlines. Built with Flask and MySQL.

Staff sign in with their Microsoft account, open a course, edit its unit
outline, and save it to the database. Changes that need someone else's
permission are requested through an approval email.

- **This file** — how to get it running on your computer
- **[DOCUMENTATION.md](DOCUMENTATION.md)** — how each part of the code works
- **[CHANGELOG.md](CHANGELOG.md)** — what changed during development, and why

---

## Contents

- [Already set up? Start here](#already-set-up-start-here)
- [1. Install what you need](#1-install-what-you-need)
- [2. Get the code](#2-get-the-code)
- [3. Install the Python packages](#3-install-the-python-packages)
- [4. Create the database](#4-create-the-database)
- [5. Create your Gmail App Password](#5-create-your-gmail-app-password)
- [6. Fill in the .env file](#6-fill-in-the-env-file)
- [7. Start the app](#7-start-the-app)
- [When something goes wrong](#when-something-goes-wrong)
- [Project layout](#project-layout)

---

## Already set up? Start here

```
python SPIStaffOutlineSystem.py
```

Then open <http://127.0.0.1:5000>. Run it from inside the project folder,
not from anywhere else.

Everything below is the one-time setup.

---

# Setting up your computer

Follow these in order — each step depends on the one before it.

Everything here is done once, on your own machine. None of it is shared
with the team: each person has their own database and their own
passwords.

## 1. Install what you need

Four things.

### Python 3.10 or newer

Check whether you already have it. Open PowerShell and type:

```
python --version
```

If it prints something like `Python 3.12.1`, you're done. If it opens
the Microsoft Store or says "not recognised", install it from
[python.org/downloads](https://www.python.org/downloads/).

> **Important during install:** tick **"Add python.exe to PATH"** on the
> first screen. Without it, PowerShell can't find Python and every
> command below fails.

The code uses a feature written as `str | None`, which only exists from
Python 3.10 onwards. Older versions crash on startup.

### Git

```
git --version
```

If that fails, install it from
[git-scm.com](https://git-scm.com/downloads) and accept the defaults.

### MySQL Community Server

This is the database — where courses and unit outlines are actually
stored. Get the installer from
[dev.mysql.com/downloads/installer](https://dev.mysql.com/downloads/installer/).

> **MySQL Workbench is not the same thing.** Workbench is just a window
> for looking at a database; the *server* is the program that stores the
> data. You need the server. The installer below gives you both.

When you click Download, MySQL asks you to sign in. You don't have to —
scroll to the bottom and click the small **"No thanks, just start my
download"** link.

Run the installer and choose:

| Screen | What to choose |
|---|---|
| Setup type | **Developer Default** (includes Workbench) |
| Type and Networking | Config Type **Development Computer**, Port **3306** |
| Authentication Method | **Use Strong Password Encryption** |
| Accounts and Roles | Set a **root password** — write it down, you need it twice below |
| Windows Service | Tick **Configure MySQL Server as a Windows Service** and **Start at System Startup** |

That last row matters. Without it MySQL is switched off after every
restart, and the app can't connect.

### A code editor

[VS Code](https://code.visualstudio.com/) is what the team uses, but
anything works.

## 2. Get the code

In PowerShell, go to wherever you keep your projects:

```
git clone https://github.com/JvitorRS/COM134_Proj.git
cd COM134_Proj
```

Everything from here on runs from inside this folder.

## 3. Install the Python packages

```
pip install -r requirements.txt
```

That installs six packages:

| Package | What it does |
|---|---|
| `Flask` | The web server — handles browser requests |
| `Flask-Mail` | Sends the approval emails |
| `python-dotenv` | Reads your passwords from the `.env` file |
| `msal` | Microsoft sign-in (not needed while testing locally) |
| `mysql-connector-python` | Lets Python talk to MySQL |
| `python-docx` | Builds the Word version of an outline |

## 4. Create the database

The database and all its tables come from one file:
`SPI Unit Outline Systems.sql`.

Open MySQL Workbench, connect as `root` with the password you set during
installation, open that file (**File → Open SQL Script**) and click the
lightning bolt to run it.

Or from the command line:

```
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p
```

Type your root password, then at the `mysql>` prompt:

```
source C:/full/path/to/COM134_Proj/SPI Unit Outline Systems.sql
```

Check it worked:

```
SHOW TABLES;
```

You should see seven tables. Type `exit` to leave.

> The script starts with `DROP DATABASE IF EXISTS`, so running it again
> **deletes everything and rebuilds from scratch**. Handy while
> developing; don't do it once you have data you want to keep.

## 5. Create your Gmail App Password

The app sends approval emails through Gmail. Google does **not** let
programs sign in with your normal Gmail password — you need a special
16-character password just for this app.

**Step 1 — turn on 2-Step Verification** at
[myaccount.google.com/signinoptions/two-step-verification](https://myaccount.google.com/signinoptions/two-step-verification).

This is not optional. Without it the App Passwords page **does not exist
at all**, which is why people search for it and find nothing.

**Step 2 — create the App Password** at
[myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
Give it a name you'll recognise later, such as `SPI Outline System`, and
click **Create**.

**Step 3 — copy it immediately.** Google shows 16 characters in four
groups, like `abcd efgh ijkl mnop`. Copy it now — once you close that
box it is never shown again. If you lose it, delete that entry and make
a new one.

> The spaces only make it easier to read; they are not part of the
> password. Write it in `.env` without them: `abcdefghijklmnop`.

**If App Passwords aren't available to you:** Google blocks them on
work, school and organisation accounts, and on accounts using security
keys or Advanced Protection. Use a personal Gmail account for testing.

## 6. Fill in the .env file

`.env` is a plain text file holding your passwords. The app reads it at
startup.

A template is included — copy it:

```
copy .env.example .env
```

Then open `.env` and fill in:

```
DEV_MODE=1

MAIL_USERNAME=your.address@gmail.com
MAIL_PASSWORD=abcdefghijklmnop

DB_HOST=localhost
DB_USER=root
DB_PASSWORD=your-mysql-root-password
DB_NAME=SpiUnitOutlines

SECRET_KEY=any-long-random-string
```

- `MAIL_PASSWORD` — the 16-character App Password from step 5, no spaces
- `DB_PASSWORD` — the MySQL root password from step 1
- `DEV_MODE=1` — lets you sign in without Microsoft while testing
- The `AZURE_*` lines can stay as they are; they're only needed for real
  Microsoft sign-in
- **Leave `FLASK_DEBUG` commented out.** With it on, Flask gives anyone
  who triggers an error an interactive Python console in the browser —
  meaning they can run code on your machine. Only set it while actively
  debugging, and unset it afterwards

> **`.env` is never committed to Git.** It holds real passwords, and
> anything committed to Git stays in its history forever.
> `.gitignore` already excludes it. `.env.example` is the version that
> gets shared, and it contains placeholders only.
>
> Your `.env` is also the only copy of these passwords and is not backed
> up anywhere — keep them in a password manager too.

## 7. Start the app

```
python SPIStaffOutlineSystem.py
```

You should see `Running on http://127.0.0.1:5000`. Open that in your
browser.

Because `DEV_MODE=1`, the login screen shows three buttons —
Administrator, Course Coordinator, Unit Coordinator — that sign you in
instantly with no Microsoft account. Click **Administrator** and you'll
see the two sample courses the SQL script created.

> **Never set `DEV_MODE` on a server anyone else can reach.** It lets
> anybody sign in as an administrator with no password at all.

**The app reads `.env` only at startup.** If you change `.env`, stop the
app with Ctrl+C and start it again, or your change is ignored.

---

# When something goes wrong

## The dashboard says it cannot load the database

Almost always MySQL. The error code tells you which layer failed, and
each has to be right before the next can be:

| Error | What it means | Fix |
|---|---|---|
| `2003 ... (10061)` | Nothing is listening on port 3306 | MySQL isn't running. Win+R → `services.msc` → MySQL80 → Start |
| `1045 Access denied` | MySQL answered and rejected the password | `DB_PASSWORD` in `.env` isn't your MySQL root password |
| `1049 Unknown database` | Password fine, database missing | Run `SPI Unit Outline Systems.sql` (step 4) |
| `Missing database environment variable(s)` | `.env` not filled in, or the app wasn't restarted after editing it | Fill it in, then restart |

## No email is sent

**Check the database first.** The approval record is written before the
email is sent, so a database problem stops the email being attempted at
all.

Once the database works:

| Message | Cause |
|---|---|
| `The mail account is not configured` | `MAIL_USERNAME` or `MAIL_PASSWORD` empty in `.env` |
| `535 ... BadCredentials` | `MAIL_PASSWORD` isn't a valid App Password |
| `'test' is not a valid email address` | The approver field needs a real address |
| Nothing happens at all | The app wasn't restarted after editing `.env` |

An App Password is **exactly 16 characters**. If yours is a different
length, it isn't one. Visit `/logs` to see what the app tried to send.

## The dashboard is empty but shows no error

That's different from an error, and the message says so. *"No courses
yet"* means the database is fine and `courses` has no rows — add one with
the Add Course button.

If you're signed in as a coordinator rather than an admin, you only see
courses listed against your email in `staff_course_access`. An empty
dashboard usually means there are no rows there for you.

## ModuleNotFoundError when starting the app

You're running it from the wrong folder. Change into the project folder
first — the one containing `SPIStaffOutlineSystem.py`.

## Changes to .env seem to be ignored

`.env` is read once, at startup. Stop the app with Ctrl+C and start it
again.

## A page looks wrong after an update

Your browser cached the old `script.js` or `styles.css`. Press
**Ctrl+F5** to force a reload.

---

## Project layout

```
COM134_Proj/
├── SPIStaffOutlineSystem.py   <- run this one
├── frontend_server.py          (serves the web pages)
├── auth/                       <- sign-in
├── email_approval/             <- approval emails
├── dashboard/                  <- the course list
├── editing/                    <- unit outlines
├── shared/                     <- used by everyone
├── frontend/                   <- static files, not Python
├── SPI Unit Outline Systems.sql
├── requirements.txt
├── .env                        (your passwords — not in Git)
└── .env.example                (the template — is in Git)
```

Each folder belongs to one group in the team, so two people working on
different features aren't editing the same file. There is still only one
running program: `SPIStaffOutlineSystem.py` collects the pieces together
at startup.

**[DOCUMENTATION.md](DOCUMENTATION.md) explains what's inside each
folder** — the routes, the classes, the database tables, and what is
still unfinished.


GitHub Desktop test - 15 December 2026.

## Email and password sign-in

Run `database/staff_accounts.sql` once against your database, then create
each account (or reset a forgotten password) with `python create_account.py`.
