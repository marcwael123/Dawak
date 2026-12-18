"""Opt-in smoke tests against a disposable Dawak dataset. Never print credentials."""
import concurrent.futures
import json
import os
import secrets
import ssl
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ORIGIN = os.environ["DAWAK_MCP_TEST_ORIGIN"].rstrip("/")
SSL = ssl.create_default_context(cafile=os.environ["DAWAK_MCP_TEST_CERT"])
TOKENS = {name: os.environ[f"DAWAK_MCP_TEST_{name.upper()}"] for name in ("read", "write", "other")}


def request(method, params=None, token=None, path="/mcp", origin=None):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                       "params": params or {}}).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               "MCP-Protocol-Version": "2025-11-25"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if origin:
        headers["Origin"] = origin
    try:
        with urlopen(Request(ORIGIN + path, body, headers), context=SSL, timeout=12) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, {}


def tool(token, name, **args):
    code, response = request("tools/call", {"name": name, "arguments": args}, TOKENS[token])
    assert code == 200, code
    return response["result"]


assert request("tools/list")[0] == 401
assert request("tools/list", token="invalid")[0] == 401
assert request("tools/list", token=TOKENS["read"], origin="https://untrusted.example")[0] == 403
assert request("tools/list", token=TOKENS["read"], path="/internal/mcp/identity")[0] == 404
status, initialized = request("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                            "clientInfo": {"name": "dawak-smoke", "version": "1"}}, TOKENS["read"])
assert status == 200 and initialized["result"]["serverInfo"]["name"] == "Dawak"
status, listing = request("tools/list", token=TOKENS["read"])
assert status == 200
assert {t["name"] for t in listing["result"]["tools"]} == {
    "search_medications", "check_availability", "create_reservation", "get_my_reservations"}
assert all(t["inputSchema"]["type"] == "object" for t in listing["result"]["tools"])
selected = tool("read", "search_medications", query="Feverelle")["structuredContent"]["listings"][0]
listing_id = selected["listing_id"]
quote = tool("read", "check_availability", listing_id=listing_id)["structuredContent"]
assert quote["fresh"] and quote["available"] > 0
assert tool("read", "check_availability", listing_id=-1)["isError"]
key = secrets.token_urlsafe(24)
args = dict(listing_id=listing_id, quantity=1, idempotency_key=key)
assert tool("read", "create_reservation", **args)["isError"]
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    results = list(pool.map(lambda _: tool("write", "create_reservation", **args), range(2)))
ids = [value["structuredContent"]["id"] for value in results]
assert ids[0] == ids[1]
assert tool("write", "create_reservation", **{**args, "quantity": 2})["isError"]
owner = tool("write", "get_my_reservations")["structuredContent"]["reservations"]
other = tool("other", "get_my_reservations")["structuredContent"]["reservations"]
assert sum(row["id"] == ids[0] for row in owner) == 1
assert all(row["id"] != ids[0] for row in other)
print("MCP HTTPS protocol, four typed tools, missing/invalid bearer and foreign Origin denial, private path isolation, "
      "input checks, read-only scope, concurrent replay, key conflict and patient ownership passed.")
