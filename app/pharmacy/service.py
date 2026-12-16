from werkzeug.exceptions import Conflict, NotFound
from psycopg.errors import UniqueViolation

from shared import catalog
from shared.db import get_db, transaction


def dashboard_data(user_id, freshness_hours):
    pharmacy = get_db().execute("""
        SELECT id, name, status
        FROM pharmacies
        WHERE user_id = %s AND status = 'approved'
    """, (user_id,)).fetchone()
    if pharmacy is None:
        return None

    rows = get_db().execute("""
        SELECT i.id, m.brand_name AS medication, m.strength, i.price,
               i.quantity_on_hand, i.quantity_reserved,
               i.quantity_on_hand - i.quantity_reserved AS quantity_available,
               i.last_verified_at,
               i.last_verified_at >= CURRENT_TIMESTAMP - make_interval(hours => %s) AS fresh
        FROM inventory_listings i
        JOIN medications m ON m.id = i.medication_id
        WHERE i.pharmacy_id = %s
        ORDER BY lower(m.brand_name), lower(m.strength), i.id
    """, (freshness_hours, pharmacy["id"])).fetchall()

    return {
        "pharmacy": pharmacy,
        "listings": rows,
        "total_listings": len(rows),
        "quantity_on_hand": sum(row["quantity_on_hand"] for row in rows),
        "quantity_reserved": sum(row["quantity_reserved"] for row in rows),
        "quantity_available": sum(row["quantity_available"] for row in rows),
        "stale_listings": sum(not row["fresh"] for row in rows),
    }


def approved_medications():
    return get_db().execute("""
        SELECT id, brand_name, generic_name, strength, dosage_form
        FROM medications
        WHERE status = 'approved'
        ORDER BY lower(brand_name), lower(strength), id
    """).fetchall()


def add_listing(user_id, medication_id, price, quantity_on_hand):
    with transaction() as connection:
        pharmacy = connection.execute("""
            SELECT id FROM pharmacies WHERE user_id = %s AND status = 'approved' FOR SHARE
        """, (user_id,)).fetchone()
        if pharmacy is None:
            raise NotFound()
        try:
            listing = connection.execute("""
                INSERT INTO inventory_listings
                    (pharmacy_id, medication_id, price, quantity_on_hand, last_verified_at, updated_at)
                SELECT %s, m.id, %s, %s, clock_timestamp(), clock_timestamp()
                FROM medications m
                WHERE m.id = %s AND m.status = 'approved'
                FOR SHARE OF m
                RETURNING id
            """, (pharmacy["id"], price, quantity_on_hand, medication_id)).fetchone()
        except UniqueViolation as error:
            raise Conflict("This medication is already in your inventory.") from error
        if listing is None:
            raise NotFound()
    return listing["id"]


def update_listing(user_id, listing_id, price, quantity_on_hand):
    with transaction() as connection:
        listing = connection.execute("""
            SELECT i.id, i.quantity_reserved
            FROM inventory_listings i
            JOIN pharmacies p ON p.id = i.pharmacy_id
            WHERE i.id = %s AND p.user_id = %s AND p.status = 'approved'
            FOR UPDATE OF i FOR SHARE OF p
        """, (listing_id, user_id)).fetchone()
        if listing is None:
            raise NotFound()
        if quantity_on_hand < listing["quantity_reserved"]:
            raise Conflict("Stock cannot be reduced below the reserved quantity.")
        connection.execute("""
            UPDATE inventory_listings
            SET price = %s, quantity_on_hand = %s,
                last_verified_at = clock_timestamp(), updated_at = clock_timestamp()
            WHERE id = %s
        """, (price, quantity_on_hand, listing["id"]))


def request_medication(user_id, values):
    with transaction() as connection:
        pharmacy = connection.execute("""
            SELECT id FROM pharmacies WHERE user_id = %s AND status = 'approved' FOR SHARE
        """, (user_id,)).fetchone()
        if not pharmacy:
            raise NotFound()
        catalog.lock_catalog(connection)
        return catalog.insert(connection, values, "pending", pharmacy["id"])
