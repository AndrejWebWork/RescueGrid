"""Initial schema for PostgreSQL + PostGIS. Geometry is stored in EPSG:4326."""

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS networks (
            id text PRIMARY KEY,
            name text NOT NULL,
            city text NOT NULL,
            graph_version text NOT NULL,
            crs text NOT NULL DEFAULT 'EPSG:4326',
            bbox jsonb NOT NULL,
            source_manifest text NOT NULL,
            limitations jsonb NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS road_edges (
            id text PRIMARY KEY,
            network_id text NOT NULL REFERENCES networks(id),
            from_node text NOT NULL,
            to_node text NOT NULL,
            name text NOT NULL,
            modes jsonb NOT NULL,
            length_m double precision NOT NULL CHECK (length_m > 0),
            capacity_per_min integer NOT NULL CHECK (capacity_per_min >= 0),
            failure_domain text NOT NULL,
            estimated boolean NOT NULL,
            bridge boolean NOT NULL,
            geom geometry(LineString, 4326) NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS scenarios (
            id text PRIMARY KEY,
            network_id text NOT NULL REFERENCES networks(id),
            family text NOT NULL,
            seed integer NOT NULL,
            horizon_s integer NOT NULL CHECK (horizon_s > 0),
            tick_s integer NOT NULL CHECK (tick_s > 0),
            content_hash text NOT NULL,
            version integer NOT NULL,
            body jsonb NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS plans (
            id text PRIMARY KEY,
            scenario_id text NOT NULL,
            planner text NOT NULL,
            snapshot_time_s integer NOT NULL,
            solver_status text NOT NULL,
            valid boolean,
            body jsonb NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS runs (
            id text PRIMARY KEY,
            scenario_hash text NOT NULL,
            planner text NOT NULL,
            seed integer NOT NULL,
            status text NOT NULL,
            body jsonb NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS metrics (
            id bigserial PRIMARY KEY,
            run_id text NOT NULL REFERENCES runs(id),
            name text NOT NULL,
            value double precision NOT NULL,
            units text NOT NULL,
            group_name text NOT NULL DEFAULT 'all',
            time_s integer
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS metrics, runs, plans, scenarios, road_edges, networks")
