"""Synthetic hospitals, stocks, casualty aggregates and medical assignments.

Revision ID: 0003_rescue_med
Revises: 0002_core_entities
"""

from alembic import op

revision = "0003_rescue_med"
down_revision = "0002_core_entities"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS hospitals (
            scenario_id text NOT NULL REFERENCES scenarios(id),
            id text NOT NULL,
            name text NOT NULL,
            node_id text NOT NULL,
            geom geometry(Point, 4326),
            beds integer NOT NULL CHECK (beds >= 0),
            icu integer NOT NULL CHECK (icu >= 0),
            staff integer NOT NULL CHECK (staff >= 0),
            equipment jsonb NOT NULL DEFAULT '{}',
            status text NOT NULL CHECK (status IN ('open', 'degraded', 'closed', 'overloaded')),
            failure_mode text NOT NULL CHECK (failure_mode IN ('none', 'beds', 'icu', 'staff', 'equipment', 'access')),
            verification_label text NOT NULL DEFAULT 'scenario_only_synthetic'
                CHECK (verification_label = 'scenario_only_synthetic'),
            note text NOT NULL,
            PRIMARY KEY (scenario_id, id)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS hospitals_geom_gix ON hospitals USING GIST (geom)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS medical_resources (
            scenario_id text NOT NULL REFERENCES scenarios(id),
            id text NOT NULL,
            kind text NOT NULL,
            hospital_id text NOT NULL,
            quantity integer NOT NULL CHECK (quantity >= 0),
            minimum integer NOT NULL CHECK (minimum >= 0),
            PRIMARY KEY (scenario_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS casualty_groups (
            scenario_id text NOT NULL REFERENCES scenarios(id),
            id text NOT NULL,
            label text NOT NULL,
            origin_node text NOT NULL,
            people integer NOT NULL CHECK (people >= 0),
            severity text NOT NULL CHECK (severity IN ('minor', 'moderate', 'severe', 'critical')),
            needs_icu integer NOT NULL CHECK (needs_icu >= 0 AND needs_icu <= people),
            PRIMARY KEY (scenario_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS medical_incidents (
            scenario_id text NOT NULL REFERENCES scenarios(id),
            id text NOT NULL,
            type text NOT NULL CHECK (type IN ('hospital_failure', 'casualty_surge', 'resource_shortage')),
            hospital_id text,
            resource_id text,
            casualty_group_id text,
            effective_at_s integer NOT NULL CHECK (effective_at_s >= 0),
            report_at_s integer NOT NULL CHECK (report_at_s >= 0),
            confidence double precision NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
            bed_factor double precision,
            icu_factor double precision,
            extra_count integer NOT NULL DEFAULT 0 CHECK (extra_count >= 0),
            failure_mode text NOT NULL DEFAULT 'none',
            simulation_only boolean NOT NULL CHECK (simulation_only),
            note text NOT NULL DEFAULT '',
            PRIMARY KEY (scenario_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS medical_assignments (
            plan_id text NOT NULL REFERENCES plans(id),
            seq integer NOT NULL CHECK (seq >= 0),
            group_id text NOT NULL,
            hospital_id text NOT NULL,
            people integer NOT NULL CHECK (people >= 0),
            route_edge_ids jsonb NOT NULL,
            departure_tick integer NOT NULL CHECK (departure_tick >= 0),
            arrival_tick integer NOT NULL CHECK (arrival_tick >= departure_tick),
            diverted_from text,
            PRIMARY KEY (plan_id, seq)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS medical_transfers (
            id text PRIMARY KEY,
            scenario_id text NOT NULL REFERENCES scenarios(id),
            from_hospital text,
            to_hospital text NOT NULL,
            resource_id text,
            casualty_group_id text,
            people integer NOT NULL CHECK (people >= 0),
            reason text NOT NULL,
            suggestion boolean NOT NULL
        )
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TABLE IF EXISTS medical_transfers, medical_assignments, medical_incidents, casualty_groups, medical_resources, hospitals"
    )
