"""
app.py — email approval routes, as a Flask Blueprint.

No longer the app's entry point (that's SPIStaffOutlineSystem.py now)
and no longer owns a database (that's retrieve_database.py). This file
just serves the manual test-send form, the /approve and /reject links
from the email, and the /logs view.

"/" used to be a placeholder home page owned by this blueprint — it's
now owned by frontend.py instead, since there's a real frontend
(index_1.html) to serve there. /test-create, /logs, /approve, /reject
are still reachable directly at those paths; nothing links to the old
placeholder anymore.

Kept the filename `app.py` since it's one of the three files you asked
to keep — just repurposed as a Blueprint module instead of a
standalone `Flask(__name__)` app.
"""

import re
from html import escape

from flask import Blueprint, request, current_app, jsonify

from shared.retrieve_database import Retrieve_Database
from email_approval.email_service import send_approval_email, EmailSendError
from editing.editing import ApprovalReq
from auth.login import SessionManager, UserRole

email_bp = Blueprint("email", __name__)

# Deliberately permissive — enough to catch "test" or a missing @, not
# an attempt to fully validate email addresses (which is a famously
# unwinnable game). The mail server is the real judge.
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@email_bp.route("/api/change-requests", methods=["POST"])
def api_create_change_request():
    """
    What the frontend's "Request a Change" form (script.js's
    submitChangeRequest()) actually calls. Creates a real approval
    record and sends the real email — this IS the "Request a Change"
    feature now, not a separate local simulation.
    """
    session_id = request.cookies.get("session_id")
    session = SessionManager.get_session(session_id) if session_id else None
    if not session:
        return jsonify({"error": "Not logged in"}), 401
    user = session["user"]

    data = request.get_json(silent=True) or {}
    unit_code = (data.get("unit_code") or "").strip()
    coordinator_email = (data.get("coordinator_email") or "").strip()
    items = data.get("items") or []

    if not unit_code or not coordinator_email:
        return jsonify({"error": "unit_code and coordinator_email are required"}), 400

    # Checked here, not only in the browser: the frontend's input is
    # type="email" but it isn't inside a <form>, so nothing was actually
    # validating it — "test" was accepted and then handed straight to
    # the mail server, which rejected it with a confusing SMTP error.
    if not EMAIL_PATTERN.match(coordinator_email):
        return jsonify({"error": f"'{coordinator_email}' is not a valid email address"}), 400

    try:
        role = UserRole(user).get_role()
        if role not in ("admin", "unit_coord"):
            return jsonify({"error": "Your role cannot submit change requests"}), 403
        if role != "admin" and not any(
            c.code == unit_code for c in Retrieve_Database.get_courses_for_staff(user.get("email"))
        ):
            return jsonify({"error": "You do not have access to this unit"}), 403
    except Exception as err:
        return jsonify({"error": f"Could not reach the database: {err}"}), 500

    mail = current_app.extensions["mail"]
    approval = ApprovalReq(mail)

    try:
        token = approval.request_approval(unit_code, coordinator_email, change_summary=items,
                                          requested_by=user.get("name") or user.get("email"))
    except EmailSendError as err:
        # The approval record exists but no email went out. Say exactly
        # that, and pass the real reason through so the user can act on
        # it instead of guessing.
        return jsonify({
            "error": str(err),
            "approval_created": True,
            "token": approval.token,
        }), 502
    except Exception as err:
        return jsonify({"error": f"Could not create the change request: {err}"}), 500

    return jsonify({"token": token, "status": "Pending"}), 201


@email_bp.route("/api/change-requests/<token>", methods=["GET"])
def api_get_change_request_status(token):
    """
    Polled by the frontend's Change Requests screen so a request's
    status reflects what actually happened when the approver clicked
    Approve/Reject in their email — not a manual in-app override.
    """
    try:
        record = Retrieve_Database.get_approval(token)
    except Exception as err:
        # JSON, not an HTML error page — the frontend polls this and
        # reads response.json() to find out what went wrong.
        return jsonify({"error": f"Could not reach the database: {err}"}), 500

    if not record:
        return jsonify({"error": "Unknown token"}), 404
    return jsonify({"status": record.status, "reason": record.reason})


