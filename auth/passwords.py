"""Email and password sign-in, checked against the staff_accounts table."""

import time

from werkzeug.security import check_password_hash, generate_password_hash

from shared.retrieve_database import _get_connection

MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60

# email -> (failed attempts, time of last failure). In memory, like sessions.
_failures: dict[str, tuple[int, float]] = {}

# Checked when the email is unknown, so both cases take similar time.
_DUMMY_HASH = generate_password_hash("not-a-real-password")


def verify(email: str, password: str) -> dict:
    """Returns the user's details, or raises PermissionError."""
    count, last = _failures.get(email, (0, 0.0))
    if time.time() - last > LOCKOUT_SECONDS:
        count = 0
    if count >= MAX_ATTEMPTS:
        raise PermissionError("Too many failed attempts. Try again in 15 minutes.")

    conn = _get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT full_name, role, password_hash FROM staff_accounts WHERE email = %s",
            (email,),
        )
        row = cursor.fetchone()
    finally:
        conn.close()

    matches = check_password_hash(row["password_hash"] if row else _DUMMY_HASH, password)
    if not (row and matches):
        _failures[email] = (count + 1, time.time())
        raise PermissionError("Incorrect email or password.")

    _failures.pop(email, None)
    return {"email": email, "name": row["full_name"], "roles": [row["role"]], "is_password_session": True}
