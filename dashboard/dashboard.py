"""
dashboard.py — course dashboard for logged-in staff, as a Flask Blueprint.

The list of courses itself is now real (backed by the `courses` /
`staff_course_access` tables via retrieve_database.py):
  - GET    /dashboard/api/courses          -> every course (admin) or
                                               just the caller's assigned
                                               courses (everyone else)
  - POST   /dashboard/api/courses          -> create a course (admin only)
  - PUT    /dashboard/api/courses/<id>     -> edit a course (admin only)
  - DELETE /dashboard/api/courses/<id>     -> delete a course (admin only)
  - GET    /dashboard/api/courses/export   -> all courses as a ZIP, one
                                               JSON file per course

Role checks happen HERE, not just in the frontend — script.js already
hides the Add/Edit/Delete buttons for non-admins, but that's cosmetic
only; _require_admin() below is the real enforcement.

This file manages the course list itself (code/name/semester/start
date/description). The unit outline CONTENT inside each course —
learning outcomes, assessments, weekly activities — belongs to
editing/routes.py, which stores it in the `unit_outlines` table. The
export route below reads that content too, so an exported course file
is the whole course rather than just its dashboard row.

The routes call Retrieve_Database directly, which is the same pattern
auth/server.py and email_approval/app.py use.
"""

import io
import json
import os
import re
import zipfile
from datetime import datetime

from flask import Blueprint, request, jsonify, send_file
from mysql.connector.errors import IntegrityError

from shared.retrieve_database import Retrieve_Database
from auth.login import SessionManager, UserRole

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")


def _safe_filename(course_code, used_names):
    """
    Turn a course code into a safe .json filename for inside the ZIP.

    Course codes come from the database, where nothing stops someone
    entering "../../etc/passwd" or "CS 101/A" as a code. Anything that
    isn't a letter, digit, dash or underscore is replaced, which also
    removes the path separators and "..", so an entry can never escape
    the archive when extracted.

    `used_names` collects what's already in the archive: two courses
    with codes that sanitise to the same name would otherwise produce
    two entries with one filename, and most extractors silently keep
    only the last one.
    """
    stem = re.sub(r"[^A-Za-z0-9_-]", "_", str(course_code)).strip("_") or "course"

    name = f"{stem}.json"
    counter = 2
    while name in used_names:
        name = f"{stem}-{counter}.json"
        counter += 1

    used_names.add(name)
    return name


# REMOVED: the Dashboard, DisplayUserCourse and CourseFilter classes.
#
# All three were empty — `def __init__(self): pass` and nothing else —
# and nothing ever created one. The work they were named after is done
# by the routes below calling Retrieve_Database directly, which is the
# same pattern auth/server.py and email_approval/app.py already use.
#
# They were removed rather than left in place because an empty class
# with a descriptive name reads like a feature that exists. Someone
# looking for where courses get filtered would find CourseFilter, read
# it, and learn nothing. Git history has them if they are ever wanted
# as a starting point.


# ---- helpers ---------------------------------------------------------

APP_VERSION = "1.0.0"


def _current_branch():
    """The checked-out git branch, or None outside a git checkout."""
    head = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".git", "HEAD")
    try:
        with open(head, encoding="utf-8") as fh:
            ref = fh.read().strip()
    except OSError:
        return None
    return ref.split("refs/heads/", 1)[1] if "refs/heads/" in ref else None


def _approval_to_json(row):
    try:
        items = json.loads(row["details"]) if row.get("details") else []
    except ValueError:
        items = []
    return {
        "id": row["id"],
        "unitCode": row["unit_code"],
        "title": row["title"],
        "status": row["status"],
        "reason": row["reason"],
        "requestedBy": row["requested_by"],
        "createdAt": row["created_at"].isoformat() if row["created_at"] else None,
        "items": items,
    }


def _unit_status(courses, approvals):
    """Count each unit once, by the status of its newest change request."""
    latest = {}
    for row in approvals:  # newest first
        latest.setdefault(row["unit_code"], str(row["status"]).lower())
    counts = {"total": len(courses), "approved": 0, "pending": 0, "rejected": 0, "none": 0}
    for course in courses:
        status = latest.get(course.code, "none")
        counts[status if status in counts else "none"] += 1
    return counts


def _current_session():
    """The logged-in user's session dict (from login.py), or None."""
    session_id = request.cookies.get("session_id")
    return SessionManager.get_session(session_id) if session_id else None


def _sees_all(role):
    return role in ("admin", "academic_dean")


