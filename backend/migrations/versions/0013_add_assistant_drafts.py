"""Persist TA drafts and requested grading windows without changing existing data.

Revision ID: 0013
Revises: 0012
"""
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE assistant_grading_requests ADD
            requested_from DATETIMEOFFSET(6) NULL, requested_to DATETIMEOFFSET(6) NULL;
    """)
    # SQL Server must bind the new columns in a subsequent batch.
    op.execute("""
        ALTER TABLE assistant_grading_requests ADD CONSTRAINT ck_assistant_request_window CHECK (
            (requested_from IS NULL AND requested_to IS NULL) OR
            (requested_from IS NOT NULL AND requested_to IS NOT NULL AND requested_to > requested_from));
        CREATE TABLE assistant_grade_drafts (
            grant_id BIGINT NOT NULL PRIMARY KEY,
            assignment_id BIGINT NOT NULL,
            class_id BIGINT NOT NULL,
            assessment_id BIGINT NOT NULL,
            version ROWVERSION NOT NULL,
            updated_by BIGINT NOT NULL REFERENCES users(id),
            updated_at DATETIMEOFFSET(6) NOT NULL DEFAULT SYSDATETIMEOFFSET(),
            CONSTRAINT uq_assistant_draft_class UNIQUE(grant_id,class_id),
            CONSTRAINT fk_assistant_draft_grant FOREIGN KEY(grant_id,assignment_id,class_id,assessment_id)
                REFERENCES assistant_grading_grants(id,assignment_id,class_id,assessment_id)
        );
        CREATE TABLE assistant_grade_draft_rows (
            grant_id BIGINT NOT NULL,
            student_id BIGINT NOT NULL,
            class_id BIGINT NOT NULL,
            listening_score DECIMAL(3,1) NULL,
            reading_score DECIMAL(3,1) NULL,
            speaking_score DECIMAL(3,1) NULL,
            writing_score DECIMAL(3,1) NULL,
            note NVARCHAR(500),
            CONSTRAINT pk_assistant_draft_rows PRIMARY KEY(grant_id,student_id),
            CONSTRAINT fk_assistant_draft_rows_draft FOREIGN KEY(grant_id,class_id)
                REFERENCES assistant_grade_drafts(grant_id,class_id),
            CONSTRAINT fk_assistant_draft_rows_enrollment FOREIGN KEY(class_id,student_id)
                REFERENCES class_enrollments(class_id,student_id),
            CONSTRAINT ck_assistant_draft_listening CHECK(listening_score IS NULL OR
                (listening_score BETWEEN 0 AND 9 AND listening_score*2=FLOOR(listening_score*2))),
            CONSTRAINT ck_assistant_draft_reading CHECK(reading_score IS NULL OR
                (reading_score BETWEEN 0 AND 9 AND reading_score*2=FLOOR(reading_score*2))),
            CONSTRAINT ck_assistant_draft_speaking CHECK(speaking_score IS NULL OR
                (speaking_score BETWEEN 0 AND 9 AND speaking_score*2=FLOOR(speaking_score*2))),
            CONSTRAINT ck_assistant_draft_writing CHECK(writing_score IS NULL OR
                (writing_score BETWEEN 0 AND 9 AND writing_score*2=FLOOR(writing_score*2)))
        );
    """)


def downgrade():
    op.execute("""
        DROP TABLE assistant_grade_draft_rows;
        DROP TABLE assistant_grade_drafts;
        ALTER TABLE assistant_grading_requests DROP CONSTRAINT ck_assistant_request_window;
        ALTER TABLE assistant_grading_requests DROP COLUMN requested_from,requested_to;
    """)
