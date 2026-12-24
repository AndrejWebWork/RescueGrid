# ADR 0001 — Memory catalog, optional PostGIS

The command center has to run after `pip install` and `npm ci`, with no database daemon. Scenario state is therefore a process-local catalog.

PostgreSQL with PostGIS remains the schema for a shared or containerized store. `alembic/versions/0001_initial.py` creates the spatial edge table. `repositories/sql_store.py` can write a network into SQLite or Postgres using portable columns. The API does not switch to that portable writer automatically. It opens `app.repositories.postgres` only when `DATABASE_URL` connects and `PostGIS_Version()` returns a value. Tables match Alembic `0001` and `0002`, and the full network, scenario, plan and run documents are stored as JSON beside the geometry and child rows. If the connection or the extension fails, the process seeds memory and `GET /api/v1/health` reports `database.connected: false` with status still `ok`, so the command center and the WebSocket keep working. A failed write is not swallowed: the request fails rather than claiming a durable plan.

Simulation state is never written back onto the source network. A closure lives on the run's world object.