def visible_courses(user):
    """
    Admin and Dean: every course. Unit Coordinator: assigned courses.
    Basic User: courses whose newest change request is Approved.
    """
    role = UserRole(user).get_role()
    if _sees_all(role):
        return Retrieve_Database.get_all_courses()
    if role == "unit_coord":
        return Retrieve_Database.get_courses_for_staff(user.get("email"))

    latest = {}
    for row in Retrieve_Database.list_approvals(is_admin=True):  # newest first
        latest.setdefault(row["unit_code"], str(row["status"]).lower())
    return [c for c in Retrieve_Database.get_all_courses() if latest.get(c.code) == "approved"]


def _require_dean():
    """Only the Academic Dean approves or rejects change requests."""
    session = _current_session()
    if not session:
        return jsonify({"error": "Not logged in"}), 401
    if UserRole(session["user"]).get_role() != "academic_dean":
        return jsonify({"error": "Academic Dean role required"}), 403
    return None


def _require_admin():
    """
    Returns None if the caller is a logged-in admin. Otherwise returns
    a (response, status) tuple the route should return immediately.
    """
    session = _current_session()
    if not session:
        return jsonify({"error": "Not logged in"}), 401

    role = UserRole(session["user"]).get_role()
    if role != "admin":
        return jsonify({"error": "Admin role required"}), 403

    return None


def _course_to_json(course):
    """CourseRecord -> the shape script.js's course objects already expect."""
    return {
        "id": course.id,
        "code": course.code,
        "name": course.name,
        "semester": course.semester,
        "startDate": str(course.start_date) if course.start_date else None,
        "description": course.description,
    }


# ---- routes ---------------------------------------------------------

@dashboard_bp.route("/")
def dashboard_home():
    # Placeholder — the actual dashboard page is served by frontend.py;
    # this is just a sanity-check route for the blueprint itself.
    return "Dashboard blueprint is running. See /dashboard/api/courses."


@dashboard_bp.route("/api/summary", methods=["GET"])
def api_get_dashboard_summary():
    session = _current_session()
    if not session:
        return jsonify({"error": "Not logged in"}), 401

    user = session["user"]
    role = UserRole(user).get_role()
    is_admin = _sees_all(role)

    try:
        summary = Retrieve_Database.get_dashboard_summary(
            staff_email=None if is_admin else user.get("email"),
            is_admin=is_admin,
        )
        approvals = Retrieve_Database.list_approvals(
            staff_email=user.get("email"), is_admin=is_admin
        )
        courses = visible_courses(user)
    except Exception as err:
        return jsonify({"error": f"Could not load dashboard summary: {err}"}), 500

    if role == "basic":  # read-only: no requests or activity
        approvals = []
        summary["activities"] = []
    summary["requests"] = [_approval_to_json(a) for a in approvals]
    summary["unitStatus"] = _unit_status(courses, approvals)
    summary["system"] = {"branch": _current_branch(), "version": APP_VERSION}
    return jsonify(summary)


@dashboard_bp.route("/api/approvals/<int:approval_id>/decision", methods=["POST"])
def api_decide_approval(approval_id):
    """Approve or reject a pending change request from the dashboard."""
    denied = _require_dean()
    if denied:
        return denied

    data = request.get_json(silent=True) or {}
    status = data.get("status")
    reason = str(data.get("reason") or "").strip()[:500]
    if status not in ("Approved", "Rejected"):
        return jsonify({"error": "Choose Approved or Rejected"}), 400
    if status == "Rejected" and not reason:
        return jsonify({"error": "A reason is required to reject a request"}), 400

    try:
        token = Retrieve_Database.get_approval_token(approval_id)
        if not token:
            return jsonify({"error": "Request not found"}), 404
        if not Retrieve_Database.update_approval_status(token, status, reason or None):
            return jsonify({"error": "This request has already been decided"}), 409
        Retrieve_Database.update_email_log_status(token, status, reason or None)
    except Exception as err:
        return jsonify({"error": f"Could not record the decision: {err}"}), 500

    return jsonify({"status": status})


@dashboard_bp.route("/api/courses", methods=["GET"])
def api_get_courses():
    session = _current_session()
    if not session:
        return jsonify({"error": "Not logged in"}), 401

    user = session["user"]

    try:
        courses = visible_courses(user)
    except Exception as err:
        # JSON, not Flask's HTML 500 page: the dashboard reads
        # response.json() to find out WHY it has no courses, and shows
        # that reason instead of a misleading "No courses yet".
        return jsonify({"error": f"Could not reach the database: {err}"}), 500

    return jsonify([_course_to_json(c) for c in courses])


