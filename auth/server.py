"""
server.py — Microsoft login routes, now as a Flask Blueprint.

Still no auth logic of its own — everything auth-related stays delegated
to login.py (unchanged; it never depended on http.server in the first
place, which is exactly why this move didn't touch it). This file only
translates HTTP requests into calls on those classes.

Dev-only. In production, run behind a real server and terminate TLS at a
reverse proxy, and set COOKIES_SECURE = True.
"""

from urllib.parse import quote
import os
import time

from flask import Blueprint, request, redirect, make_response, jsonify

from auth.login import (
    MicrosoftAuthHandler,
    UserLogin,
    UserRole,
    UserSignOut,
    SessionManager,
    LoginStateStore,
)

auth_bp = Blueprint("auth", __name__)

# Set to True only when actually served over HTTPS.
COOKIES_SECURE = False

# =====================================================================
# DEV LOGIN — bypasses Microsoft entirely, ONLY when DEV_MODE is set.
#
# This exists so the rest of the app (dashboard, course CRUD, change
# requests/approval, everything role-gated) can be built and tested
# before the real Azure AD app registration exists. It creates a
# session the exact same way real login does (SessionManager, same
# shape of user_info dict), so /api/session, _require_admin(), etc.
# all work completely unchanged — nothing downstream needs to know
# the difference. Once real Azure credentials are in and DEV_MODE is
# unset, these routes refuse to work at all.
#
# Enable with:  export DEV_MODE=1
# NEVER set DEV_MODE on anything publicly reachable — it lets anyone
# who knows the URL log in as any role with zero credentials.
# =====================================================================
DEV_MODE = os.environ.get("DEV_MODE", "").lower() in ("1", "true", "yes")

DEV_USERS = {
    "admin": {"email": "dev-admin@spi.edu.au", "name": "Dev Admin", "roles": ["admin"], "is_dev_session": True},
    "academic_dean": {"email": "dev-dean@spi.edu.au", "name": "Dev Academic Dean", "roles": ["academic_dean"], "is_dev_session": True},
    "unit_coord": {"email": "dev-unitcoord@spi.edu.au", "name": "Dev Unit Coordinator", "roles": ["unit_coord"], "is_dev_session": True},
    "basic": {"email": "dev-basic@spi.edu.au", "name": "Dev Basic User", "roles": ["basic"], "is_dev_session": True},
}


@auth_bp.route("/api/dev-mode")
def api_dev_mode():
    """The frontend checks this to decide whether to show the dev-login buttons at all."""
    return jsonify({"enabled": DEV_MODE})


@auth_bp.route("/dev-login/<role>")
def dev_login(role):
    if not DEV_MODE:
        return "Dev login is disabled. Set the DEV_MODE environment variable to enable it.", 403

    user_info = DEV_USERS.get(role)
    if not user_info:
        return f"Unknown dev role '{role}'. Choose one of: {', '.join(DEV_USERS)}", 400

    session_id = SessionManager.create_session(user_info)

    resp = make_response(redirect("/"))
    resp.set_cookie(
        "session_id",
        session_id,
        httponly=True,
        samesite="Lax",
        secure=COOKIES_SECURE,
        path="/",
    )
    return resp


@auth_bp.route("/login")
def login():
    state = LoginStateStore.issue_state()
    try:
        login_url = MicrosoftAuthHandler().get_login_url(state)
    except RuntimeError:
        # Azure settings are missing from .env. Show a readable message on
        # the sign-in page instead of a raw 500 error page.
        return redirect("/?login_error=" + quote(
            "Microsoft sign-in is not set up on this server yet. "
            "Ask an administrator to add the Azure settings."))
    return redirect(login_url)


# Slows password guessing through this form, so it can't be used to lock
# people out of their Microsoft accounts. In memory, like sessions.
MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60
_failed_logins: dict[str, tuple[int, float]] = {}


