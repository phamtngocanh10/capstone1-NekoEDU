"""Approve individual staff work before freezing hourly payroll.

Revision ID: 0019
Revises: 0018

No historical sessions, payrolls, payments, or staff rates are inferred or changed.
"""
from alembic import op

revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None


def upgrade():
    op.execute('''
        CREATE TABLE staff_work_logs (
            id BIGINT IDENTITY(1,1) PRIMARY KEY,
            staff_id BIGINT NOT NULL,
            session_id BIGINT NOT NULL,
            work_status NVARCHAR(12) NOT NULL,
            actual_start TIME(0) NULL,
            actual_end TIME(0) NULL,
            actual_minutes SMALLINT NOT NULL,
            reason NVARCHAR(500) NOT NULL,
            approved_by BIGINT NOT NULL,
            approved_at DATETIMEOFFSET(6) NOT NULL DEFAULT SYSDATETIMEOFFSET(),
            CONSTRAINT uq_staff_work_logs_staff_session UNIQUE(staff_id,session_id),
            CONSTRAINT fk_staff_work_logs_staff FOREIGN KEY(staff_id) REFERENCES staff_profiles(id),
            CONSTRAINT fk_staff_work_logs_session FOREIGN KEY(session_id) REFERENCES class_sessions(id),
            CONSTRAINT fk_staff_work_logs_approver FOREIGN KEY(approved_by) REFERENCES users(id),
            CONSTRAINT ck_staff_work_logs_status CHECK(work_status IN ('PRESENT','LATE','ABSENT','SUBSTITUTE','CANCELLED')),
            CONSTRAINT ck_staff_work_logs_reason CHECK(work_status='PRESENT' OR LEN(LTRIM(RTRIM(reason)))>0),
            CONSTRAINT ck_staff_work_logs_minutes CHECK(
                (work_status IN ('ABSENT','CANCELLED') AND actual_minutes=0 AND actual_start IS NULL AND actual_end IS NULL)
                OR (work_status IN ('PRESENT','LATE','SUBSTITUTE') AND actual_start IS NOT NULL
                    AND actual_end>actual_start AND actual_minutes=DATEDIFF(MINUTE,actual_start,actual_end)))
        );
        CREATE INDEX ix_staff_work_logs_session ON staff_work_logs(session_id);
        CREATE TABLE staff_payroll_settings (
            staff_id BIGINT NOT NULL,
            payroll_month DATE NOT NULL,
            hourly_rate NUMERIC(12,0) NULL,
            bonus NUMERIC(12,0) NOT NULL,
            deduction NUMERIC(12,0) NOT NULL,
            adjustment_reason NVARCHAR(500) NOT NULL,
            updated_by BIGINT NOT NULL,
            updated_at DATETIMEOFFSET(6) NOT NULL DEFAULT SYSDATETIMEOFFSET(),
            CONSTRAINT pk_staff_payroll_settings PRIMARY KEY(staff_id,payroll_month),
            CONSTRAINT fk_staff_payroll_settings_staff FOREIGN KEY(staff_id) REFERENCES staff_profiles(id),
            CONSTRAINT fk_staff_payroll_settings_author FOREIGN KEY(updated_by) REFERENCES users(id),
            CONSTRAINT ck_staff_payroll_settings_month CHECK(DAY(payroll_month)=1),
            CONSTRAINT ck_staff_payroll_settings_amounts CHECK((hourly_rate IS NULL OR hourly_rate>=0) AND bonus>=0 AND deduction>=0)
        );
        ALTER TABLE staff_payrolls ADD
            payable_minutes INT NULL,
            adjustment_reason NVARCHAR(500) NULL,
            payment_method NVARCHAR(20) NULL,
            payment_reference NVARCHAR(200) NULL,
            paid_by BIGINT NULL;
    ''')
    op.execute('''
        ALTER TABLE staff_payrolls ADD CONSTRAINT fk_staff_payrolls_paid_by FOREIGN KEY(paid_by) REFERENCES users(id);
        ALTER TABLE staff_payrolls ADD CONSTRAINT ck_staff_payrolls_minutes CHECK(payable_minutes IS NULL OR payable_minutes>=0);
        ALTER TABLE staff_payrolls ADD CONSTRAINT ck_staff_payrolls_payment_method
            CHECK(payment_method IS NULL OR payment_method IN ('CASH','BANK_TRANSFER'));
        ALTER TABLE staff_payrolls DROP CONSTRAINT ck_staff_payrolls_rule1;
        ALTER TABLE staff_payrolls ADD CONSTRAINT ck_staff_payrolls_rule1 CHECK (
            (calculation_basis='SESSION' AND total_amount=session_count*rate_per_session+bonus-deduction)
            OR (calculation_basis='HOUR' AND teaching_hours IS NOT NULL AND hourly_rate IS NOT NULL AND total_amount>=0
                AND ((payable_minutes IS NULL AND total_amount=ROUND(teaching_hours*hourly_rate+bonus-deduction,0))
                    OR (payable_minutes IS NOT NULL AND teaching_hours=ROUND(CAST(payable_minutes AS DECIMAL(14,4))/60,2)
                        AND total_amount=ROUND(CAST(payable_minutes AS DECIMAL(14,4))*hourly_rate/60+bonus-deduction,0))))
        );
    ''')
    op.execute('''CREATE TRIGGER tr_class_sessions_reviewed_work ON class_sessions
        AFTER UPDATE,DELETE AS
        BEGIN
            SET NOCOUNT ON;
            IF EXISTS(SELECT 1 FROM deleted d
                WHERE EXISTS(SELECT 1 FROM staff_work_logs w WHERE w.session_id=d.id)
                AND (NOT EXISTS(SELECT 1 FROM inserted i WHERE i.id=d.id)
                    OR EXISTS(SELECT i.class_id,i.session_date,i.start_time,i.end_time,i.lecturer_id,i.assistant_id
                        FROM inserted i WHERE i.id=d.id
                        EXCEPT SELECT d.class_id,d.session_date,d.start_time,d.end_time,d.lecturer_id,d.assistant_id)
                    OR EXISTS(SELECT 1 FROM inserted i WHERE i.id=d.id
                        AND i.status<>d.status AND (i.status='CANCELLED' OR d.status='CANCELLED'))))
                THROW 51019, 'This session already has individually approved staff work.', 1;
        END''')


