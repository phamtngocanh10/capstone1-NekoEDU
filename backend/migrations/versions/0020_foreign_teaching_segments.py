"""Fixed thirty-minute foreign teaching inside an existing class session.

Revision ID: 0020
Revises: 0019

Plans require explicit Manager activation; no historical teaching or tuition inferred.
"""
from alembic import op

revision='0020'
down_revision='0019'
branch_labels=None
depends_on=None


def upgrade():
    op.execute('''CREATE TABLE foreign_teaching_plans (
        id BIGINT IDENTITY(1,1) PRIMARY KEY,
        plan_code NVARCHAR(40) NOT NULL UNIQUE,
        effective_from DATE NOT NULL,
        status NVARCHAR(12) NOT NULL DEFAULT 'DRAFT',
        created_by BIGINT NOT NULL REFERENCES users(id),
        approved_by BIGINT NULL REFERENCES users(id),
        approved_at DATETIMEOFFSET(6) NULL,
        created_at DATETIMEOFFSET(6) NOT NULL DEFAULT SYSDATETIMEOFFSET(),
        CONSTRAINT ck_foreign_plans_status CHECK(status IN ('DRAFT','ACTIVE','SUPERSEDED'))
    );
    CREATE TABLE foreign_teaching_rules (
        id BIGINT IDENTITY(1,1) PRIMARY KEY,
        plan_id BIGINT NOT NULL REFERENCES foreign_teaching_plans(id),
        class_id BIGINT NOT NULL REFERENCES classes(id),
        schedule_id BIGINT NOT NULL REFERENCES class_schedules(id),
        staff_id BIGINT NOT NULL REFERENCES staff_profiles(id),
        start_time TIME(0) NOT NULL,
        end_time TIME(0) NOT NULL,
        CONSTRAINT uq_foreign_rule_plan_class UNIQUE(plan_id,class_id),
        CONSTRAINT ck_foreign_rule_duration CHECK(end_time>start_time AND DATEDIFF(MINUTE,start_time,end_time)=30)
    );
    CREATE INDEX ix_foreign_rules_schedule ON foreign_teaching_rules(schedule_id);
    CREATE TABLE foreign_session_segments (
        id BIGINT IDENTITY(1,1) PRIMARY KEY,
        assignment_id BIGINT NOT NULL REFERENCES foreign_teaching_rules(id),
        session_id BIGINT NOT NULL REFERENCES class_sessions(id),
        staff_id BIGINT NOT NULL REFERENCES staff_profiles(id),
        start_time TIME(0) NOT NULL,
        end_time TIME(0) NOT NULL,
        status NVARCHAR(12) NOT NULL DEFAULT 'PLANNED',
        CONSTRAINT uq_foreign_segment_rule_session UNIQUE(assignment_id,session_id),
        CONSTRAINT ck_foreign_segment_duration CHECK(end_time>start_time AND DATEDIFF(MINUTE,start_time,end_time)=30),
        CONSTRAINT ck_foreign_segment_status CHECK(status IN ('PLANNED','CANCELLED'))
    );
    CREATE INDEX ix_foreign_segments_staff ON foreign_session_segments(staff_id,status,session_id);
    CREATE UNIQUE INDEX uq_foreign_segment_session_active ON foreign_session_segments(session_id) WHERE status='PLANNED';
    ''')
    op.execute('''CREATE TRIGGER tr_foreign_segments_reviewed ON foreign_session_segments AFTER UPDATE,DELETE AS
    BEGIN
        SET NOCOUNT ON;
        IF EXISTS(SELECT 1 FROM deleted d JOIN staff_work_logs w ON w.staff_id=d.staff_id AND w.session_id=d.session_id
            WHERE NOT EXISTS(SELECT 1 FROM inserted i WHERE i.id=d.id AND i.staff_id=d.staff_id
                AND i.session_id=d.session_id AND i.start_time=d.start_time AND i.end_time=d.end_time AND i.status=d.status))
            THROW 51019, 'Cannot change foreign teaching with confirmed staff work.', 1;
    END''')


def downgrade():
    op.execute('''IF EXISTS(SELECT 1 FROM foreign_session_segments)
        OR EXISTS(SELECT 1 FROM foreign_teaching_plans)
        THROW 51000, 'Cannot discard foreign teaching allocations.', 1;
        DROP TRIGGER tr_foreign_segments_reviewed;
        DROP TABLE foreign_session_segments;
        DROP TABLE foreign_teaching_rules;
        DROP TABLE foreign_teaching_plans;''')