@email_bp.route("/test-create", methods=["GET", "POST"])
def test_create_outline():
    if request.method == "POST":
        target_email = request.form.get("email", "").strip()
        unit_code = request.form.get("unit_code", "").strip()

        if not target_email or not unit_code:
            return "<h3>❌ Error: Both Email and Unit Code are required!</h3><p><a href='/test-create'>Go Back</a></p>"

        mail = current_app.extensions["mail"]

        # send_approval_email raises EmailSendError when the send fails
        # (it used to silently return False). Caught here so this form
        # reports the real reason instead of a blank 500 page.
        try:
            record = Retrieve_Database.create_approval(
                unit_code=unit_code, coordinator_email=target_email)
            send_approval_email(mail, target_email, record.unit_code, record.token)
        except Exception as err:
            return f"""
            <div style="font-family: Arial; max-width: 560px; margin: 40px auto;">
                <h3 style="color: #dc3545;">Could not send the email</h3>
                <p style="background:#fff3f3; padding:12px 16px; border:1px solid #ffcdd2;
                          border-radius:4px;">{escape(str(err))}</p>
                <p><a href="/test-create">Try again</a> | <a href="/logs">View Email Logs</a></p>
            </div>
            """, 502

        return f"""
        <div style="font-family: Arial; max-width: 500px; margin: 40px auto;">
            <h3 style="color: #28a745;">✅ Success! Approval email sent to {escape(target_email)} for Unit {escape(unit_code)}.</h3>
            <p><a href="/test-create">Send Another</a> | <a href="/logs">View Email Logs</a> | <a href="/">Home</a></p>
        </div>
        """

    return '''
    <div style="font-family: Arial; max-width: 500px; margin: 40px auto; padding: 20px; border: 1px solid #ddd; border-radius: 8px;">
        <h2>SPI Outline Test Sender</h2>
        <form method="POST">
            <div style="margin-bottom: 15px;">
                <label style="display: block; margin-bottom: 5px; font-weight: bold;">Unit Code:</label>
                <input name="unit_code" placeholder="e.g. COM124, IT_PROJ1" style="width: 100%; padding: 8px; box-sizing: border-box;" required>
            </div>
            <div style="margin-bottom: 15px;">
                <label style="display: block; margin-bottom: 5px; font-weight: bold;">Coordinator Email:</label>
                <input name="email" type="email" placeholder="Recipient Email" style="width: 100%; padding: 8px; box-sizing: border-box;" required>
            </div>
            <button type="submit" style="background-color: #0078d4; color: white; padding: 10px 20px; border: none; border-radius: 4px; font-weight: bold; cursor: pointer;">Send HTML Approval Email</button>
        </form>
        <p style="margin-top: 20px;"><a href="/logs">View Email Logs</a> | <a href="/">Home</a></p>
    </div>
    '''


@email_bp.route("/logs")
def view_logs():
    try:
        logs = Retrieve_Database.get_all_email_logs()
    except Exception as err:
        return f"""
        <div style="font-family: Arial; max-width: 560px; margin: 40px auto;">
            <h3 style="color: #dc3545;">Cannot reach the database</h3>
            <p>The email log lives in MySQL, which is not reachable right now.</p>
            <p style="background:#fff3f3; padding:12px 16px; border:1px solid #ffcdd2;
                      border-radius:4px;">{escape(str(err))}</p>
        </div>
        """, 503

    rows_html = ""
    for log in logs:
        status_color = "#6c757d"
        if log.action_status == "Approved":
            status_color = "#28a745"
        elif log.action_status == "Rejected":
            status_color = "#dc3545"

        # Every value below is escaped before it goes into the HTML.
        # rejection_reason in particular is free text somebody typed into
        # the rejection form, so without escaping, a reason containing
        # <script> would run in the browser of everyone who later opened
        # this page — the change would be stored in the database and
        # execute on each view. recipient and subject come from the
        # request form too, so they get the same treatment.
        reason_display = (
            f"Reason: {escape(str(log.rejection_reason))}"
            if log.rejection_reason else "-"
        )

        rows_html += f"""
        <tr>
            <td style="padding: 10px; border-bottom: 1px solid #ddd;">{log.id}</td>
            <td style="padding: 10px; border-bottom: 1px solid #ddd;">{escape(str(log.recipient))}</td>
            <td style="padding: 10px; border-bottom: 1px solid #ddd;">{escape(str(log.subject))}</td>
            <td style="padding: 10px; border-bottom: 1px solid #ddd; color: {status_color}; font-weight: bold;">{escape(str(log.action_status))}</td>
            <td style="padding: 10px; border-bottom: 1px solid #ddd; font-size: 13px; color: #555;">{reason_display}</td>
            <td style="padding: 10px; border-bottom: 1px solid #ddd;">{log.sent_at}</td>
        </tr>
        """

    return f"""
    <div style="font-family: Arial; max-width: 950px; margin: 40px auto;">
        <h2>Email Sending & Approval History (Logs)</h2>
        <p><a href="/test-create">Send New Email</a> | <a href="/">Home</a></p>
        <table style="width: 100%; border-collapse: collapse; margin-top: 20px;">
            <thead>
                <tr style="background-color: #f2f2f2; text-align: left;">
                    <th style="padding: 10px; border-bottom: 2px solid #ddd;">ID</th>
                    <th style="padding: 10px; border-bottom: 2px solid #ddd;">Recipient</th>
                    <th style="padding: 10px; border-bottom: 2px solid #ddd;">Subject</th>
                    <th style="padding: 10px; border-bottom: 2px solid #ddd;">Action Status</th>
                    <th style="padding: 10px; border-bottom: 2px solid #ddd;">Details / Reason</th>
                    <th style="padding: 10px; border-bottom: 2px solid #ddd;">Sent Time</th>
                </tr>
            </thead>
            <tbody>
                {rows_html if rows_html else '<tr><td colspan="6" style="padding: 20px; text-align: center; color: #777;">No email logs found yet.</td></tr>'}
            </tbody>
        </table>
    </div>
    """


