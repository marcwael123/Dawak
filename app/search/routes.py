from flask import Blueprint, render_template


bp = Blueprint("search", __name__)


@bp.get("/")
def home():
    return render_template("search/home.html")


@bp.get("/search")
def index():
    return render_template("search/index.html")
