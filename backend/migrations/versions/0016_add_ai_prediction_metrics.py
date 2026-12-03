"""Allow explicit rule provenance and financial forecast amounts.

Revision ID: 0016
Revises: 0015
Only expands CHECK constraints; existing business data is unchanged.
"""
from alembic import op

revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None


def upgrade():
    op.execute('ALTER TABLE ai_alerts DROP CONSTRAINT ck_ai_alerts_source;')
    op.execute("""ALTER TABLE ai_alerts WITH CHECK ADD CONSTRAINT ck_ai_alerts_source
        CHECK (source IN ('SEED','RULE','AI_ENGINE'));""")
    op.execute('ALTER TABLE ai_forecast_points DROP CONSTRAINT ck_ai_forecast_points_metric;')
    op.execute("""ALTER TABLE ai_forecast_points WITH CHECK ADD CONSTRAINT ck_ai_forecast_points_metric
        CHECK (metric_code IN ('ENROLLMENT_COUNT','REENROLLMENT_PROBABILITY','DROPOUT_PROBABILITY',
            'CLASS_COUNT','STAFF_COUNT','OCCUPANCY_RATE','CONVERSION_RATE','REVENUE_AMOUNT','EXPENSE_AMOUNT'));""")


def downgrade():
    op.execute("""IF EXISTS(SELECT 1 FROM ai_alerts WHERE source='RULE') OR
        EXISTS(SELECT 1 FROM ai_forecast_points WHERE metric_code IN ('REVENUE_AMOUNT','EXPENSE_AMOUNT'))
        THROW 51000, 'Cannot remove AI metric support while corresponding analysis records exist.', 1;""")
    op.execute('ALTER TABLE ai_forecast_points DROP CONSTRAINT ck_ai_forecast_points_metric;')
    op.execute("""ALTER TABLE ai_forecast_points WITH CHECK ADD CONSTRAINT ck_ai_forecast_points_metric
        CHECK (metric_code IN ('ENROLLMENT_COUNT','REENROLLMENT_PROBABILITY','DROPOUT_PROBABILITY',
            'CLASS_COUNT','STAFF_COUNT','OCCUPANCY_RATE','CONVERSION_RATE'));""")
    op.execute('ALTER TABLE ai_alerts DROP CONSTRAINT ck_ai_alerts_source;')
    op.execute("""ALTER TABLE ai_alerts WITH CHECK ADD CONSTRAINT ck_ai_alerts_source
        CHECK (source IN ('SEED','AI_ENGINE'));""")
