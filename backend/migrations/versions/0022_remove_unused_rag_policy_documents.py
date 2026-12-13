"""Remove the unused, empty AI04 RAG policy store.

Revision ID: 0022
Revises: 0021

No operational, authentication or AI monitoring tables are removed.
"""
from alembic import op
from sqlalchemy import text

revision = '0022'
down_revision = '0021'
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    object_id = connection.scalar(text("SELECT OBJECT_ID(N'dbo.policy_documents', N'U')"))
    if object_id is None:
        return
    if connection.scalar(text('SELECT COUNT_BIG(*) FROM dbo.policy_documents WITH(TABLOCKX,HOLDLOCK)')):
        raise RuntimeError('policy_documents contains data; review before removing it')
    if connection.scalar(text('''SELECT COUNT(*) FROM sys.foreign_keys
        WHERE parent_object_id=:id OR referenced_object_id=:id'''), {'id': object_id}):
        raise RuntimeError('policy_documents has foreign-key dependencies')
    # CHECK/default constraints owned by this table are removed with it. Only
    # dependencies from other objects must prevent the migration.
    if connection.scalar(text('''SELECT COUNT(*) FROM sys.sql_expression_dependencies d
        JOIN sys.objects source ON source.object_id=d.referencing_id
        WHERE (d.referenced_id=:id OR d.referenced_entity_name=N'policy_documents')
          AND source.object_id<>:id AND source.parent_object_id<>:id'''), {'id': object_id}):
        raise RuntimeError('policy_documents has SQL-module dependencies')
    op.drop_table('policy_documents', schema='dbo')


def downgrade():
    # Recreate only the legacy empty schema, never fabricate policy content.
    op.execute('''CREATE TABLE dbo.policy_documents (
        id BIGINT IDENTITY(1,1) PRIMARY KEY,
        doc_code NVARCHAR(30) NOT NULL,
        title NVARCHAR(200) NOT NULL,
        category NVARCHAR(30) NOT NULL,
        content NVARCHAR(MAX) NOT NULL,
        version NVARCHAR(10) NOT NULL,
        effective_date DATE NOT NULL,
        visibility NVARCHAR(20) NOT NULL,
        status NVARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
        created_at DATETIMEOFFSET(6) NOT NULL DEFAULT SYSDATETIMEOFFSET(),
        CONSTRAINT uq_policy_documents_doc_code UNIQUE (doc_code),
        CONSTRAINT ck_policy_documents_category CHECK
            (category IN ('TUITION','ATTENDANCE','ADMISSION','HR','OPERATION')),
        CONSTRAINT ck_policy_documents_visibility CHECK
            (visibility IN ('MANAGER_ONLY','ALL_STAFF')),
        CONSTRAINT ck_policy_documents_status CHECK (status IN ('ACTIVE','ARCHIVED'))
    );''')
