from flask import Blueprint, render_template

from shared.security import role_required


bp = Blueprint("reservations", __name__)


@bp.get("/reservations")
@role_required("patient")
def index():
    return render_template("reservations/index.html")
