"""Keep transfer evidence with its pending request, without changing balances.

Revision ID: 0018
Revises: 0017
"""
from alembic import op

revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None


def upgrade():
    # Nullable so already accepted requests remain readable and reviewable.
    op.execute('''ALTER TABLE portal_payment_requests ADD proof_file_id BIGINT NULL;
        ALTER TABLE portal_payment_requests ADD CONSTRAINT fk_portal_pay_proof
        FOREIGN KEY(proof_file_id) REFERENCES stored_files(id);''')


def downgrade():
    op.execute('''IF EXISTS(SELECT 1 FROM portal_payment_requests WHERE proof_file_id IS NOT NULL)
        THROW 51000, 'Cannot discard payment proof references while evidence exists.', 1;
        ALTER TABLE portal_payment_requests DROP CONSTRAINT fk_portal_pay_proof;
        ALTER TABLE portal_payment_requests DROP COLUMN proof_file_id;''')
