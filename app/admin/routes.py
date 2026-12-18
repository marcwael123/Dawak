from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from werkzeug.exceptions import ServiceUnavailable

from shared import catalog
from shared.document_storage import get_storage
from shared.security import role_required

from . import service


bp = Blueprint("admin", __name__)


def identifier(value):
    if not 0 < value <= 2**63 - 1:
        abort(404)
    return value


def status_filter(allowed):
    value = request.args.get("status", "")
    if value and value not in allowed:
        abort(400, description="Choose a valid status.")
    return value


def storage_call(operation, key, version):
    try:
        return getattr(get_storage(), operation)(key, version)
    except Exception:
        raise ServiceUnavailable("The verification document is temporarily unavailable.") from None


@bp.get("/admin")
@role_required("admin")
def dashboard():
    return render_template("admin/dashboard.html", counts=service.overview())


@bp.get("/admin/pharmacies")
@role_required("admin")
def pharmacies():
    status = status_filter(service.PHARMACY_STATUSES)
    return render_template("admin/pharmacies.html", rows=service.pharmacies(status),
                           status=status, statuses=service.PHARMACY_STATUSES)


@bp.get("/admin/pharmacies/<int:pharmacy_id>")
@role_required("admin")
def pharmacy(pharmacy_id):
    row, documents = service.pharmacy(identifier(pharmacy_id))
    return render_template("admin/pharmacy.html", pharmacy=row, documents=documents)


@bp.get("/admin/pharmacies/<int:pharmacy_id>/documents/<int:document_id>")
@role_required("admin")
def pharmacy_document(pharmacy_id, document_id):
    row = service.document(identifier(pharmacy_id), identifier(document_id))
    url = storage_call("presign", row["s3_object_key"], row["s3_version_id"])
    response = redirect(url, code=303)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@bp.post("/admin/pharmacies/<int:pharmacy_id>/status")
@role_required("admin")
def pharmacy_status(pharmacy_id):
    pharmacy_id = identifier(pharmacy_id)
    reviewed = request.form.get("reviewed_document", "")
    if reviewed and (len(reviewed) > 19 or not reviewed.isascii() or not reviewed.isdecimal()):
        abort(400, description="Invalid verification document.")
    service.change_pharmacy(pharmacy_id, request.form.get("action"),
                            identifier(int(reviewed)) if reviewed else None,
                            lambda key, version: storage_call("verify_version", key, version))
    flash("Pharmacy status updated.")
    return redirect(url_for(".pharmacy", pharmacy_id=pharmacy_id), code=303)


@bp.get("/admin/medications")
@role_required("admin")
def medications():
    status = status_filter(service.MEDICATION_STATUSES)
    term = request.args.get("q", "").strip()
    if len(term) > 150 or "\x00" in term:
        abort(400, description="Invalid medication search.")
    return render_template("admin/medications.html", rows=service.medications(status, term),
                           status=status, statuses=service.MEDICATION_STATUSES, term=term)


@bp.route("/admin/medications/new", methods=["GET", "POST"])
@role_required("admin")
def add_medication():
    if request.method == "POST":
        medication_id = service.create_medication(catalog.values_from(request.form))
        flash("Approved medication added.")
        return redirect(url_for(".medication", medication_id=medication_id), code=303)
    return render_template("admin/medication.html", medication=None, fields=catalog.FIELDS)


@bp.route("/admin/medications/<int:medication_id>", methods=["GET", "POST"])
@role_required("admin")
def medication(medication_id):
    medication_id = identifier(medication_id)
    if request.method == "POST":
        service.edit_medication(medication_id, catalog.values_from(request.form))
        flash("Medication details updated.")
        return redirect(url_for(".medication", medication_id=medication_id), code=303)
    return render_template("admin/medication.html", medication=service.medication(medication_id),
                           fields=catalog.FIELDS)


@bp.post("/admin/medications/<int:medication_id>/status")
@role_required("admin")
def medication_status(medication_id):
    medication_id = identifier(medication_id)
    service.change_medication(medication_id, request.form.get("action"))
    flash("Medication status updated.")
    return redirect(url_for(".medication", medication_id=medication_id), code=303)
