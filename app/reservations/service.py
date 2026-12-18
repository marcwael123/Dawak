from werkzeug.exceptions import Conflict, NotFound

from shared.db import get_db, transaction


def get_listing(listing_id, freshness_hours):
    return get_db().execute("""
        SELECT i.id, i.price, i.quantity_on_hand - i.quantity_reserved AS available,
               i.last_verified_at >= CURRENT_TIMESTAMP - make_interval(hours => %s) AS fresh,
               m.brand_name AS medication, m.strength, p.name AS pharmacy
        FROM inventory_listings i
        JOIN medications m ON m.id = i.medication_id
        JOIN pharmacies p ON p.id = i.pharmacy_id
        WHERE i.id = %s AND m.status = 'approved' AND p.status = 'approved'
    """, (freshness_hours, listing_id)).fetchone()


def patient_reservations(patient_id, limit=None):
    return get_db().execute("""
        SELECT r.id, r.quantity, r.unit_price, r.quantity * r.unit_price AS total,
               r.created_at, r.status, m.brand_name AS medication, m.strength,
               p.name AS pharmacy
        FROM reservations r
        JOIN inventory_listings i ON i.id = r.inventory_listing_id
        JOIN medications m ON m.id = i.medication_id
        JOIN pharmacies p ON p.id = i.pharmacy_id
        WHERE r.patient_id = %s
        ORDER BY r.created_at DESC, r.id DESC LIMIT %s
    """, (patient_id, limit)).fetchall()


def pharmacy_reservations(user_id):
    return get_db().execute("""
        SELECT r.id, r.quantity, r.unit_price, r.quantity * r.unit_price AS total,
               r.created_at, r.status, m.brand_name AS medication, m.strength,
               u.full_name AS patient
        FROM reservations r
        JOIN inventory_listings i ON i.id = r.inventory_listing_id
        JOIN medications m ON m.id = i.medication_id
        JOIN pharmacies p ON p.id = i.pharmacy_id
        JOIN users u ON u.id = r.patient_id
        WHERE p.user_id = %s
        ORDER BY r.created_at DESC, r.id DESC
    """, (user_id,)).fetchall()


def create_pending(patient_id, listing_id, quantity, freshness_hours, expected_price=None):
    # One statement reads the current price and inserts the reservation.
    return get_db().execute("""
        INSERT INTO reservations (patient_id, inventory_listing_id, quantity, unit_price)
        SELECT %s, i.id, %s, i.price
        FROM inventory_listings i
        JOIN medications m ON m.id = i.medication_id
        JOIN pharmacies p ON p.id = i.pharmacy_id
        WHERE i.id = %s AND m.status = 'approved' AND p.status = 'approved'
          AND i.last_verified_at >= CURRENT_TIMESTAMP - make_interval(hours => %s)
          AND i.quantity_on_hand - i.quantity_reserved >= %s
          AND (%s::numeric IS NULL OR i.price = %s::numeric)
        RETURNING id
    """, (patient_id, quantity, listing_id, freshness_hours, quantity, expected_price, expected_price)).fetchone()


def transition(reservation_id, user_id, action, freshness_hours):
    transitions = {
        "confirm": ("pending", "confirmed"),
        "reject": ("pending", "rejected"),
        "complete": ("confirmed", "completed"),
    }
    if action not in transitions:
        raise NotFound()
    expected, next_status = transitions[action]

    with transaction() as connection:
        # Lock the reservation first on every path so duplicate requests serialize.
        reservation = connection.execute("""
            SELECT r.status, r.quantity, r.inventory_listing_id
            FROM reservations r
            JOIN inventory_listings i ON i.id = r.inventory_listing_id
            JOIN pharmacies p ON p.id = i.pharmacy_id
            WHERE r.id = %s AND p.user_id = %s
            FOR UPDATE OF r
        """, (reservation_id, user_id)).fetchone()
        if reservation is None:
            raise NotFound()

        listing_id = reservation["inventory_listing_id"]
        listing = connection.execute("""
            SELECT i.quantity_on_hand - i.quantity_reserved AS available,
                   p.status AS pharmacy_status, m.status AS medication_status
            FROM inventory_listings i
            JOIN pharmacies p ON p.id = i.pharmacy_id
            JOIN medications m ON m.id = i.medication_id
            WHERE i.id = %s AND p.user_id = %s
            FOR UPDATE OF i FOR SHARE OF p, m
        """, (listing_id, user_id)).fetchone()
        if listing is None:
            raise NotFound()
        if listing["pharmacy_status"] != "approved":
            raise Conflict("Only approved pharmacies can manage reservations.")
        if reservation["status"] != expected:
            raise Conflict(f"Only {expected} reservations can be {next_status}.")

        quantity = reservation["quantity"]
        if action == "confirm":
            if listing["medication_status"] != "approved":
                raise Conflict("The medication is no longer approved. The reservation is still pending.")
            if listing["available"] < quantity:
                raise Conflict("Insufficient available stock. The reservation is still pending.")
            updated = connection.execute("""
                UPDATE inventory_listings
                SET quantity_reserved = quantity_reserved + %s, updated_at = clock_timestamp()
                WHERE id = %s AND quantity_on_hand - quantity_reserved >= %s
                  AND last_verified_at >= clock_timestamp() - make_interval(hours => %s)
            """, (quantity, listing_id, quantity, freshness_hours))
            if updated.rowcount != 1:
                raise Conflict("Verify the inventory before confirming. The reservation is still pending.")
        elif action == "complete":
            updated = connection.execute("""
                UPDATE inventory_listings
                SET quantity_on_hand = quantity_on_hand - %s,
                    quantity_reserved = quantity_reserved - %s,
                    updated_at = clock_timestamp()
                WHERE id = %s AND quantity_on_hand >= %s AND quantity_reserved >= %s
            """, (quantity, quantity, listing_id, quantity, quantity))
            if updated.rowcount != 1:
                raise Conflict("Reserved stock is inconsistent. The reservation is still confirmed.")

        connection.execute("""
            UPDATE reservations SET status = %s, updated_at = clock_timestamp()
            WHERE id = %s
        """, (next_status, reservation_id))
    return next_status
