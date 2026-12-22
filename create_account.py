"""Create a staff account, or reset its password. Run: python create_account.py"""

import getpass

from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

load_dotenv()

from shared.retrieve_database import _get_connection

ROLES = ("admin", "course_coord", "unit_coord")

email = input("Email: ").strip().lower()
name = input("Full name: ").strip()
role = input(f"Role ({', '.join(ROLES)}): ").strip()
password = getpass.getpass("Password (12+ characters): ")

if "@" not in email or not name or role not in ROLES:
    raise SystemExit("Enter a valid email, a name and one of the listed roles.")
if len(password) < 12 or password != getpass.getpass("Repeat password: "):
    raise SystemExit("Passwords must match and be at least 12 characters.")

conn = _get_connection()
try:
    conn.cursor().execute(
        """INSERT INTO staff_accounts (email, full_name, role, password_hash)
           VALUES (%s, %s, %s, %s)
           ON DUPLICATE KEY UPDATE full_name = VALUES(full_name),
               role = VALUES(role), password_hash = VALUES(password_hash)""",
        (email, name, role, generate_password_hash(password)),
    )
    conn.commit()
finally:
    conn.close()
print(f"Saved account for {email}.")
