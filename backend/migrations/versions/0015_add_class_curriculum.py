"""Persist the class curriculum displayed in the Student/Parent course detail.

Revision ID: 0015
Revises: 0014
NULL means unconfigured; an explicit empty array preserves a cleared curriculum.
"""
from alembic import op

revision='0015'
down_revision='0014'
branch_labels=None
depends_on=None


def upgrade():
    op.execute('ALTER TABLE classes ADD curriculum_json NVARCHAR(MAX) NULL;')
    op.execute("""ALTER TABLE classes ADD CONSTRAINT ck_classes_curriculum_json CHECK(
        curriculum_json IS NULL OR (ISJSON(curriculum_json)=1 AND LEFT(LTRIM(curriculum_json),1)='['));""")


def downgrade():
    op.execute('ALTER TABLE classes DROP CONSTRAINT ck_classes_curriculum_json;')
    op.execute('ALTER TABLE classes DROP COLUMN curriculum_json;')
