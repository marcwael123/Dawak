from flask import Blueprint, render_template

from shared.security import role_required


bp = Blueprint("pharmacy", __name__)


@bp.get("/pharmacy")
@role_required("pharmacy")
def dashboard():
    return render_template("pharmacy/dashboard.html")
