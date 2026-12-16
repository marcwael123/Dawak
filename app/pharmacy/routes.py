import re

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from werkzeug.exceptions import Conflict, NotFound

from shared import catalog

from shared.security import get_current_user, role_required

from . import service


bp = Blueprint("pharmacy", __name__)


@bp.get("/pharmacy")
@role_required("pharmacy")
def dashboard():
    user_id = get_current_user()["id"]
    dashboard_data = service.dashboard_data(user_id, current_app.config["INVENTORY_FRESHNESS_HOURS"])
    if dashboard_data is None:
        raise NotFound()
    return render_template("pharmacy/dashboard.html", dashboard=dashboard_data,
                           medications=service.approved_medications(), fields=catalog.FIELDS)


@bp.post("/pharmacy/medication-requests")
@role_required("pharmacy")
def request_medication():
    service.request_medication(get_current_user()["id"], catalog.values_from(request.form))
    flash("Medication request submitted for administrator review.")
    return redirect(url_for("pharmacy.dashboard"), code=303)


def _inventory_values():
    medication_value = request.form.get("medication_id", "").strip()
    price_value = request.form.get("price", "").strip()
    quantity_value = request.form.get("quantity_on_hand", "").strip()
    try:
        medication_id = int(medication_value) if medication_value.isascii() and medication_value.isdecimal() else 0
        quantity = int(quantity_value) if quantity_value.isascii() and quantity_value.isdecimal() else -1
    except ValueError:
        medication_id, quantity = 0, -1
    if not 0 < medication_id <= 2**63 - 1:
        raise ValueError("Choose a valid medication.")
    if not 0 <= quantity <= 2**31 - 1:
        raise ValueError("Enter a non-negative whole number for physical stock.")
    if not re.fullmatch(r"(?:0|[0-9]{1,8})(?:\.[0-9]{1,2})?", price_value):
        raise ValueError("Enter a non-negative price with up to two decimal places.")
    return medication_id, price_value, quantity


@bp.post("/pharmacy/inventory")
@role_required("pharmacy")
def add_inventory():
    try:
        medication_id, price, quantity = _inventory_values()
        service.add_listing(get_current_user()["id"], medication_id, price, quantity)
    except ValueError as error:
        flash(str(error), "error")
    except Conflict as error:
        flash(error.description, "error")
    except NotFound:
        flash("The pharmacy profile or approved medication was not found.", "error")
    else:
        flash("Medication added to inventory.")
    return redirect(url_for("pharmacy.dashboard"), code=303)


@bp.post("/pharmacy/inventory/<int:listing_id>")
@role_required("pharmacy")
def update_inventory(listing_id):
    try:
        if not 0 < listing_id <= 2**63 - 1:
            raise NotFound()
        price_value = request.form.get("price", "").strip()
        quantity_value = request.form.get("quantity_on_hand", "").strip()
        if not re.fullmatch(r"(?:0|[0-9]{1,8})(?:\.[0-9]{1,2})?", price_value):
            raise ValueError("Enter a non-negative price with up to two decimal places.")
        if not quantity_value.isascii() or not quantity_value.isdecimal():
            raise ValueError("Enter a non-negative whole number for physical stock.")
        quantity = int(quantity_value)
        if quantity > 2**31 - 1:
            raise ValueError("Physical stock is too large.")
        service.update_listing(get_current_user()["id"], listing_id, price_value, quantity)
    except ValueError as error:
        flash(str(error), "error")
    except Conflict as error:
        flash(error.description, "error")
    except NotFound:
        flash("Inventory listing was not found.", "error")
    else:
        flash("Inventory updated and verified.")
    return redirect(url_for("pharmacy.dashboard"), code=303)
