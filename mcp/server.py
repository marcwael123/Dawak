import os
from contextvars import ContextVar
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from agent_contract import HistoryLimit, Key, ListingID, Price, Quantity, Query

mcp = FastMCP("Dawak", stateless_http=True, json_response=True,
              transport_security=TransportSecuritySettings(
                  enable_dns_rebinding_protection=True, allowed_hosts=["mcp:8000"],
                  allowed_origins=[os.environ["MCP_PUBLIC_ORIGIN"]] if os.getenv("MCP_PUBLIC_ORIGIN") else []))
credentials = ContextVar("credentials")
bridge = "http://web:5000/internal/mcp"
read = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
write = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)


async def invoke(name, **arguments):
    bearer, scope = credentials.get()
    if name == "create_reservation" and scope != "write":
        raise ToolError("This credential is read-only.")
    try:
        async with httpx.AsyncClient(timeout=6, trust_env=False) as client:
            response = await client.post(f"{bridge}/tools/{name}", json=arguments,
                                         headers={"Authorization": bearer, "Host": "127.0.0.1"})
    except httpx.HTTPError:
        raise ToolError("Dawak is temporarily unavailable.") from None
    if response.status_code != 200:
        errors = {400: "Invalid tool arguments.", 401: "Authentication expired.",
                  403: "Action forbidden.", 404: "Listing not found.",
                  409: "Request key conflict or availability or price changed."}
        raise ToolError(errors.get(response.status_code, "Dawak is temporarily unavailable."))
    return response.json()


@mcp.tool(annotations=read, structured_output=True)
async def search_medications(query: Query, area: Query = "") -> dict[str, Any]:
    """Search currently available medication at approved pharmacies. Returns up to ten listings."""
    return await invoke("search_medications", query=query, area=area)


@mcp.tool(annotations=read, structured_output=True)
async def check_availability(listing_id: ListingID) -> dict[str, Any]:
    """Check a listing's current stock, freshness, pharmacy and unit price."""
    return await invoke("check_availability", listing_id=listing_id)


@mcp.tool(annotations=write, structured_output=True)
async def create_reservation(listing_id: ListingID, quantity: Quantity, idempotency_key: Key,
                             expected_price: Price | None = None) -> dict[str, Any]:
    """Create a pending reservation for the authenticated patient. Reuse the request key on retries."""
    return await invoke("create_reservation", listing_id=listing_id, quantity=quantity,
                        idempotency_key=idempotency_key, expected_price=expected_price)


@mcp.tool(annotations=read, structured_output=True)
async def get_my_reservations(limit: HistoryLimit = 10) -> dict[str, Any]:
    """List only the authenticated patient's most recent reservations (limit 1 to 20)."""
    return await invoke("get_my_reservations", limit=limit)


asgi = mcp.streamable_http_app()


async def application(scope, receive, send):
    if scope["type"] != "http":
        return await asgi(scope, receive, send)
    if scope["path"] == "/health" and scope["method"] == "GET":
        return await JSONResponse({"status": "ok"})(scope, receive, send)
    if scope["path"] != "/mcp":
        return await JSONResponse({"error": "Not found"}, 404)(scope, receive, send)
    headers = Headers(scope=scope)
    values = headers.getlist("authorization")
    response = None
    if len(values) == 1 and values[0].lower().startswith("bearer ") and len(values[0]) <= 2055:
        try:
            async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
                response = await client.get(f"{bridge}/identity",
                                            headers={"Authorization": values[0], "Host": "127.0.0.1"})
        except httpx.HTTPError:
            return await JSONResponse({"error": "Unavailable"}, 503)(scope, receive, send)
    if response is None or response.status_code != 200:
        status = 401 if response is None or response.status_code == 401 else (403 if response.status_code == 403 else 503)
        return await JSONResponse({"error": "Access denied"}, status,
                                  headers={"WWW-Authenticate": "Bearer"} if status == 401 else {})(scope, receive, send)
    token = credentials.set((values[0], response.json()["scope"]))
    try:
        await asgi(scope, receive, send)
    finally:
        credentials.reset(token)
