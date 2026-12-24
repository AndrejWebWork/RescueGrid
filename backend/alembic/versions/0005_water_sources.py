"""Simulated helicopter water points and wildfire working points.

Coordinates are EPSG:4326. Status is an exercise value, not a gauge.

Revision ID: 0005_water_sources
Revises: 0004_balkan_hospitals
"""

from alembic import op

revision = "0005_water_sources"
down_revision = "0004_balkan_hospitals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS water_sources (
            id text PRIMARY KEY,
            name text NOT NULL,
            type text NOT NULL CHECK (type IN ('lake', 'reservoir', 'pond', 'river_section', 'artificial_basin')),
            ownership text NOT NULL CHECK (ownership IN ('state', 'private', 'municipal', 'unknown')),
            usable_for_helicopter boolean NOT NULL,
            capacity_class text NOT NULL CHECK (capacity_class IN ('small', 'medium', 'large')),
            estimated_volume_m3 double precision,
            access_notes text NOT NULL,
            status text NOT NULL CHECK (status IN ('available', 'low', 'dry', 'contaminated', 'unknown')),
            last_updated text NOT NULL,
            region text NOT NULL,
            country text NOT NULL,
            temporary boolean NOT NULL DEFAULT false,
            simulation_only boolean NOT NULL CHECK (simulation_only),
            note text NOT NULL,
            geom geometry(Point, 4326) NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS water_sources_geom_gix ON water_sources USING GIST (geom)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS wildfires (
            id text PRIMARY KEY,
            name text NOT NULL,
            radius_km double precision NOT NULL CHECK (radius_km > 0),
            note text NOT NULL,
            simulation_only boolean NOT NULL CHECK (simulation_only),
            geom geometry(Point, 4326) NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS wildfires_geom_gix ON wildfires USING GIST (geom)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS wildfires, water_sources")