@dashboard_bp.route("/api/courses", methods=["POST"])
def api_create_course():
    denied = _require_admin()
    if denied:
        return denied

    data = request.get_json(silent=True) or {}
    code = (data.get("code") or "").strip()
    name = (data.get("name") or "").strip()
    if not code or not name:
        return jsonify({"error": "code and name are required"}), 400

    try:
        course = Retrieve_Database.create_course(
            code=code,
            name=name,
            semester=data.get("semester", ""),
            start_date=data.get("startDate") or None,
            description=data.get("description", ""),
        )
    except IntegrityError:
        # courses.code is UNIQUE. This is the normal outcome when someone
        # re-imports a file they exported earlier, so it needs a readable
        # message and a 409 — it used to escape as an unhandled
        # IntegrityError and Flask returned a raw HTML 500 page, which
        # the frontend then couldn't even parse to show a reason.
        return jsonify({"error": f"A course with code '{code}' already exists"}), 409
    except Exception as err:
        return jsonify({"error": f"Could not create the course: {err}"}), 500

    return jsonify(_course_to_json(course)), 201


@dashboard_bp.route("/api/courses/<int:course_id>", methods=["PUT"])
def api_update_course(course_id):
    denied = _require_admin()
    if denied:
        return denied

    data = request.get_json(silent=True) or {}
    fields = {}
    if "code" in data:
        fields["code"] = data["code"]
    if "name" in data:
        fields["name"] = data["name"]
    if "semester" in data:
        fields["semester"] = data["semester"]
    if "startDate" in data:
        fields["start_date"] = data["startDate"] or None
    if "description" in data:
        fields["description"] = data["description"]

    try:
        course = Retrieve_Database.update_course(course_id, **fields)
    except IntegrityError:
        return jsonify({"error": f"Another course already uses code '{fields.get('code')}'"}), 409
    except Exception as err:
        return jsonify({"error": f"Could not update the course: {err}"}), 500

    if not course:
        return jsonify({"error": "Course not found"}), 404
    return jsonify(_course_to_json(course))


@dashboard_bp.route("/api/courses/<int:course_id>", methods=["DELETE"])
def api_delete_course(course_id):
    denied = _require_admin()
    if denied:
        return denied

    try:
        deleted = Retrieve_Database.delete_course(course_id)
    except IntegrityError:
        # staff_course_access.course_id is a FOREIGN KEY to this row, so
        # MySQL refuses to delete a course anyone still has access to.
        return jsonify({
            "error": "This course still has staff assigned to it (staff_course_access). "
                     "Remove those assignments first, then delete the course."
        }), 409
    except Exception as err:
        return jsonify({"error": f"Could not delete the course: {err}"}), 500

    if not deleted:
        return jsonify({"error": "Course not found"}), 404
    return jsonify({"deleted": True})


@dashboard_bp.route("/api/courses/export", methods=["GET"])
def api_export_courses():
    """
    Export every course the caller can see as a ZIP containing ONE JSON
    FILE PER COURSE — CS101.json, IT201.json, and so on — rather than a
    single combined file.

    Why a ZIP rather than several downloads: a browser will not let a
    page start a series of downloads on its own. Chrome shows a
    "Download multiple files?" permission prompt and other browsers
    silently drop everything after the first, so "one file per course"
    delivered as separate downloads is unreliable by design. One ZIP is
    a single download that always works, and the user gets the separate
    files as soon as they extract it.

    Each course's JSON includes its unit outline content from the
    `unit_outlines` table when there is one, so an exported file is the
    whole course, not just its dashboard row.
    """
    session = _current_session()
    if not session:
        return jsonify({"error": "Not logged in"}), 401

    user = session["user"]

    try:
        courses = visible_courses(user)
    except Exception as err:
        return jsonify({"error": f"Could not reach the database: {err}"}), 500

    if not courses:
        return jsonify({"error": "There are no courses to export"}), 404

    # Built in memory — these files are small (a few KB each) and this
    # avoids writing temporary files to disk and having to clean them up.
    buffer = io.BytesIO()
    used_names = set()

    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for course in courses:
            payload = _course_to_json(course)

            # Attach the outline content if this unit has been saved.
            # A missing outline is normal (a new course), not an error.
            try:
                outline = Retrieve_Database.get_doc_by_unit_code(course.code)
            except Exception:
                outline = None

            if outline:
                try:
                    payload["outlineData"] = json.loads(outline.content) if outline.content else {}
                except (ValueError, TypeError):
                    payload["outlineDataRaw"] = outline.content
                payload["outlineVersion"] = outline.version
                payload["outlineLastEditedBy"] = outline.last_edited_by
                payload["outlineLastEditedAt"] = (
                    outline.last_edited_at.isoformat() if outline.last_edited_at else None
                )

            archive.writestr(
                _safe_filename(course.code or f"course-{course.id}", used_names),
                json.dumps(payload, indent=2, ensure_ascii=False),
            )

    buffer.seek(0)
    return send_file(
        buffer,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"spi-courses-{datetime.now():%Y-%m-%d}.zip",
    )
