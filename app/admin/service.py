from werkzeug.exceptions import Conflict, NotFound

from shared import catalog
from shared.db import get_db, transaction


PHARMACY_STATUSES = ("pending", "approved", "rejected", "suspended")
MEDICATION_STATUSES = PHARMACY_STATUSES


def overview():
    db = get_db()
    pharmacies = db.execute("SELECT status, count(*) AS total FROM pharmacies GROUP BY status").fetchall()
    medications = db.execute("SELECT status, count(*) AS total FROM medications GROUP BY status").fetchall()
    pharmacy_counts = {row["status"]: row["total"] for row in pharmacies}
    medication_counts = {row["status"]: row["total"] for row in medications}
    return [
        ("Pending pharmacy applications", pharmacy_counts.get("pending", 0)),
        ("Approved pharmacies", pharmacy_counts.get("approved", 0)),
        ("Rejected or suspended pharmacies", pharmacy_counts.get("rejected", 0) + pharmacy_counts.get("suspended", 0)),
        ("Approved medications", medication_counts.get("approved", 0)),
        ("Pending medication requests", medication_counts.get("pending", 0)),
    ]


def pharmacies(status):
    return get_db().execute("""
        SELECT id, name, area, status FROM pharmacies
        WHERE (%s = '' OR status = %s) ORDER BY name, id
    """, (status, status)).fetchall()


def pharmacy(id):
    db = get_db()
    row = db.execute("""
        SELECT p.*, u.full_name, u.email FROM pharmacies p JOIN users u ON u.id = p.user_id
        WHERE p.id = %s
    """, (id,)).fetchone()
    if row is None:
        raise NotFound()
    docs = db.execute("""
        SELECT id, document_type, s3_object_key, s3_version_id, uploaded_at
        FROM pharmacy_documents WHERE pharmacy_id = %s ORDER BY uploaded_at DESC, id DESC
    """, (id,)).fetchall()
    return row, docs


def document(pharmacy_id, document_id):
    result = get_db().execute("""
        SELECT s3_object_key, s3_version_id FROM pharmacy_documents
        WHERE pharmacy_id = %s AND id = %s AND document_type = 'verification'
    """, (pharmacy_id, document_id)).fetchone()
    if not result:
        raise NotFound()
    return result


def change_pharmacy(id, action, review_document, verify):
    transitions = {"approve": ("pending", "approved"), "reject": ("pending", "rejected"),
                   "suspend": ("approved", "suspended")}
    if action not in transitions:
        raise NotFound()
    before, after = transitions[action]
    with transaction() as connection:
        row = connection.execute("SELECT status FROM pharmacies WHERE id = %s FOR UPDATE", (id,)).fetchone()
        if row is None:
            raise NotFound()
        if row["status"] != before:
            raise Conflict("This pharmacy cannot make the requested status transition.")
        if action == "approve":
            if review_document is None:
                raise Conflict("Confirm review of a verification document before approving.")
            # Verification references are immutable to the runtime role.
            row = connection.execute("""
                SELECT s3_object_key, s3_version_id FROM pharmacy_documents
                WHERE pharmacy_id = %s AND id = %s AND document_type = 'verification'
            """, (id, review_document)).fetchone()
            if not row:
                raise Conflict("Select a verification document from this pharmacy application.")
            verify(row["s3_object_key"], row["s3_version_id"])
        connection.execute("UPDATE pharmacies SET status = %s WHERE id = %s", (after, id))


def medications(status, term):
    pattern = f"%{term}%"
    return get_db().execute("""
        SELECT m.*, p.name AS requester FROM medications m
        LEFT JOIN pharmacies p ON p.id = m.requested_by_pharmacy_id
        WHERE (%s = '' OR m.status = %s) AND (m.brand_name ILIKE %s OR m.generic_name ILIKE %s)
        ORDER BY m.brand_name, m.id
    """, (status, status, pattern, pattern)).fetchall()


def medication(id):
    row = get_db().execute("""
        SELECT m.*, p.name AS requester FROM medications m
        LEFT JOIN pharmacies p ON p.id = m.requested_by_pharmacy_id WHERE m.id = %s
    """, (id,)).fetchone()
    if row is None:
        raise NotFound()
    return row


def create_medication(values):
    with transaction() as connection:
        catalog.lock_catalog(connection)
        return catalog.insert(connection, values, "approved")


def edit_medication(id, values):
    with transaction() as connection:
        catalog.lock_catalog(connection)
        if connection.execute("SELECT id FROM medications WHERE id = %s FOR UPDATE", (id,)).fetchone() is None:
            raise NotFound()
        catalog.check_duplicate(connection, values, id)
        connection.execute("""
            UPDATE medications SET brand_name=%s, generic_name=%s, strength=%s, dosage_form=%s,
                   manufacturer=%s, country_of_origin=%s WHERE id=%s
        """, (*values, id))


def change_medication(id, action):
    transitions = {"approve": ("pending", "approved"), "reject": ("pending", "rejected"),
                   "suspend": ("approved", "suspended"), "restore": ("suspended", "approved")}
    if action not in transitions:
        raise NotFound()
    before, after = transitions[action]
    with transaction() as connection:
        catalog.lock_catalog(connection)
        row = connection.execute("SELECT * FROM medications WHERE id = %s FOR UPDATE", (id,)).fetchone()
        if row is None:
            raise NotFound()
        if row["status"] != before:
            raise Conflict("This medication cannot make the requested status transition.")
        if after == "approved":
            catalog.check_duplicate(connection, tuple(row[field] for field in catalog.FIELDS), id, approved_only=True)
        connection.execute("UPDATE medications SET status = %s WHERE id = %s", (after, id))
