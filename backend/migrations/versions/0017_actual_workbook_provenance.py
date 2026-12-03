"""Track actual workbook imports and monthly source totals without fabricating ledger events.

Revision ID: 0017
Revises: 0016
"""
from alembic import op

revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE app_data_imports (
            id BIGINT IDENTITY(1,1) PRIMARY KEY,
            source_file NVARCHAR(255) NOT NULL,
            source_sha256 CHAR(64) NOT NULL,
            data_as_of DATE NOT NULL,
            status NVARCHAR(20) NOT NULL,
            metadata_json NVARCHAR(MAX) NOT NULL,
            created_at DATETIMEOFFSET(6) NOT NULL DEFAULT SYSDATETIMEOFFSET(),
            CONSTRAINT ck_app_data_imports_status CHECK (status IN ('APPLIED')),
            CONSTRAINT ck_app_data_imports_json CHECK (ISJSON(metadata_json)=1),
            CONSTRAINT ck_app_data_imports_hash CHECK (LEN(source_sha256)=64)
        );
        CREATE TABLE center_monthly_actuals (
            import_id BIGINT NOT NULL,
            month DATE NOT NULL,
            students INT NOT NULL,
            revenue NUMERIC(18,0) NOT NULL,
            expenses NUMERIC(18,0) NOT NULL,
            CONSTRAINT pk_center_monthly_actuals PRIMARY KEY(import_id,month),
            CONSTRAINT fk_center_monthly_actuals_import FOREIGN KEY(import_id) REFERENCES app_data_imports(id),
            CONSTRAINT ck_center_monthly_actuals_month CHECK (DAY(month)=1),
            CONSTRAINT ck_center_monthly_actuals_values CHECK (students>=0 AND revenue>=0 AND expenses>=0)
        );
        CREATE TABLE app_source_records (
            import_id BIGINT NOT NULL,
            sheet_name NVARCHAR(128) NOT NULL,
            row_number INT NOT NULL,
            record_json NVARCHAR(MAX) NOT NULL,
            CONSTRAINT pk_app_source_records PRIMARY KEY(import_id,sheet_name,row_number),
            CONSTRAINT fk_app_source_records_import FOREIGN KEY(import_id) REFERENCES app_data_imports(id),
            CONSTRAINT ck_app_source_records_json CHECK (ISJSON(record_json)=1),
            CONSTRAINT ck_app_source_records_row CHECK (row_number>0)
        );
        ALTER TABLE staff_profiles ALTER COLUMN hire_date DATE NULL;
        ALTER TABLE guardians ALTER COLUMN full_name NVARCHAR(100) NULL;
        ALTER TABLE rooms ALTER COLUMN capacity SMALLINT NULL;
        ALTER TABLE payments ADD reconciliation_status NVARCHAR(20) NOT NULL
            CONSTRAINT df_payments_reconciliation_status DEFAULT 'VERIFIED';
    """)
    op.execute("""
        ALTER TABLE payments ADD CONSTRAINT ck_payments_reconciliation_status
            CHECK (reconciliation_status IN ('VERIFIED','PENDING'));
    """)


def downgrade():
    op.execute("""IF EXISTS(SELECT 1 FROM app_data_imports)
        THROW 51000, 'Cannot discard actual-data provenance while imports exist.', 1;
        ALTER TABLE payments DROP CONSTRAINT ck_payments_reconciliation_status;
        ALTER TABLE payments DROP CONSTRAINT df_payments_reconciliation_status;
        ALTER TABLE payments DROP COLUMN reconciliation_status;
        DROP TABLE app_source_records;
        DROP TABLE center_monthly_actuals;
        DROP TABLE app_data_imports;""")