def downgrade():
    # The test database's fixture clears rows first; production evidence cannot
    # silently disappear through a schema rollback.
    op.execute('''
        IF EXISTS(SELECT 1 FROM staff_work_logs) OR EXISTS(SELECT 1 FROM staff_payroll_settings)
            OR EXISTS(SELECT 1 FROM staff_payrolls WHERE payable_minutes IS NOT NULL OR paid_by IS NOT NULL)
            THROW 51000, 'Cannot discard approved staff work or payroll reconciliation.', 1;
        DROP TRIGGER tr_class_sessions_reviewed_work;
        DROP TABLE staff_payroll_settings;
        DROP TABLE staff_work_logs;
        ALTER TABLE staff_payrolls DROP CONSTRAINT fk_staff_payrolls_paid_by,ck_staff_payrolls_minutes,
            ck_staff_payrolls_payment_method,ck_staff_payrolls_rule1;
        ALTER TABLE staff_payrolls DROP COLUMN payable_minutes,adjustment_reason,payment_method,payment_reference,paid_by;
        ALTER TABLE staff_payrolls ADD CONSTRAINT ck_staff_payrolls_rule1 CHECK (
            (calculation_basis='SESSION' AND total_amount=session_count*rate_per_session+bonus-deduction)
            OR (calculation_basis='HOUR' AND teaching_hours IS NOT NULL AND hourly_rate IS NOT NULL
                AND total_amount>=0 AND total_amount=ROUND(teaching_hours*hourly_rate+bonus-deduction,0)));
    ''')
