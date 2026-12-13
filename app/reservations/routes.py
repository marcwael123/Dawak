from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from werkzeug.exceptions import Conflict

from shared.security import get_current_user, role_required

from . import service


bp = Blueprint("reservations", __name__)


@bp.get("/reservations")
@role_required("patient")
def index():
    reservations = service.patient_reservations(get_current_user()["id"])
    return render_template("reservations/index.html", reservations=reservations)


@bp.route("/reservations/new/<int:listing_id>", methods=["GET", "POST"])
@role_required("patient")
def create(listing_id):
    if not 0 < listing_id <= 2**63 - 1:
        abort(404)
    freshness_hours = current_app.config["INVENTORY_FRESHNESS_HOURS"]
    listing = service.get_listing(listing_id, freshness_hours)
    if listing is None:
        abort(404)

    error = None
    value = ""
    status = 200
    if request.method == "POST":
        value = request.form.get("quantity", "").strip()
        try:
            quantity = int(value) if value.isascii() and value.isdecimal() else 0
        except ValueError:
            quantity = 0
        if not 0 < quantity <= 2**31 - 1:
            error, status = "Enter a positive whole number.", 400
        elif not listing["fresh"]:
            error, status = "The pharmacy needs to verify this inventory before you can reserve it.", 409
        elif quantity > listing["available"]:
            error, status = "Insufficient available stock for that quantity.", 409
        elif service.create_pending(get_current_user()["id"], listing_id, quantity, freshness_hours):
            flash("Reservation requested. It is pending pharmacy confirmation.")
            return redirect(url_for(".index"), code=303)
        else:
            listing = service.get_listing(listing_id, freshness_hours)
            if listing is None:
                abort(404)
            error, status = "Stock or inventory verification changed. Review the listing and try again.", 409

    return render_template("reservations/create.html", listing=listing, value=value, error=error), status


@bp.get("/reservations/manage")
@role_required("pharmacy")
def manage():
    rows = service.pharmacy_reservations(get_current_user()["id"])
    return render_template("reservations/manage.html", reservations=rows)


@bp.post("/reservations/manage/<int:reservation_id>/<action>")
@role_required("pharmacy")
def transition(reservation_id, action):
    if not 0 < reservation_id <= 2**63 - 1:
        abort(404)
    try:
        status = service.transition(
            reservation_id, get_current_user()["id"], action,
            current_app.config["INVENTORY_FRESHNESS_HOURS"],
        )
    except Conflict as error:
        flash(error.description, "error")
    else:
        flash(f"Reservation {status}.")
    return redirect(url_for(".manage"), code=303)