# =====================================================================
# Approve / Reject — the links in the approval email.
#
# WHY THESE NEED A BUTTON RATHER THAN JUST A LINK
#
# These used to approve the moment the link was opened, i.e. a plain GET
# changed the database. That is unsafe for email links specifically:
# mail providers and security scanners FETCH links in messages without a
# human clicking them, to check for malware and to build previews. A
# scanner opening the Approve link would silently approve a change
# nobody had read.
#
# HTTP's rule is that GET must be safe to repeat and must not change
# anything. So now:
#
#     GET  /approve/<token>   shows a page with a Confirm button
#     POST /approve/<token>   actually approves
#
# A prefetch only ever sees the confirmation page. Only a real person
# pressing the button sends the POST.
#
# Reject already worked this way — its GET shows the reason form and the
# POST records it — so it only needed the shared helpers below.
# =====================================================================

def _page(title, colour, body):
    """One consistent shell for these small standalone pages."""
    return f"""
    <div style="max-width: 560px; margin: 50px auto; font-family: Arial; padding: 24px;
                border: 1px solid #ddd; border-radius: 8px;">
        <h1 style="color: {colour}; margin-top: 0;">{title}</h1>
        {body}
    </div>
    """


def _invalid_token_page():
    return _page(
        "Invalid or expired link",
        "#dc3545",
        "<p>This approval link does not match any request. It may have been "
        "mistyped, or the request may have been removed.</p>",
    ), 404


def _already_decided_page():
    return _page(
        "Already decided",
        "#6c757d",
        "<p>This request already has a decision. Nothing has changed.</p>",
    )


def _load_record(token):
    """
    Fetch the approval for this token.

    Returns (record, None) on success, or (None, response) when the
    caller should return that response immediately.

    These four routes are opened from a link in an email, by someone who
    may know nothing about the system. A raw Flask 500 page tells them
    nothing and looks broken, so a database problem gets a page that
    says what happened and who to tell.
    """
    try:
        record = Retrieve_Database.get_approval(token)
    except Exception as err:
        print(f"ERROR: /approve or /reject could not reach the database: {err!r}")
        return None, (
            _page(
                "Cannot reach the database",
                "#dc3545",
                "<p>Your approval could not be recorded because the system "
                "cannot reach its database right now.</p>"
                "<p><b>Nothing has changed.</b> This link is still valid — "
                "please try again shortly, or let the unit outline team know.</p>",
            ),
            503,
        )

    if not record:
        return None, _invalid_token_page()

    return record, None


