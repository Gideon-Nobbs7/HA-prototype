# HedgeApple vendor import prototype

A working prototype for the Back-end Developer (Python/Django) application.
It imports fictional vendor stock feeds into a sample catalog, classifies
every row (created, updated, unchanged, rejected, conflict), and shows
reconciliation before/after values with freshness states.

All data is synthetic. Vendor names, products, quantities, and timestamps
are invented for this prototype. Nothing here is HedgeApple's real catalog,
real vendor data, or a company metric, and the interface says so.

## Run it with Docker (canonical path)

```sh
docker compose up --build
```

Then open [http://localhost:8000](http://localhost:8000). The web service runs migrations, seeds
the sample vendors, and serves the app with gunicorn. PostgreSQL 16 runs
in the `db` service.

To reset the sample data:

```sh
docker compose down -v
docker compose up --build
```

## Run it locally without Docker

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Then open [http://localhost:8000](http://localhost:8000). Locally the app uses SQLite by default,
via the same `DATABASE_URL` setting. To use PostgreSQL instead, set
`DATABASE_URL=postgres://user:password@host:5432/dbname` before running
the commands above. `seed_demo` is required before importing: it creates
the two fictional vendors (`NORTHWIND`, `LAKEWOOD`) and one seeded legacy
product with no timestamp. Running it again is safe.

## Test it

```sh
python -m pytest -q
```

13 tests cover the import rules, idempotent reruns, freshness states,
the API, the UI pages, and upload rejection. Tests use a throwaway
SQLite test database.

## A reviewer walkthrough

1. On the home page, choose **Bundled feed v1** and start the import.
   Expected summary: 6 created, 1 unchanged, 5 rejected, 2 conflict.
   The two `NB-600` rows conflict and no such product is created.
2. Run bundled feed v1 again from the home page. Expected: 0 created,
   0 updated, 7 unchanged. Quantities do not move.
3. Open the **Sample catalog**. Filter Freshness = Stale to see `LW-400`
   (February timestamp). Filter Freshness = Missing to see the seeded
   `LW-LEGACY-01`. Search `NB-100`: the same SKU exists once per vendor.
4. Click `NB-100` (NORTHWIND) to see its reconciliation timeline.
5. Import **Bundled feed v2**: quantity 12 → 9 on `NB-100`, a rename on
   `NB-200`, an older row ignored on `NB-700`, and the seeded legacy
   product gets a real timestamp (quantity 3 → 2).
6. From any import result, download the reconciliation CSV.

API equivalents:

```sh
curl -X POST localhost:8000/api/imports/ -H 'Content-Type: application/json' \
  -d '{"source": "bundled_v1"}'
curl "localhost:8000/api/products/?freshness=stale"
curl localhost:8000/api/imports/1/export.csv
```

Uploads accept the same CSV schema through the home page form or
`POST /api/imports/` with a multipart `file` field.

## Prototype assumptions

- Feed columns: `vendor_code, vendor_sku, name, quantity, updated_at`.
  Quantity means available stock in this sample and zero is valid.
- Timestamps must carry a UTC offset. Naive timestamps are rejected
  rather than guessed.
- Freshness uses the **sample clock** (the newest timestamp in the sample
  catalog). Older than 7 days is Stale. This is a prototype assumption,
  not a HedgeApple policy — real thresholds need vendor cadence data.
- No login. This is a local prototype; upload size (5,000 rows) and
  required-column checks reject bad feeds before anything is applied.

## Layout

- `config/` — settings (database via `DATABASE_URL`), URL routing.
- `catalog/models.py` — Vendor, Product, ImportRun, RecordOutcome.
- `catalog/services.py` — CSV parsing and the idempotent import service.
- `catalog/api.py` — DRF endpoints. `catalog/views.py` — UI pages.
- `catalog/sample_data/` — bundled feed v1 and v2 (synthetic).
- `catalog/management/commands/seed_demo.py` — sample vendors + product.
- `PRD.md`, `DESIGN.md` — the brief this was built from.
  `SPEC.md` — acceptance criteria AC1–AC12 with hand-derived counts.
  `CONTEXT.md` — project vocabulary.

## Verification status

Verified on the build machine (Python 3.12, SQLite): the full pytest
suite (13 tests), a live server smoke test through the UI and API, and
Django's system check with a PostgreSQL `DATABASE_URL` configured.
