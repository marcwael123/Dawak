# Dawak MCP bonus

The optional stack extends Dawak with an authenticated Streamable HTTP MCP server and an in-application patient assistant. The core Compose stack runs independently. The [official course guide](#grading-and-demo) describes the remote demonstration required for final acceptance.

## Architecture

~~~mermaid
flowchart LR
  Browser -->|HTTPS session and CSRF| Edge
  Claude -->|HTTPS bearer| Edge
  Codex -->|HTTPS bearer| Edge
  subgraph EC2[EC2 and security group]
    Edge[Nginx port 443] -->|Site requests| Flask[Gunicorn and Flask]
    Edge -->|Exact /mcp| MCP[Official MCP SDK on private bridge]
    Flask -->|Discover and call| MCP
    MCP -->|Bearer to private Flask API| Flask
    Flask -->|Runtime DB credentials| DB[(PostgreSQL and EBS)]
  end
    Flask -->|Official Gemini SDK or compatible provider| Model[Approved local or hosted model]
~~~

Flask validates bearer credentials on every MCP request and revalidates the patient role. The MCP container has no database credentials or database network access. Browser actions use the existing signed session and CSRF protection. The patient must approve the quoted listing, quantity and price in a separate form. The confirmation is signed, bound to the user and session, and expires after five minutes. The model gets a read-only credential through the application's MCP client, which is never sent to the model provider. Tool results are labeled as untrusted data. The model cannot execute a write, and its reply is rendered as escaped text.

The optional schema `dawak_mcp` holds an idempotency ledger. The existing six tables stay in `public`. A transaction and advisory lock serialize same-user retries, while the reservation service rechecks stock, freshness, approvals and the quoted price. Retries with identical arguments return the existing reservation even after it changes status. A key reused for another listing or quantity is rejected. Separate keys represent separate requests.

The optional **Reservation quantity** field explicitly requests a form. If the model replies in text after checking exactly one fresh listing with sufficient stock, Dawak can build the form from that verified quote and the user-entered quantity. Without this explicit input, prose remains a model reply. Ambiguous or stale results never produce the fallback form. Submitting a request or returning a form never writes a reservation. The signed confirmation POST is required.

## Local setup

1. Start from a dedicated worktree, Compose project, loopback ports, and dedicated storage. Follow [production-local setup](production-local.md) for the ignored override and trusted development certificate. List both `compose.yaml` and `compose.mcp.yaml` and include the local override. If the override uses a bind-mounted Nginx config, preserve the `/internal/mcp/` denial and the optional include from the production template.
2. Generate an independent signing key of at least 32 characters. Put it in the untracked environment file as `MCP_SIGNING_KEY`. Optionally configure `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY`. Use a tool-capable local Ollama model with its OpenAI-compatible `/v1` address, or a provider approved for the data and budget. Never pass the browser requests or inventory to a third-party model without approval. Local and free-tier availability depend on the selected provider.
3. Use the normal runtime provisioning instructions first. Then apply the optional migration as the PostgreSQL operator, retaining any existing records. Load development seed data only into the isolated demo database.

~~~sh
docker compose -f compose.yaml -f compose.mcp.yaml up -d --wait db
docker compose -f compose.yaml -f compose.mcp.yaml exec -T db sh -c 'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < database/provision-mcp.sql
docker compose -f compose.yaml -f compose.mcp.yaml up -d --build
~~~

Add project and override flags to every local command. As a synthetic patient, open **Medication assistant** in the Dawak menu. Without a configured provider it shows an unavailable message and the core flows still work. Try “Find Feverelle, check availability and prepare a reservation for one unit; wait for my confirmation.” Confirm only after the application displays the listing and price.

Issue external demonstration credentials in a private operator terminal. Use a separate read-only credential for each reader. Skip recording and shell capture while issuing or configuring tokens.

~~~sh
docker compose -f compose.yaml -f compose.mcp.yaml exec -T web flask --app app issue-mcp-token patient@example.invalid --seconds 3600
~~~

The `--write` option explicitly permits reservation creation and should be issued only to an authorized patient. Token expiry is at most 24 hours. The role is checked on each request. Removing an individual's role immediately denies access. Rotating the signing key invalidates all issued tokens and unconfirmed proposals. There is no individual token revocation list. Logs contain recognized tool names, numeric caller IDs, and result status. Tokens and prompts are kept out of tool and proxy logs.

| Tool | Scope | Typed JSON inputs |
| --- | --- | --- |
| `search_medications` | read | `query` string up to 100 characters, optional `area` string up to 100 |
| `check_availability` | read | `listing_id`, a positive integer |
| `get_my_reservations` | read | Optional integer `limit`, 1–20 |
| `create_reservation` | write | Positive integer `listing_id` and `quantity`, 16–80 character `idempotency_key`, optional exact `expected_price` decimal string |

## Gemini preview from PowerShell

Google lists [Gemini 3.5 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) as supporting function calling and publishes a [free tier](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite). Use a Gemini Developer API project with free-tier access and no billing enabled. This has not been checked against your key or project. Use synthetic data only. The assistant sends the prompt and tool results to Google.

In the PowerShell session that already has `GEMINI_API_KEY`, run from the MCP worktree:

~~~powershell
powershell.exe -NoProfile -File ".\scripts\start-gemini-preview.ps1"
~~~

The script supports Windows PowerShell 5.1. Add `-ValidateOnly` after the script path to verify the database identity and Compose configuration without a key or container changes. The normal run rebuilds only the existing `dawak-mcp-check` web service. Compose passes the key to that service from your shell. Keep expanded Compose configuration and container environment dumps out of screenshots and logs. Docker administrators can inspect a running container's environment.

1. Open [the local assistant](https://127.0.0.1:8448/assistant) and sign in as `youssef@dawak.example` with a privately provisioned local synthetic password.
2. Ask “Find Feverelle, check the current availability of the first result, and report the pharmacy and unit price without reserving.” Check for the search and availability tool steps.
3. Ask “Find Feverelle, check stock, and prepare a reservation for one unit. Wait for my confirmation.” Check the quoted listing, quantity and price. Confirm only if you want to create the synthetic pending reservation. Check **My reservations** afterwards.
4. If the provider returns 429, wait or check the project's quota. The assistant returns a rate-limit notice and does not issue an automatic retry. Medication search and manual reservation remain available.

| Environment setting | Default | Meaning |
| --- | ---: | --- |
| `LLM_MAX_REQUESTS` | 5 | Model requests per assistant submission |
| `LLM_MAX_TOOL_ITERATIONS` | 4 | Tool steps per submission |
| `LLM_REQUEST_TIMEOUT` | 18 | Seconds per model call |
| `LLM_TOOL_TIMEOUT` | 10 | Seconds for MCP HTTP operations |
| `LLM_TOTAL_TIMEOUT` | 55 | Seconds for the full assistant submission |
| `LLM_MAX_OUTPUT_TOKENS` | 768 | Output tokens per model call |

The Gemini SDK does not execute tools automatically. Dawak discovers and calls MCP tools, passes native Gemini responses back for follow-up requests, and requires the existing separate signed confirmation for writes. The limits apply per submission and do not replace the project's account-level quota. Hosted inference was not run during keyless verification.

Keyless verification on the rebuilt image passed **87 tests** and **three restricted-role workflow checks**, including offline Gemini function-call round trips, thought-signature preservation, request and tool limits, and 429 handling. The certificate-verified HTTPS MCP protocol smoke test also passed on the recreated preview web service with Gemini selected and the key absent.

## Remote deployment and clients

Use the [manual EC2 cutover and rollback runbook](mcp-aws-cutover.md) for the existing Elastic IP, volume, DNS-01 renewal, data-preserving migration, and rollback.

- Obtain approval for a domain or subdomain and set its A record to the existing Elastic IP. Use the full domain in `DAWAK_PUBLIC_HOST` and `https://<domain>` in `MCP_PUBLIC_ORIGIN`. Check the domain certificate and scheduled renewal from outside the lab before using the connector.
- The bonus guide calls for public port 443, with SSH restricted to authorized sources. A free domain certificate can use an approved DNS-01 renewal flow if the DNS operator supports automation. Keep the existing port 80 validation path and renewal configuration intact until the replacement renewal has passed validation. Close public port 80 only after confirming certificate continuity and getting approval for the cutover. Use the existing host mount and EBS protections. Back up and test the additive migration before enabling the overlay. For rollback, disable the overlay and leave the ledger and reservations intact.
- Claude custom connector. Enter `https://<domain>/mcp`, select **API key**, choose **Authorization: Bearer**, and enter the raw dedicated read-only token. Enable the connector in a conversation and start with a search. Do not use organization-wide shared credentials for patient history. [Claude connector instructions](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)
- Codex. Set `DAWAK_MCP_TOKEN` in the launching shell, then configure the following in the client's configuration. Restart and inspect `/mcp`. [Codex MCP configuration](https://developers.openai.com/codex/mcp)

~~~toml
[mcp_servers.dawak]
url = "https://your-domain.example/mcp"
bearer_token_env_var = "DAWAK_MCP_TOKEN"
~~~

At the time of these setup checks only the local server and references were checked. Later client evidence is in the [submission register](submission/evidence-index.md). Remote Claude and Codex sessions require the actual client accounts and approved deployment. A locally trusted certificate and loopback port are for development only.

## Grading and demo

| Marks | Evidence to show |
| ---: | --- |
| 3 | List four typed tools over public Streamable HTTP and use real synthetic database data to read and create. Show Nginx and the private MCP port. |
| 2 | Genuine Gemini search, availability, signed form, patient approval and database evidence reported for Steps 159B–F. Record the complete flow after deployment. |
| 2 | Show a missing or invalid bearer returning 401, read-only scope, cross-patient ownership denial, idempotent retries and sanitized logs. |
| 2 | Use the same public endpoint from Claude and Codex. Demonstrate one tool call per client. |
| 1 | Submit README, diagram, runbook and the recorded demo. |

Demo script: show the diagram and disposable test data. Record a Gemini read-only search and availability request. Then enter reservation quantity 1, name the pharmacy and medication, and show the signed form before clicking Confirm. Show My reservations and the matching synthetic database row. Show Claude and Codex separately doing read calls. Issue a tokenless HTTPS MCP request and record the 401. End with the private port and evidence of the app still functioning if MCP stops. Crop credential menus and token output. Record the actual clients after remote approval; a script is not a substitute for the video.

## Genuine Gemini evidence reported by Marc

These steps were performed manually in the browser and checked in PostgreSQL by Marc. They are separate from the automated provider fixtures. This review did not repeat them or spend additional Gemini quota.

| Step | Observation |
| --- | --- |
| 159B | Gemini called `search_medications` and `check_availability` and found Feverelle 500 mg at Riverside Pharmacy at 65 EGP per unit. |
| 159C | Gemini asked for confirmation in text. A text-only response takes the no-tool exit and did not create a signed confirmation form or dispatch a write. The raw provider response was not captured in this review. |
| 159D | A more explicit preparation prompt generated the signed confirmation form with `create_reservation` awaiting approval. |
| 159E | The patient clicked Confirm and created a pending reservation. |
| 159F | PostgreSQL independently reported reservation ID 8, patient ID 2, quantity 1, unit price 65.00, status pending, and creation time `2026-12-17 23:05:37.730464 UTC`. |

## Verification commands

Run the existing PowerShell Docker harness against the isolated rebuilt app image. It discovers the MCP unit tests along with the existing tests. For protocol checks on seeded disposable data run `python scripts/test-mcp-protocol.py` with `DAWAK_MCP_TEST_ORIGIN`, `DAWAK_MCP_TEST_CERT`, and `DAWAK_MCP_TEST_READ`, `DAWAK_MCP_TEST_WRITE`, `DAWAK_MCP_TEST_OTHER` set privately. The first two tokens must belong to the same patient, and the last to a different patient. The script writes one pending reservation, so never point it at a live deployment.

## Local results

- **83 tests passed** with PostgreSQL 16.16, comprising 77 existing regression tests and six agent and bridge tests. **Three** additional workflow checks passed using `dawak_app` with simulated document storage.
- Certificate-verified HTTPS checked initialization, discovery, all four tools, invalid and missing token denial, foreign Origin rejection, read-only credentials, input validation, private bridge isolation, concurrent replay and ownership. The official SDK inside Flask also discovered tools and chained real search and availability calls. When the MCP container was stopped, HTTPS readiness and the existing search page still returned 200.
- Median of three Docker idle samples on the Windows host: Flask with MCP **143.1 MiB / 0.03% CPU**, MCP sidecar **40.1 MiB / 0.12% CPU**, and the separately running frontend-review web reference **107.1 MiB / 0.03% CPU**. That suggests roughly **76 MiB** additional idle memory for these two processes on this host. The comparison excludes Nginx, PostgreSQL and model inference and is not EC2 capacity evidence.
- A five-second local, four-client HTTPS test completed **264** read calls. One in-load Docker sample showed **146.5 MiB / 50.95% CPU** for Flask and **67.87 MiB / 85.04% CPU** for MCP. This is a short synthetic load sample, not a throughput guarantee.
- The automated agent tests explicitly use scripted provider decisions to verify discovery, composition, confirmation and denial. They are not evidence of real model inference or external client compatibility.
- A standalone local llama.cpp attempt stalled during image download. Marc's later Gemini run is recorded separately above. Later AWS, Claude and Codex captures are indexed in the [submission evidence register](submission/evidence-index.md). The [deployed tokenless check](submission/evidence/E23-deployed-tokenless-401.png) returned HTTP 401, a Bearer challenge and an Access denied JSON response over verified TLS. The finished three-client video remains pending.

### Final pre-merge verification

- **88 tests passed**, including all 77 core regressions and the added explicit-quantity fallback test. **Three** additional restricted-role workflow checks passed with simulated document storage. The final isolated PostgreSQL 16.16 protocol run passed certificate-verified HTTPS, typed discovery, bearer and Origin denials, scoped authorization, concurrent replay, conflict detection and ownership.
- Reapplying the final ledger migration twice on populated synthetic storage preserved five reservations and one ledger row. The runtime role retained SELECT and INSERT and was denied UPDATE and DELETE.
- With the test MCP sidecar stopped and no Gemini key configured, HTTPS health, readiness and search each returned 200. No additional Gemini usage or AWS access occurred during this review.