@email_bp.route("/approve/<string:token>", methods=["GET"])
def approve_outline_confirm(token):
    """Shows the confirmation button. Changes nothing — safe to prefetch."""
    record, problem = _load_record(token)
    if problem:
        return problem

    # Already decided: say so instead of offering the button again, so a
    # second click doesn't look like it silently failed.
    if record.status and record.status.lower() != "pending":
        return _page(
            f"Already {escape(record.status.lower())}",
            "#6c757d",
            f"<p>Unit <b>{escape(record.unit_code)}</b> was already "
            f"<b>{escape(record.status.lower())}</b>. Nothing has changed.</p>"
            f'<p><a href="/logs">View system logs</a></p>',
        )

    return _page(
        "Approve unit outline",
        "#28a745",
        f"<p>You are approving the requested change to unit "
        f"<b>{escape(record.unit_code)}</b>.</p>"
        f"<p style='color:#666; font-size:14px;'>Requested by "
        f"{escape(record.coordinator_email)}.</p>"
        f'<form method="POST">'
        f'  <button type="submit" style="background-color:#28a745; color:white;'
        f'          padding:12px 24px; border:none; border-radius:4px;'
        f'          font-weight:bold; cursor:pointer; font-size:15px;">'
        f'    Confirm approval</button>'
        f"</form>"
        f'<p style="margin-top:18px; font-size:13px; color:#666;">'
        f'Changed your mind? <a href="/reject/{escape(token)}">Reject instead</a>.</p>',
    )


@email_bp.route("/approve/<string:token>", methods=["POST"])
def approve_outline(token):
    """Performs the approval. Only reached by pressing the button above."""
    record, problem = _load_record(token)
    if problem:
        return problem

    if not Retrieve_Database.update_approval_status(token, "Approved"):
        return _already_decided_page(), 409
    Retrieve_Database.update_email_log_status(token, "Approved")

    return _page(
        "Outline approved",
        "#28a745",
        f"<p>Unit <b>{escape(record.unit_code)}</b> has been approved.</p>"
        f'<p><a href="/logs">View system logs</a></p>',
    )


@email_bp.route("/reject/<string:token>", methods=["GET"])
def reject_outline_form(token):
    """Shows the reason form. Changes nothing — safe to prefetch."""
    record, problem = _load_record(token)
    if problem:
        return problem

    if record.status and record.status.lower() != "pending":
        return _page(
            f"Already {escape(record.status.lower())}",
            "#6c757d",
            f"<p>Unit <b>{escape(record.unit_code)}</b> was already "
            f"<b>{escape(record.status.lower())}</b>. Nothing has changed.</p>"
            f'<p><a href="/logs">View system logs</a></p>',
        )

    return _page(
        "Reject unit outline",
        "#dc3545",
        f"<p>Unit <b>{escape(record.unit_code)}</b></p>"
        f'<form method="POST">'
        f'  <label style="display:block; margin-bottom:8px; font-weight:bold;">'
        f"    Reason for rejection</label>"
        f'  <textarea name="reason" rows="4" required placeholder="Enter the reason here..."'
        f'            style="width:100%; padding:8px; border:1px solid #ccc;'
        f'                   border-radius:4px; box-sizing:border-box;"></textarea>'
        f'  <br><br>'
        f'  <button type="submit" style="background-color:#dc3545; color:white;'
        f'          padding:12px 24px; border:none; border-radius:4px;'
        f'          font-weight:bold; cursor:pointer; font-size:15px;">'
        f'    Submit rejection</button>'
        f"</form>",
    )


@email_bp.route("/reject/<string:token>", methods=["POST"])
def reject_outline(token):
    """Performs the rejection."""
    record, problem = _load_record(token)
    if problem:
        return problem

    reason = request.form.get("reason", "").strip()
    if not reason:
        return _page(
            "A reason is required",
            "#dc3545",
            "<p>Please go back and say why the change is being rejected — "
            "the requester needs to know what to change.</p>",
        ), 400

    if not Retrieve_Database.update_approval_status(token, "Rejected", reason):
        return _already_decided_page(), 409
    Retrieve_Database.update_email_log_status(token, "Rejected", reason)

    return _page(
        "Outline rejected",
        "#dc3545",
        f"<p>Unit <b>{escape(record.unit_code)}</b> has been rejected.</p>"
        f'<p style="background:#fff3f3; padding:12px 16px; border:1px solid #ffcdd2;'
        f'          border-radius:4px;"><b>Reason:</b> {escape(reason)}</p>'
        f'<p style="margin-top:18px;"><a href="/logs">View system logs</a></p>',
    )