@auth_bp.route("/login/password", methods=["POST"])
def password_login():
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    def fail(message):
        return redirect("/?login_error=" + quote(message))

    if not email or not password:
        return fail("Enter your email and password.")

    count, last = _failed_logins.get(email, (0, 0.0))
    if time.time() - last > LOCKOUT_SECONDS:
        count = 0
    if count >= MAX_ATTEMPTS:
        return fail("Too many failed attempts. Try again in 15 minutes.")

    try:
        user_info = UserLogin().login_with_password(email, password)
    except PermissionError as e:
        _failed_logins[email] = (count + 1, time.time())
        return fail(str(e))
    except Exception as e:
        # Type only: never put request data in the log.
        print(f"Password sign-in error: {type(e).__name__}")
        return fail("Sign-in is unavailable. Use Sign in with Microsoft.")

    _failed_logins.pop(email, None)
    user_info["is_password_session"] = True
    session_id = SessionManager.create_session(user_info)

    resp = make_response(redirect("/"))
    resp.set_cookie(
        "session_id",
        session_id,
        httponly=True,
        samesite="Lax",
        secure=COOKIES_SECURE,
        path="/",
    )
    return resp


@auth_bp.route("/auth/callback")
def auth_callback():
    auth_code = request.args.get("code")
    state = request.args.get("state")

    # Redirect back to the login screen with the error in the query
    # string (instead of returning a bare error page) so the frontend
    # can show it inline on #loginError — see showLoginErrorFromUrl()
    # in script.js.
    if not state or not LoginStateStore.verify_and_consume(state):
        return redirect("/?login_error=" + quote("Invalid or expired login attempt. Please try again."))

    if not auth_code:
        return redirect("/?login_error=" + quote("Missing auth code."))

    try:
        user_info = UserLogin().login_with_code(auth_code)
        session_id = SessionManager.create_session(user_info)

        resp = make_response(redirect("/"))
        resp.set_cookie(
            "session_id",
            session_id,
            httponly=True,
            samesite="Lax",
            secure=COOKIES_SECURE,
            path="/",
        )
        return resp
    except PermissionError as e:
        return redirect("/?login_error=" + quote(str(e)))


@auth_bp.route("/logout")
def logout():
    session_id = request.cookies.get("session_id")
    if not session_id:
        return redirect("/")

    session = SessionManager.get_session(session_id)
    # Neither dev nor password sign-in creates a Microsoft browser session,
    # so both only need the local one cleared.
    is_local_session = bool(session and (
        session["user"].get("is_dev_session") or session["user"].get("is_password_session")
    ))

    if is_local_session:
        # Dev-login never touched Microsoft, so there's no Microsoft
        # session to sign out of — just clear the local cookie and go
        # home. Sending this through UserSignOut() would build a
        # Microsoft logout URL from AZURE_TENANT_ID, which is exactly
        # what broke before: an unconfigured/misconfigured tenant ID
        # produces a broken URL like .../None/oauth2/v2.0/logout,
        # which Microsoft correctly reports as "page can't be found."
        SessionManager.destroy_session(session_id)
        resp = make_response(redirect("/"))
        resp.set_cookie(
            "session_id", "", expires=0,
            httponly=True, samesite="Lax", secure=COOKIES_SECURE, path="/",
        )
        return resp

    microsoft_logout_url = UserSignOut().sign_out(session_id)

    resp = make_response(redirect(microsoft_logout_url))
    resp.set_cookie(
        "session_id",
        "",
        expires=0,
        httponly=True,
        samesite="Lax",
        secure=COOKIES_SECURE,
        path="/",
    )
    return resp


@auth_bp.route("/whoami")
def whoami():
    """Human-readable version, handy for checking session state directly in a browser tab."""
    session_id = request.cookies.get("session_id")
    session = SessionManager.get_session(session_id) if session_id else None

    if session:
        return f"Logged in as {session['user']['email']}."
    return "Not logged in. Go to /login to sign in with Microsoft."


