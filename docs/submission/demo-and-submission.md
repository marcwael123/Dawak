# Demonstration and submission checklist

## Core live presentation, 14 minutes

| Time | Presenter and action | Offline fallback |
| --- | --- | --- |
| 00:00–01:30 | Marc introduces the problem, audiences and two workflows. | Core diagram and report. |
| 01:30–04:30 | Nadim runs medication search and a patient reservation. Philopater confirms and completes it, showing reserved and physical stock. | Existing search and reservation sequence plus database record evidence. |
| 04:30–06:30 | John explains authentication, roles, the approved lab instance profile and the allowed and blocked tests. | IAM and external-port excerpts. |
| 06:30–08:30 | Abdelrahman explains S3 document versions and protected retrieval with John. Use a synthetic PDF. | Prior-version, private-access and document workflow evidence. |
| 08:30–10:30 | Philopater explains EBS and the restored PostgreSQL data. Marc shows container health and failure recovery. | Restored record, rollout and recovery captures. |
| 10:30–12:30 | Nadim and Marc explain the VPC layout, local image measurements, CLI and the calculated cost. | Core diagram, CLI assertions and cost table. |
| 12:30–14:00 | Everyone states a limitation and contributes to the summary. | Keep the evidence index open for questions. |

## MCP bonus video

1. State the endpoint and use a new synthetic patient session. Keep token issuance, environment values, connector settings, account menus and any private URLs off camera.
2. Ask Gemini once to find a demo medication, check availability and prepare a reservation. Enter a quantity to request the signed form. Show actual search and availability tool activity, show no write before approval, then approve once and show the pending result.
3. Use Claude then Codex with separate read-only credentials against the same endpoint. Show discovery and a read tool result in each. Keep genuine AWS reservation ID 38 distinct from the earlier local evidence for ID 8.
4. Show the deployed endpoint returning HTTP 401 to a request with no Authorization header. Use the [recorded HTTP 401 capture](evidence/E23-deployed-tokenless-401.png), showing the original command, Bearer challenge and JSON denial. Never replay any credential on screen.
5. Use existing genuine captures when the lab is unavailable and label dates and environments. Include E23 in the final cut. End with the independent core and known limitations.

## Sunday discussion preparation

**Sunday, December 20, 2026, 12:30–12:50 PM Cairo time.** Use the 14-minute core sequence and reserve the final six minutes for questions and bonus highlights.

- Before the slot, the authorized operator confirms the lab session has enough time, verifies HTTPS, and selects synthetic listings that were verified within 48 hours. If a listing is stale, request approval for the existing targeted demo-only refresh or use a fresh synthetic listing.
- Prepare distinct, valid short-lived read-only bearer credentials for Claude and Codex privately. Rehearse using the indexed captures and avoid live Gemini calls purely for rehearsal.
- Use the recorded Gemini app, Claude and Codex material wherever it can be assembled into continuous visible tool activity. The deployed tokenless 401 still is available as E23. Use it with the genuine three-client evidence when assembling the final video. If the approved source recording of the user clicking Confirm is missing, combine the existing approval and database evidence where acceptable, or capture that click during the single planned genuine run.


- Confirm the instructor-approved five-member roster, workstream ownership and original versus integration contributions.
- Assign the video editor and the operator who controls approved demonstration credentials and lab time.
- Practice explaining EBS versus S3, both network isolation layers, restored data, MCP patient scope, explicit approval, and why an unhealthy status alone is not an automatic restart.
- Review the exact code SHA and actual resource diagram. Practice the 14-minute sequence without Gemini calls, then record the model segment once.
- If the lab is offline, use the indexed evidence and explain what each exhibit proves. Do not infer a missing cloud result from local tests.

## Final submission

- Confirm teacher repository access, project revision, Canvas submission path, and the instructor-approved team size.
- Include core PDF, optional bonus PDF, editable files, diagrams, evidence index, contribution and AI declaration, and bonus video.
- Check all screenshots and the video at full size for credentials, personal data and irrelevant identifiers. Keep original archives private.
- Include E21–E29. Label renewal as a successful simulation with hook invocation. Include the remaining team attribution and video checks.
- Confirm fresh synthetic demo listings, TLS availability, lab budget, evidence fallback and approved post-demo cleanup.
- Submit only after team approval. Retain the exact submitted files and verification references.
