"""Validation and duplicate checks for pharmacy requests and admin writes."""
from werkzeug.exceptions import BadRequest, Conflict


FIELDS = {
    "brand_name": ("Brand name", 150), "generic_name": ("Generic name", 150),
    "strength": ("Strength", 50), "dosage_form": ("Dosage form", 50),
    "manufacturer": ("Manufacturer", 150), "country_of_origin": ("Country of origin", 100),
}
_COLUMNS = ", ".join(FIELDS)
_MATCH = " AND ".join(f"lower(btrim({name})) = lower(%s)" for name in FIELDS)


def values_from(form):
    values = []
    for name, (label, maximum) in FIELDS.items():
        value = form.get(name, "").strip()
        if not value or len(value) > maximum or not value.isprintable():
            raise BadRequest(f"{label} is required and must have at most {maximum} characters.")
        values.append(value)
    return tuple(values)


def lock_catalog(connection):
    # Serialize the check and write across both modules without a schema migration.
    connection.execute("SELECT pg_advisory_xact_lock(363, 1)")


def check_duplicate(connection, values, exclude_id=0, *, approved_only=False):
    statuses = ("approved", "suspended") if approved_only else ("approved", "suspended", "pending")
    if connection.execute(f"""
        SELECT 1 FROM medications WHERE {_MATCH} AND id <> %s
          AND status = ANY(%s) LIMIT 1
    """, (*values, exclude_id, list(statuses))).fetchone():
        raise Conflict("A matching catalog entry or active request already exists.")


def insert(connection, values, status, pharmacy_id=None):
    check_duplicate(connection, values)
    return connection.execute(f"""
        INSERT INTO medications ({_COLUMNS}, status, requested_by_pharmacy_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
    """, (*values, status, pharmacy_id)).fetchone()["id"]