@auth_bp.route("/api/session")
def api_session():
    """
    JSON session-state endpoint — this is what script.js actually calls
    on page load (checkAuthSession()) instead of trusting whatever was
    last cached in localStorage.
    """
    session_id = request.cookies.get("session_id")
    session = SessionManager.get_session(session_id) if session_id else None

    if not session:
        return jsonify({"logged_in": False})

    user_info = session["user"]  # {"email": ..., "name": ..., "roles": [...]}
    role = UserRole(user_info).get_role()

    return jsonify({
        "logged_in": True,
        "name": user_info.get("name") or user_info.get("email"),
        "email": user_info.get("email"),
        # NOTE: this is the raw Azure AD App Role value assigned to this
        # user. script.js's roleLabels/permission checks expect exactly
        # "admin" / "academic_dean" / "unit_coord" / "basic" (case-sensitive)
        # — confirm these are the actual App Role values configured in
        # Azure AD before relying on this, or add a mapping layer here
        # if they end up named differently.
        "role": role,
    })


# ---------------------------------------------------------------------
# Staff account access requests. Requests do not create local accounts
# or grant roles; an administrator must assign approved roles in Entra ID.
# ---------------------------------------------------------------------
def _account_request_connection():
    from shared.retrieve_database import _get_connection
    return _get_connection()


def _current_auth_user():
    sid = request.cookies.get("session_id")
    session = SessionManager.get_session(sid) if sid else None
    return session.get("user") if session else None


def _is_admin_session(user):
    return bool(user and UserRole(user).get_role() == "admin")


@auth_bp.route("/api/account-requests", methods=["POST"])
def submit_account_request():
    data = request.get_json(silent=True) or {}
    full_name = str(data.get("full_name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    staff_id = str(data.get("staff_id", "")).strip()
    requested_role = str(data.get("requested_role", "")).strip()
    reason = str(data.get("reason", "")).strip()
    if not all([full_name, email, staff_id, requested_role, reason]):
        return jsonify({"error": "Please complete every field."}), 400
    if len(full_name) > 150 or len(email) > 255 or len(staff_id) > 80 or len(reason) > 1000:
        return jsonify({"error": "One or more fields are too long."}), 400
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        return jsonify({"error": "Enter a valid email address."}), 400
    if requested_role not in ("admin", "academic_dean", "unit_coord", "basic"):
        return jsonify({"error": "Select a valid access role."}), 400
    conn = _account_request_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO account_access_requests
               (full_name, email, staff_id, requested_role, reason, status)
               VALUES (%s, %s, %s, %s, %s, 'Pending')""",
            (full_name, email, staff_id, requested_role, reason),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify({"success": True, "message": "Request submitted for administrator review."}), 201


@auth_bp.route("/api/admin/account-requests", methods=["GET"])
def list_account_requests():
    user = _current_auth_user()
    if not _is_admin_session(user):
        return jsonify({"error": "Administrator access required."}), 403
    conn = _account_request_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT request_id, full_name, email, staff_id, requested_role,
                      reason, status, review_note, created_at
               FROM account_access_requests ORDER BY created_at DESC"""
        )
        rows = cursor.fetchall()
    finally:
        conn.close()
    for row in rows:
        if row.get("created_at"):
            row["created_at"] = row["created_at"].isoformat(sep=" ", timespec="minutes")
    return jsonify({"requests": rows})


@auth_bp.route("/api/admin/account-requests/<int:request_id>", methods=["PATCH"])
def review_account_request(request_id):
    user = _current_auth_user()
    if not _is_admin_session(user):
        return jsonify({"error": "Administrator access required."}), 403
    data = request.get_json(silent=True) or {}
    status = data.get("status")
    note = str(data.get("review_note", "")).strip()[:1000]
    if status not in ("Approved", "Rejected"):
        return jsonify({"error": "Choose Approved or Rejected."}), 400
    conn = _account_request_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """UPDATE account_access_requests
               SET status=%s, review_note=%s, reviewed_by=%s, reviewed_at=NOW()
               WHERE request_id=%s AND status='Pending'""",
            (status, note, (user or {}).get("email", "unknown"), request_id),
        )
        conn.commit()
        updated = cursor.rowcount
    finally:
        conn.close()
    if not updated:
        return jsonify({"error": "Request not found or has already been reviewed."}), 404
    return jsonify({"success": True, "status": status})
