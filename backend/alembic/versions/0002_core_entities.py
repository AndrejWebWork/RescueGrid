"""Full core schema. Geometry stays EPSG:4326. Lengths are stored in meters.

Revision 0001 created the first six tables. This revision adds the entities
the simulator already uses in memory: nodes, demand groups, shelters,
incidents, assignments, validation reports and source manifests. Checks keep
capacities non-negative and shelter labels synthetic.
"""

from alembic import op

revision = "0002_core_entities"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS source_manifests (
            id text PRIMARY KEY,
            dataset text NOT NULL,
            source_url text NOT NULL,
            retrieved_at timestamptz NOT NULL,
            license text NOT NULL,
            sha256 text NOT NULL CHECK (char_length(sha256) = 64),
            bytes integer NOT NULL CHECK (bytes >= 0),
            crs text NOT NULL DEFAULT 'EPSG:4326',
            projected_crs text NOT NULL,
            bbox jsonb NOT NULL,
            transformations jsonb NOT NULL,
            missing_data_notes jsonb NOT NULL,
            content_hash text,
            graph_version text
        )
        """
    )
    op.execute("ALTER TABLE networks ADD COLUMN IF NOT EXISTS country text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE networks ADD COLUMN IF NOT EXISTS distance_method text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE networks ADD COLUMN IF NOT EXISTS projected_crs text NOT NULL DEFAULT 'EPSG:32634'")
    op.execute("ALTER TABLE networks ADD COLUMN IF NOT EXISTS content_hash text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE networks ADD COLUMN IF NOT EXISTS source_id text REFERENCES source_manifests(id)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS nodes (
            network_id text NOT NULL REFERENCES networks(id),
            id text NOT NULL,
            name text NOT NULL,
            kind text NOT NULL CHECK (kind IN ('junction', 'demand', 'shelter', 'other')),
            osm_id bigint,
            geom geometry(Point, 4326) NOT NULL,
            PRIMARY KEY (network_id, id)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS nodes_geom_gix ON nodes USING GIST (geom)")
    op.execute("ALTER TABLE road_edges ADD COLUMN IF NOT EXISTS oneway boolean NOT NULL DEFAULT false")
    op.execute("ALTER TABLE road_edges ADD COLUMN IF NOT EXISTS bridge boolean NOT NULL DEFAULT false")
    op.execute("ALTER TABLE road_edges ADD COLUMN IF NOT EXISTS base_exposure double precision NOT NULL DEFAULT 0 CHECK (base_exposure >= 0 AND base_exposure <= 1)")
    op.execute("ALTER TABLE road_edges ADD COLUMN IF NOT EXISTS osm_way_id bigint")
    op.execute("ALTER TABLE road_edges ADD COLUMN IF NOT EXISTS highway text NOT NULL DEFAULT ''")
    op.execute("CREATE INDEX IF NOT EXISTS road_edges_geom_gix ON road_edges USING GIST (geom)")
    op.execute("CREATE INDEX IF NOT EXISTS road_edges_network_idx ON road_edges (network_id)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS demand_groups (
            scenario_id text NOT NULL REFERENCES scenarios(id),
            id text NOT NULL,
            zone text NOT NULL,
            label text NOT NULL,
            origin_node text NOT NULL,
            people integer NOT NULL CHECK (people >= 0),
            modes jsonb NOT NULL,
            assistance boolean NOT NULL DEFAULT false,
            earliest_departure_s integer NOT NULL CHECK (earliest_departure_s >= 0),
            PRIMARY KEY (scenario_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS shelters (
            scenario_id text NOT NULL REFERENCES scenarios(id),
            id text NOT NULL,
            node_id text NOT NULL,
            name text NOT NULL,
            total_capacity integer NOT NULL CHECK (total_capacity >= 0),
            accessible_capacity integer NOT NULL CHECK (accessible_capacity >= 0),
            occupancy integer NOT NULL CHECK (occupancy >= 0),
            accessible_occupancy integer NOT NULL CHECK (accessible_occupancy >= 0),
            open_from_s integer NOT NULL CHECK (open_from_s >= 0),
            open_until_s integer,
            closed boolean NOT NULL DEFAULT false,
            verification_label text NOT NULL DEFAULT 'scenario_only_synthetic'
                CHECK (verification_label = 'scenario_only_synthetic'),
            modes jsonb NOT NULL,
            PRIMARY KEY (scenario_id, id),
            CHECK (accessible_capacity <= total_capacity),
            CHECK (occupancy <= total_capacity),
            CHECK (accessible_occupancy <= accessible_capacity)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS incidents (
            scenario_id text NOT NULL REFERENCES scenarios(id),
            id text NOT NULL,
            type text NOT NULL,
            effective_at_s integer NOT NULL CHECK (effective_at_s >= 0),
            report_at_s integer NOT NULL CHECK (report_at_s >= 0),
            confidence double precision NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
            severity double precision NOT NULL CHECK (severity >= 0 AND severity <= 1),
            source text NOT NULL,
            simulation_only boolean NOT NULL CHECK (simulation_only),
            edge_ids jsonb NOT NULL DEFAULT '[]',
            shelter_id text,
            capacity_factor double precision,
            note text NOT NULL DEFAULT '',
            PRIMARY KEY (scenario_id, id)
        )
        """
    )
    op.execute("ALTER TABLE plans ADD COLUMN IF NOT EXISTS scenario_hash text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE plans ADD COLUMN IF NOT EXISTS plan_version integer NOT NULL DEFAULT 1")
    op.execute("ALTER TABLE plans ADD COLUMN IF NOT EXISTS repair_mode text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE plans ADD COLUMN IF NOT EXISTS simulation_only boolean NOT NULL DEFAULT true")
    op.execute("ALTER TABLE plans DROP CONSTRAINT IF EXISTS plans_simulation_only_check")
    op.execute("ALTER TABLE plans ADD CONSTRAINT plans_simulation_only_check CHECK (simulation_only)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS plan_assignments (
            plan_id text NOT NULL REFERENCES plans(id),
            seq integer NOT NULL CHECK (seq >= 0),
            unit_id text NOT NULL,
            group_id text NOT NULL,
            people integer NOT NULL CHECK (people >= 0),
            origin_node text NOT NULL,
            route_edge_ids jsonb NOT NULL,
            shelter_id text NOT NULL,
            mode text NOT NULL,
            departure_tick integer NOT NULL CHECK (departure_tick >= 0),
            arrival_tick integer NOT NULL CHECK (arrival_tick >= departure_tick),
            route_role text NOT NULL,
            failure_domains jsonb NOT NULL,
            PRIMARY KEY (plan_id, seq)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS validation_reports (
            plan_id text PRIMARY KEY REFERENCES plans(id),
            valid boolean NOT NULL,
            issues jsonb NOT NULL,
            checked_population integer NOT NULL CHECK (checked_population >= 0),
            scope text NOT NULL,
            disclaimer text NOT NULL
        )
        """
    )
    op.execute("ALTER TABLE runs ADD COLUMN IF NOT EXISTS scenario_id text")
    op.execute("ALTER TABLE runs ADD COLUMN IF NOT EXISTS algorithm_version text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE runs ADD COLUMN IF NOT EXISTS wall_time_ms double precision")
    op.execute("ALTER TABLE metrics ADD COLUMN IF NOT EXISTS group_name text NOT NULL DEFAULT 'all'")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS validation_reports, plan_assignments, incidents, shelters, demand_groups, nodes, source_manifests")
    op.execute("ALTER TABLE plans DROP CONSTRAINT IF EXISTS plans_simulation_only_check")
