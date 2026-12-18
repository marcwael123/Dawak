import logging
import secrets
import time

import click
from flask import Blueprint, abort, current_app, g, jsonify, request
from flask.cli import with_appcontext
from itsdangerous import BadData, URLSafeTimedSerializer
from pydantic import ValidationError

from agent_contract import Availability, History, Reservation, Search
from reservations import service
from search.routes import search_listings
from shared.db import get_db, transaction

bridge = Blueprint("mcp_bridge", __name__, url_prefix="/internal/mcp")
log = logging.getLogger("gunicorn.error")
MAX_AGE = 86400
LOCKED_PASSWORD = "!"  # Must match the demo seed sentinel.


def signer(salt):
    key = current_app.config["MCP_SIGNING_KEY"]
    if len(key) < 32:
        abort(503)
    return URLSafeTimedSerializer(key, salt=salt)


def mint_token(user_id, scope, ttl):
    return signer("dawak-mcp-token").dumps({
        "sub": user_id, "scope": scope, "exp": int(time.time()) + ttl,
        "nonce": secrets.token_urlsafe(16),
    })


@bridge.before_request
def authenticate():
    prefix, _, raw = request.headers.get("Authorization", "").partition(" ")
    if prefix.lower() != "bearer" or not raw or len(raw) > 2048:
        abort(401)
    try:
        claims = signer("dawak-mcp-token").loads(raw, max_age=MAX_AGE)
    except BadData:
        abort(401)
    if (type(claims.get("sub")) is not int or claims.get("scope") not in ("read", "write")
            or type(claims.get("exp")) is not int or claims["exp"] <= time.time()):
        abort(401)
    user = get_db().execute(
        "SELECT role, password_hash FROM users WHERE id = %s", (claims["sub"],)
    ).fetchone()
    if not user or user["role"] != "patient" or user["password_hash"] == LOCKED_PASSWORD:
        abort(403)
    g.mcp_user = claims["sub"]
    g.mcp_scope = claims["scope"]


@bridge.get("/identity")
def identity():
    return jsonify(user_id=g.mcp_user, scope=g.mcp_scope)


def reserve_once(user, data, freshness):
    with transaction() as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                   (f"dawak:mcp:{user}:{data.idempotency_key}",))
        previous = db.execute("""
            SELECT r.id, r.inventory_listing_id, r.quantity, r.unit_price, r.status
            FROM dawak_mcp.reservation_requests k
            JOIN reservations r ON r.id=k.reservation_id AND r.patient_id=k.patient_id
            WHERE k.patient_id=%s AND k.request_key=%s
        """, (user, data.idempotency_key)).fetchone()
        if previous:
            if (previous["inventory_listing_id"], previous["quantity"]) != (data.listing_id, data.quantity):
                abort(409, description="This request key was already used for a different reservation.")
            return previous
        created = service.create_pending(user, data.listing_id, data.quantity, freshness, data.expected_price)
        if not created:
            abort(409, description="Availability or price changed. Check the listing again.")
        db.execute("""
            INSERT INTO dawak_mcp.reservation_requests (patient_id, request_key, reservation_id)
            VALUES (%s, %s, %s)
        """, (user, data.idempotency_key, created["id"]))
        return db.execute("""
            SELECT id, inventory_listing_id, quantity, unit_price, status
            FROM reservations WHERE id=%s AND patient_id=%s
        """, (created["id"], user)).fetchone()


@bridge.post("/tools/<name>")
def run_tool(name):
    models = {"search_medications": Search, "check_availability": Availability,
              "create_reservation": Reservation, "get_my_reservations": History}
    if name not in models:
        abort(404)
    state = "rejected"
    try:
        if name == "create_reservation" and g.mcp_scope != "write":
            abort(403)
        if request.content_length is None or request.content_length > 4096:
            abort(413)
        try:
            data = models[name].model_validate(request.get_json())
        except ValidationError:
            abort(400)
        freshness = current_app.config["INVENTORY_FRESHNESS_HOURS"]
        if name == "search_medications":
            fields = ("listing_id", "brand_name", "generic_name", "strength", "pharmacy_name",
                      "pharmacy_area", "price", "available_quantity")
            rows = search_listings(data.query, data.area, freshness, limit=10)
            result = {"listings": [{field: row[field] for field in fields} for row in rows]}
        elif name == "check_availability":
            result = service.get_listing(data.listing_id, freshness)
            if result is None:
                abort(404)
        elif name == "get_my_reservations":
            result = {"reservations": service.patient_reservations(g.mcp_user, limit=data.limit)}
        else:
            result = reserve_once(g.mcp_user, data, freshness)
        state = "ok"
        return jsonify(result)
    finally:
        log.info("mcp tool=%s user_id=%s result=%s", name, g.mcp_user, state)


@click.command("issue-mcp-token")
@click.argument("email")
@click.option("--write", is_flag=True, help="Allow creating reservations as this patient.")
@click.option("--seconds", default=3600, type=click.IntRange(60, MAX_AGE))
@with_appcontext
def issue_token(email, write, seconds):
    user = get_db().execute("SELECT id, password_hash FROM users WHERE lower(email)=%s AND role='patient'",
                            (email.strip().lower(),)).fetchone()
    if not user or user["password_hash"] == LOCKED_PASSWORD:
        raise click.ClickException("No matching eligible patient.")
    click.echo(mint_token(user["id"], "write" if write else "read", seconds))
