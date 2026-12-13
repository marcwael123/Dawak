# Marc Wael — Reservations Module

This module owns `app/reservations/`, the templates in `app/templates/reservations/`, and the reservation-specific tests. It uses the existing six-table schema, shared Flask session and role checks, connection lifecycle, and CSRF protection.

## Routes

| Method and path | Endpoint | Access |
|---|---|---|
| GET `/reservations` | `reservations.index` | Patient. Lists the signed-in patient's reservations. |
| GET and POST `/reservations/new/<int:listing_id>` | `reservations.create` | Patient. Shows the selected listing. POST accepts `quantity` and `_csrf_token`. |
| GET `/reservations/manage` | `reservations.manage` | Pharmacy. Lists reservations at the signed-in user's pharmacy. |
| POST `/reservations/manage/<int:reservation_id>/<action>` | `reservations.transition` | Pharmacy. Accepts `confirm`, `reject`, or `complete`, with `_csrf_token` in the form. |

Invalid quantities return HTTP 400. When stock or freshness prevents creation, the form returns HTTP 409 with a message. Unknown, unapproved, or inaccessible listings return HTTP 404 on the reservation form. Management actions against another pharmacy's reservation return HTTP 404. For an owned reservation, successful transitions and conflicts redirect to the management page with feedback.

## Cross-module handoff

- **John George, authentication.** After verifying credentials, call `shared.security.sign_in(user_id)`. The module reads the database identity through `get_current_user()` and uses `role_required("patient")` or `role_required("pharmacy")`. Anonymous users get HTTP 401 and the shared error page links to `auth.login` at GET `/login`. Use `url_for("reservations.index")` if the signed-in patient needs a link to their reservations.
- **Nadim Sherif, search.** Use `url_for("reservations.create", listing_id=listing.id)` for a Reserve link from an inventory listing. The route takes the inventory listing ID. Its POST reads the price from PostgreSQL and revalidates the requested quantity, approvals, freshness, and stock.
- **Philopater Helmy, pharmacy dashboard.** Link to `url_for("reservations.manage")`. The Reservations Module owns the action forms and derives the pharmacy through `pharmacies.user_id`. Each action checks that the targeted reservation belongs to that pharmacy.

## Inventory and price

Available stock is on hand minus reserved. A pending request records the quantity and current unit price in one SQL statement and leaves inventory alone. A pharmacy can reject a pending request without adjusting inventory. A confirmation locks the reservation and listing, checks pharmacy and medication approval and the configured freshness window, and reserves the quantity only if stock is still available. A stock conflict leaves the reservation pending. Completion consumes the stock already allocated to a confirmed reservation by subtracting the quantity from on-hand and reserved in the same transaction as the status update. Price and original quantity stay fixed throughout the workflow. The display uses quantity multiplied by its stored price.

## Tests and deployment

Run the complete suite with `DAWAK_TEST_DATABASE=1`, `PYTHONPATH` pointing to `app/`, and the database environment pointing to a dedicated test database initialized with `database/schema.sql` and `database/seed.sql`:

```sh
python -m unittest discover -s tests -v
```

The reservation tests create and remove their own synthetic records and use separate Flask clients for concurrent requests. The shared test client can establish a signed test session while the sign-in module is in development. Docker image packaging and HTTPS deployment verification remain part of the shared hands-on work described in the [application foundation guide](../application-foundation.md).
