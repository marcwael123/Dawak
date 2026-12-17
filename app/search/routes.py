from flask import Blueprint, abort, current_app, render_template, request

from shared.areas import normalize_area
from shared.db import get_db

bp = Blueprint("search", __name__)


@bp.get("/")
def home():
    return render_template("search/home.html")


@bp.get("/search")
def index():
    query_text = (request.args.get("q") or "").strip()
    area_filter = normalize_area(request.args.get("area") or "")

    if any("\x00" in value for value in (query_text, area_filter)):
        abort(400, description="Search filters contain invalid characters.")
    freshness_hours = current_app.config["INVENTORY_FRESHNESS_HOURS"]
    db = get_db()

    areas_rows = db.execute(
        """
        SELECT DISTINCT p.area
        FROM pharmacies p
        JOIN inventory_listings il ON il.pharmacy_id = p.id
        JOIN medications m ON m.id = il.medication_id
        WHERE p.status = 'approved'
          AND m.status = 'approved'
          AND il.last_verified_at >= CURRENT_TIMESTAMP - make_interval(hours => %s)
          AND (il.quantity_on_hand - il.quantity_reserved) > 0
          AND p.area IS NOT NULL
          AND btrim(p.area) <> ''
        ORDER BY p.area ASC
        """, (freshness_hours,)
    ).fetchall()
    areas = [row["area"] for row in areas_rows]

    return render_template(
        "search/index.html",
        listings=search_listings(query_text, area_filter, freshness_hours),
        areas=areas,
        query_text=query_text,
        area_filter=area_filter,
        freshness_hours=freshness_hours,
    )


def search_listings(query_text, area_filter, freshness_hours, limit=None):
    sql = """
        SELECT
            il.id AS listing_id,
            m.id AS medication_id,
            m.brand_name,
            m.generic_name,
            m.strength,
            m.dosage_form,
            m.manufacturer,
            m.country_of_origin,
            p.id AS pharmacy_id,
            p.name AS pharmacy_name,
            p.area AS pharmacy_area,
            p.address AS pharmacy_address,
            p.phone AS pharmacy_phone,
            il.price,
            il.quantity_on_hand,
            il.quantity_reserved,
            (il.quantity_on_hand - il.quantity_reserved) AS available_quantity,
            il.last_verified_at,
            il.updated_at
        FROM inventory_listings il
        JOIN medications m ON m.id = il.medication_id
        JOIN pharmacies p ON p.id = il.pharmacy_id
        WHERE m.status = 'approved'
          AND p.status = 'approved'
          AND il.last_verified_at >= CURRENT_TIMESTAMP - make_interval(hours => %s)
          AND (il.quantity_on_hand - il.quantity_reserved) > 0
    """
    params = [freshness_hours]

    if query_text:
        pattern = f"%{query_text}%"
        sql += """
          AND (
              m.brand_name ILIKE %s
              OR m.generic_name ILIKE %s
          )
        """
        params.extend([pattern, pattern])

    area_filter = normalize_area(area_filter)
    if area_filter:
        sql += " AND p.area = %s"
        params.append(area_filter)

    sql += """
        ORDER BY il.last_verified_at DESC, m.brand_name ASC, p.name ASC LIMIT %s
    """

    return get_db().execute(sql, [*params, limit]).fetchall()
