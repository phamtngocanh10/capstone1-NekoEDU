"""Monthly base salary and explicitly selected additional classes.

Revision ID: 0021
Revises: 0020

Reference policies are configured separately from the actual center instruction.
Existing salary amounts, approvals, and disbursements remain untouched.
"""
from alembic import op

revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def upgrade():
    op.execute('''CREATE TABLE staff_salary_policies (
        staff_id BIGINT NOT NULL PRIMARY KEY,
        base_salary NUMERIC(12,0) NOT NULL,
        included_class_count SMALLINT NOT NULL,
        extra_hourly_rate NUMERIC(12,0) NULL,
        extra_rate_confirmed BIT NOT NULL DEFAULT 0,
        default_from_start BIT NOT NULL DEFAULT 0,
        effective_from DATE NULL,
        updated_by BIGINT NULL,
        updated_at DATETIMEOFFSET(6) NOT NULL DEFAULT SYSDATETIMEOFFSET(),
        CONSTRAINT fk_staff_salary_policies_staff FOREIGN KEY(staff_id) REFERENCES staff_profiles(id),
        CONSTRAINT fk_staff_salary_policies_author FOREIGN KEY(updated_by) REFERENCES users(id),
        CONSTRAINT ck_staff_salary_policies_amounts CHECK(base_salary>=0 AND included_class_count>=0
            AND (extra_hourly_rate IS NULL OR extra_hourly_rate>=0))
    );
    ALTER TABLE staff_payroll_settings ADD salary_policy_json NVARCHAR(MAX) NULL;
    ALTER TABLE staff_payrolls ADD
        pay_model NVARCHAR(20) NOT NULL CONSTRAINT df_staff_payrolls_model DEFAULT 'HOUR',
        base_salary NUMERIC(12,0) NULL,
        extra_minutes INT NULL,
        salary_policy_snapshot_json NVARCHAR(MAX) NULL;
    ''')
    op.execute('''
    ALTER TABLE staff_payroll_settings ADD CONSTRAINT ck_staff_payroll_settings_policy_json
        CHECK(salary_policy_json IS NULL OR ISJSON(salary_policy_json)=1);
    ALTER TABLE staff_payrolls ADD
        CONSTRAINT ck_staff_payrolls_model CHECK(pay_model IN ('HOUR','BASE_PLUS_EXTRA')),
        CONSTRAINT ck_staff_payrolls_base CHECK(base_salary IS NULL OR base_salary>=0),
        CONSTRAINT ck_staff_payrolls_extra_minutes CHECK(extra_minutes IS NULL OR
            (extra_minutes>=0 AND payable_minutes IS NOT NULL AND extra_minutes<=payable_minutes)),
        CONSTRAINT ck_staff_payrolls_policy_json CHECK(salary_policy_snapshot_json IS NULL OR ISJSON(salary_policy_snapshot_json)=1);
    ALTER TABLE staff_payrolls DROP CONSTRAINT ck_staff_payrolls_rule1;
    ALTER TABLE staff_payrolls ADD CONSTRAINT ck_staff_payrolls_rule1 CHECK (
        (calculation_basis='SESSION' AND pay_model='HOUR'
            AND total_amount=session_count*rate_per_session+bonus-deduction)
        OR (calculation_basis='HOUR' AND teaching_hours IS NOT NULL AND hourly_rate IS NOT NULL AND total_amount>=0
            AND ((pay_model='HOUR' AND
                ((payable_minutes IS NULL AND total_amount=ROUND(teaching_hours*hourly_rate+bonus-deduction,0))
                OR (payable_minutes IS NOT NULL AND teaching_hours=ROUND(CAST(payable_minutes AS DECIMAL(14,4))/60,2)
                    AND total_amount=ROUND(CAST(payable_minutes AS DECIMAL(14,4))*hourly_rate/60+bonus-deduction,0))))
            OR (pay_model='BASE_PLUS_EXTRA' AND base_salary IS NOT NULL AND extra_minutes IS NOT NULL
                AND salary_policy_snapshot_json IS NOT NULL AND payable_minutes IS NOT NULL
                AND teaching_hours=ROUND(CAST(payable_minutes AS DECIMAL(14,4))/60,2)
                AND total_amount=ROUND(base_salary+CAST(extra_minutes AS DECIMAL(14,4))*hourly_rate/60+bonus-deduction,0))))
    );''')


def downgrade():
    op.execute('''
    IF EXISTS(SELECT 1 FROM staff_salary_policies)
        OR EXISTS(SELECT 1 FROM staff_payrolls WHERE pay_model='BASE_PLUS_EXTRA')
        OR EXISTS(SELECT 1 FROM staff_payroll_settings WHERE salary_policy_json IS NOT NULL)
        THROW 51000, 'Cannot discard configured salary policies or approved base salary.', 1;
    DROP TABLE staff_salary_policies;
    ALTER TABLE staff_payroll_settings DROP CONSTRAINT ck_staff_payroll_settings_policy_json;
    ALTER TABLE staff_payroll_settings DROP COLUMN salary_policy_json;
    ALTER TABLE staff_payrolls DROP CONSTRAINT ck_staff_payrolls_rule1,ck_staff_payrolls_model,
        ck_staff_payrolls_base,ck_staff_payrolls_extra_minutes,ck_staff_payrolls_policy_json,df_staff_payrolls_model;
    ALTER TABLE staff_payrolls DROP COLUMN pay_model,base_salary,extra_minutes,salary_policy_snapshot_json;
    ALTER TABLE staff_payrolls ADD CONSTRAINT ck_staff_payrolls_rule1 CHECK (
        (calculation_basis='SESSION' AND total_amount=session_count*rate_per_session+bonus-deduction)
        OR (calculation_basis='HOUR' AND teaching_hours IS NOT NULL AND hourly_rate IS NOT NULL AND total_amount>=0
            AND ((payable_minutes IS NULL AND total_amount=ROUND(teaching_hours*hourly_rate+bonus-deduction,0))
            OR (payable_minutes IS NOT NULL AND teaching_hours=ROUND(CAST(payable_minutes AS DECIMAL(14,4))/60,2)
                AND total_amount=ROUND(CAST(payable_minutes AS DECIMAL(14,4))*hourly_rate/60+bonus-deduction,0)))))
    ;''')
