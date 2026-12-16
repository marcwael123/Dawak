# Nadim Sherif — Search Module

This module owns `app/search/`, the templates in `app/templates/search/`, and the search-specific tests in `tests/test_search.py`. It exposes the public landing page and medication discovery flow on top of the shared six-table PostgreSQL schema and request-scoped database lifecycle.

## Routes

| Method and path | Endpoint | Access |
|---|---|---|
| GET `/` | `search.home` | Public. Renders the Dawak landing page and search entry point. |
| GET `/search` | `search.index` | Public. Searches and filters approved, in-stock, freshly verified medication listings by brand or generic name (`q`) and pharmacy area (`area`). |

## Filtering, Freshness, and Stock Rules

Public search queries join `inventory_listings`, `medications`, and `pharmacies` and enforce four visibility constraints in SQL.

- **Approved entities only:** Both `medications.status` and `pharmacies.status` must equal `'approved'`. Pending or rejected medications and pharmacies are excluded.
- **Shared freshness window:** Both queries bind `INVENTORY_FRESHNESS_HOURS` (48 by default). The empty state uses the same setting.
- **Positive available stock:** Available quantity is computed as `il.quantity_on_hand - il.quantity_reserved` and must be greater than `0`.
- **Parameterized text and area filters:** When `q` provided, results match `m.brand_name` or `m.generic_name` case-insensitively via parameterized `ILIKE` patterns. When `area` provided, results filter by exact `p.area`.

## Cross-module handoff

- **Marc Wael, reservations.** Each result row links to url_for('reservations.create', listing_id=item.listing_id) so patients can initiate a reservation directly from an available listing.
- **John George, authentication.** Public search remains accessible to anonymous visitors without requiring login.
- **Philopater Helmy, pharmacy dashboard.** Inventory updates and last_verified_at timestamps control search visibility and freshness.

## Tests and verification

Run the search test suite:

```powershell
$env:PYTHONPATH = 'app'
python -m unittest discover -s tests -p test_search.py -v
```

The combined integration report records the PostgreSQL and rebuilt-image test results. Substring matching prioritizes finding names within the brand or generic name. Leading-wildcard searches do not match the schema's prefix-index query shape. See the [database design](../database-design.md) for the indexing rationale.

Marc and Codex fixed freshness configuration and malformed-input handling during final integration. See the [integration report](../final-application-integration.md) for the attribution and cloud limitations.
