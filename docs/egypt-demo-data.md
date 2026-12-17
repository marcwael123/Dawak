# Egyptian-market demonstration data

The optional [demo seed](../database/seed-egypt-demo.sql) adds a sourced medication catalog to an isolated Dawak demo database. All branches, accounts, prices, inventory, pharmacy approval states and reservations are fictional. Chain names identify familiar examples and imply no affiliation. No verification documents are created. The dataset is unsuitable for judging real prices, stock, supply or product origin.

## Catalog sources

- The [Egyptian Drug Authority guide to the Egyptian Drug Database](https://www.edaegypt.gov.eg/media/hlznic3z/note-to-applicant-np-ppma-18-mechanism-of-egyptian-drug-datab.pdf) describes the official registration database. The [official registered-drug search](https://eservices.edaegypt.gov.eg/EDASearch/SearchRegDrugsResult.aspx) provides the source of record.
- The seed uses the detailed records in the [unofficial EDDB snapshot pinned to December 17, 2026](https://github.com/mahmagha/eda-viewer/tree/c5e9a7efd5aa20e110a67939d87d566aea2f7196/data/drug). Each seed row retains the snapshot ID and EDA registration number. To audit a row, open JSON shard `floor(source_id / 200).json` and look up the source ID. The live EDA portal is verification-code gated. The seed was checked against the pinned records.
- The 120 presentations cover 111 brand families. Of these presentations, 84 have the registry registration type `Imported` and a documented non-Egyptian manufacturing country. Local-market in this context describes where a product is marketed, so it can also apply to an import. Manufacturer comes from the first registered site marked `Manufacturer`. The country is populated only when listed manufacturing sites agree. It identifies the registered manufacturing location and cannot establish where a particular retail pack was produced. Combination strengths list the recorded component amounts in ingredient order.
- The seed includes Panadol, Cataflam, Brufen, Augmentin, Antinal, Congestal, Zyrtec, Concor, Glucophage, Otrivin and Voltaren. Nexium was omitted from this snapshot selection. The catalog contains no dosing recommendations.

## Local MCP preview

Open [Dawak over local HTTPS](https://127.0.0.1:8448/). If the local preview certificate needs to be trusted, use the existing local certificate procedure. Log in with `patient-01@dawak-egypt-demo.invalid` or `pharmacy-01@dawak-egypt-demo.invalid` and the separate local synthetic password. Accounts 01–10 are patients, 01–26 are pharmacies, and pharmacy accounts 25–26 represent pending branches. The seed creates no admin.

Search for **Panadol** and compare the prices and availability. Select **Smouha, Alexandria** to narrow the results. As a patient, request one unit from **El Ezaby - Fictional demo branch 01**. As pharmacy 01, confirm, reject or complete eligible reservations from **Manage reservations**. The assistant can use the same listings when configured. A reservation still requires user confirmation. The search and reservation pages identify demo values as synthetic.

Freshness uses the normal 48-hour application rule. The seed's 420 initially fresh listings age normally. A rerun deliberately leaves all existing rows and timestamps intact. To repeat the original demo after those listings age, use a newly initialized isolated demo database, or reverify selected synthetic listings through their normal pharmacy workflow.

## Operator-controlled seed procedure

Use a separate demo database and demo deployment for any future AWS demonstration. Before entering the commands, confirm the Compose project, database name, owner and separate storage. Use a separate database owner credential, a separate synthetic password, separate application credentials, and access controls appropriate for a demo deployment. Keep the operational database, EBS data directory, S3 documents and credentials out of this procedure. Take or confirm a backup according to the deployment runbook before adding data to any persistent demo database. Initialize the approved schema and runtime permissions using the existing runbook. Apply the seed manually as the demo database owner, never through automatic PostgreSQL initialization. No AWS operations were performed to verify this procedure.

Linux example from the separately configured demo checkout. Replace the example project, database and owner with the confirmed demo values. The hash travels inside the SQL stream and is never stored in the repository. Do not run with shell tracing or log the stream.

```sh
set -o pipefail # Run this example in Bash.
demo_project=dawak-aws-demo
demo_database=dawak_demo
demo_owner=dawak_demo_owner
docker compose -p "$demo_project" exec -T db psql -X -U "$demo_owner" -d "$demo_database" -c 'SELECT current_database(), current_user;' || exit 1
DEMO_HASH=$(docker compose -p "$demo_project" run --rm --no-deps web python -c 'import getpass; from werkzeug.security import generate_password_hash; print(generate_password_hash(getpass.getpass("New demo-only password: ")))') || exit 1
(
  case "$DEMO_HASH" in scrypt:*|pbkdf2:*) ;; *) exit 1 ;; esac
  printf '%s\n' "\set demo_password_hash $DEMO_HASH"
  cat database/seed-egypt-demo.sql
) | docker compose -p "$demo_project" exec -T db psql -X -v ON_ERROR_STOP=1 -v allow_egypt_demo=on -U "$demo_owner" -d "$demo_database"
seed_status=$?
unset DEMO_HASH
test "$seed_status" -eq 0
```

The SQL transaction is explicit, serialized with an advisory lock, and skips subsequent runs once the initial synthetic account marker exists. A collision on another synthetic account email causes the transaction to roll back. The seed reuses exact existing approved catalog matches. It never updates or deletes rows.

## Verification in the isolated preview

| Measure | Seeded | Observed after workflow checks |
| --- | ---: | ---: |
| Medication presentations with demo listings | 120 | 120 |
| Fictional branches | 26 | 26 |
| Geographic areas | 12 | 12 |
| Inventory listings | 480 | 480 |
| Patient accounts | 10 | 10 |
| Reservations | 36 | 38 |
| Pharmacy verification documents | 0 | 0 |

The preview contained 24 approved branches and two pending branches, 420 fresh and 60 stale listings, 43 out-of-stock and 64 low-stock listings, and 15 listings owned by pending branches. Stock categories overlap. The reservation totals after verification were nine pending, nine confirmed, ten rejected and ten completed. Every held unit matched a confirmed reservation and every demo reservation price matched its listing price at verification time. Existing Feverelle reservation 8 kept its original pending state, patient, quantity, price and timestamp.

A scratch PostgreSQL 16 database rejected missing opt-in and a missing password hash, seeded cleanly, and skipped the second run. Local HTTPS checks covered filtered Panadol search, notices, logins, CSRF, role and pharmacy ownership enforcement, pending creation, confirmation, rejection, completion and duplicate transitions. The search displayed all 368 eligible synthetic listings and hid all 112 ineligible listings. No Gemini requests were made for these checks.

The rebuilt checkout passed all 88 automated regression tests and all three restricted-role workflow checks. The initial run with the older preview image had three agent test errors because its code predated the current test signature. The rebuild resolved that image mismatch.

## Existing database area normalization

Apply [normalize-pharmacy-areas.sql](../database/normalize-pharmacy-areas.sql) as the database owner before deploying the canonical search filters to an existing database. Confirm the connection targets the intended database, then run:

```sh
psql -X -v ON_ERROR_STOP=1 -d "$DAWAK_DATABASE" -f database/normalize-pharmacy-areas.sql
```

The transaction normalizes the three legacy names found in the preview to Maadi, Cairo; Nasr City, Cairo; and Dokki, Giza. It preserves unrecognized area names and touches only the pharmacy area field. A second run skips rows already normalized. New development seeds and pharmacy registrations use the canonical labels for these areas. Web search and MCP accept the previous short names as aliases.

In the isolated preview the first run updated three rows and the second updated zero. HTTPS search showed one Maadi, Cairo option and all 34 eligible listings there, including Riverside Pharmacy and the synthetic demo branches. Authenticated MCP search returned the same canonical label for both Maadi spellings. No model call was needed.

After area normalization, the final suite passed 89 automated tests and three restricted-role workflow checks.
