from flask import Blueprint, render_template

from shared.security import role_required


bp = Blueprint("admin", __name__)


@bp.get("/admin")
@role_required("admin")
def dashboard():
    return render_template("admin/dashboard.html")
