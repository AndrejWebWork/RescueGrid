"""Specialty columns for the Balkan research catalogue.

Capacities stored here are scenario estimates. verification_label stays
scenario_only_synthetic. Geometry remains EPSG:4326.

Revision ID: 0004_balkan_hospitals
Revises: 0003_rescue_med
"""

from alembic import op

revision = "0004_balkan_hospitals"
down_revision = "0003_rescue_med"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS city text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS country text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS trauma_level text NOT NULL DEFAULT 'unspecified'")
    op.execute("ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS helicopter boolean NOT NULL DEFAULT false")
    op.execute("ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS theatres integer NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS readiness text NOT NULL DEFAULT 'functional'")
    op.execute("ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS specialties jsonb NOT NULL DEFAULT '[]'")
    op.execute("ALTER TABLE hospitals DROP CONSTRAINT IF EXISTS hospitals_trauma_level_check")
    op.execute(
        "ALTER TABLE hospitals ADD CONSTRAINT hospitals_trauma_level_check "
        "CHECK (trauma_level IN ('I', 'II', 'III', 'unspecified'))"
    )
    op.execute("ALTER TABLE hospitals DROP CONSTRAINT IF EXISTS hospitals_readiness_check")
    op.execute(
        "ALTER TABLE hospitals ADD CONSTRAINT hospitals_readiness_check "
        "CHECK (readiness IN ('functional', 'partial', 'nonfunctional'))"
    )
    op.execute("ALTER TABLE casualty_groups ADD COLUMN IF NOT EXISTS injury_type text NOT NULL DEFAULT 'General'")
    op.execute("ALTER TABLE casualty_groups DROP CONSTRAINT IF EXISTS casualty_groups_injury_type_check")
    op.execute(
        "ALTER TABLE casualty_groups ADD CONSTRAINT casualty_groups_injury_type_check "
        "CHECK (injury_type IN ('Trauma', 'Burns', 'Pediatric', 'Cardiac', 'Respiratory', 'Stroke', 'General', 'MassCasualty'))"
    )
    op.execute("ALTER TABLE medical_assignments ADD COLUMN IF NOT EXISTS reason text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE medical_assignments ADD COLUMN IF NOT EXISTS matched_specialty text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE medical_assignments ADD COLUMN IF NOT EXISTS cross_border boolean NOT NULL DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE medical_assignments DROP COLUMN IF EXISTS cross_border")
    op.execute("ALTER TABLE medical_assignments DROP COLUMN IF EXISTS matched_specialty")
    op.execute("ALTER TABLE medical_assignments DROP COLUMN IF EXISTS reason")
    op.execute("ALTER TABLE casualty_groups DROP CONSTRAINT IF EXISTS casualty_groups_injury_type_check")
    op.execute("ALTER TABLE casualty_groups DROP COLUMN IF EXISTS injury_type")
    op.execute("ALTER TABLE hospitals DROP CONSTRAINT IF EXISTS hospitals_readiness_check")
    op.execute("ALTER TABLE hospitals DROP CONSTRAINT IF EXISTS hospitals_trauma_level_check")
    op.execute("ALTER TABLE hospitals DROP COLUMN IF EXISTS specialties")
    op.execute("ALTER TABLE hospitals DROP COLUMN IF EXISTS readiness")
    op.execute("ALTER TABLE hospitals DROP COLUMN IF EXISTS theatres")
    op.execute("ALTER TABLE hospitals DROP COLUMN IF EXISTS helicopter")
    op.execute("ALTER TABLE hospitals DROP COLUMN IF EXISTS trauma_level")
    op.execute("ALTER TABLE hospitals DROP COLUMN IF EXISTS country")
    op.execute("ALTER TABLE hospitals DROP COLUMN IF EXISTS city")
