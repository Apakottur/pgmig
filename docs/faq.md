# FAQ

## Which build should I install?

pgmig talks to Postgres through a driver. The base `pgmig` install uses **psycopg** (pure
Python); extras swap in a faster build or a different driver. The migration code is identical,
only the connection layer changes.

| Install                         | Build                 | Needs at install           | libpq        | Notes |
| ------------------------------- | --------------------- | -------------------------- | ------------ | ----- |
| `pip install pgmig`             | psycopg (pure Python) | nothing                    | system libpq | Works everywhere; slowest. |
| `pip install 'pgmig[binary]'`   | psycopg (prebuilt C)  | nothing                    | **bundled**  | Fast, no build tools or system libpq. Bundled libpq/OpenSSL only update with the wheel, so psycopg advises against it in production — ideal for CLI / standalone use. |
| `pip install 'pgmig[c]'`        | psycopg (compiled C)  | C compiler + libpq headers | system libpq | Fast **and** rides your OS's libpq security updates. Recommended for production. |
| `pip install 'pgmig[asyncpg]'`  | asyncpg               | nothing                    | **none**     | No libpq at all. Select it with `--driver asyncpg` (or `driver="asyncpg"`). |

## Do I need libpq installed?

Depends on the install. The base install and the `c` extra use the system libpq (install it via
your OS, e.g. `apt install libpq5`). The `binary` extra bundles its own, and the `asyncpg` extra
doesn't use libpq at all — so either of those needs nothing extra on the machine.

## Can I use asyncpg instead of psycopg?

Yes, for example to run pgmig with no system libraries: asyncpg doesn't use libpq. Install the extra and
select the driver:

```shell
pip install 'pgmig[asyncpg]'
pgmig generate -s "$SRC" -t "$TGT" --driver asyncpg   # or set PGMIG_DRIVER=asyncpg
```

In the library, pass `driver="asyncpg"` to `generate` / `agenerate`. The default is `psycopg`.

## Which driver is fastest?

psycopg, the default. Internal benchmarks showed it about 10% faster than asyncpg.

## Why does the migration drop and re-add a foreign key that didn't change?

Postgres ties each foreign key to one specific unique index on the referenced table, and refuses to drop that
index while the foreign key exists, even if another index could take over. When a migration removes that index
(or recreates it, or the whole referenced table), pgmig drops the foreign key first and re-adds it at the end.

Re-adding it checks every row of the referencing table and blocks writes to both tables while it runs. The
foreign key isn't enforced in between, so if you don't run the migration in a single transaction (for example
with `--index-concurrently`), invalid rows written in that window make the re-add fail.
