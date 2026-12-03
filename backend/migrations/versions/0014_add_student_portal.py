"""Persist Student/Parent registrations, feedback, reviews and payment requests.

Revision ID: 0014
Revises: 0013
No existing business rows are changed.
"""
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        SET ANSI_NULLS ON; SET QUOTED_IDENTIFIER ON; SET ANSI_PADDING ON;
        SET ANSI_WARNINGS ON; SET ARITHABORT ON; SET CONCAT_NULL_YIELDS_NULL ON;
        SET NUMERIC_ROUNDABORT OFF;
        CREATE TABLE portal_course_registrations (
            id BIGINT IDENTITY(1,1) PRIMARY KEY,
            student_id BIGINT NOT NULL, class_id BIGINT NOT NULL,
            requested_by BIGINT NOT NULL, payment_method NVARCHAR(20) NOT NULL,
            status NVARCHAR(20) NOT NULL DEFAULT N'PENDING',
            created_at DATETIMEOFFSET(6) NOT NULL DEFAULT SYSDATETIMEOFFSET(),
            reviewed_by BIGINT NULL, reviewed_at DATETIMEOFFSET(6) NULL,
            review_note NVARCHAR(1000) NOT NULL DEFAULT N'',
            CONSTRAINT fk_portal_reg_student FOREIGN KEY(student_id) REFERENCES students(id),
            CONSTRAINT fk_portal_reg_class FOREIGN KEY(class_id) REFERENCES classes(id),
            CONSTRAINT fk_portal_reg_author FOREIGN KEY(requested_by) REFERENCES users(id),
            CONSTRAINT fk_portal_reg_reviewer FOREIGN KEY(reviewed_by) REFERENCES users(id),
            CONSTRAINT ck_portal_reg_method CHECK(payment_method IN ('CASH','BANK_TRANSFER')),
            CONSTRAINT ck_portal_reg_status CHECK(status IN ('PENDING','APPROVED','REJECTED')),
            CONSTRAINT ck_portal_reg_review CHECK(
                (status='PENDING' AND reviewed_by IS NULL AND reviewed_at IS NULL) OR
                (status IN ('APPROVED','REJECTED') AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND reviewed_at>=created_at))
        );
        CREATE UNIQUE INDEX uq_portal_reg_pending ON portal_course_registrations(student_id,class_id) WHERE status='PENDING';
        CREATE INDEX ix_portal_reg_class ON portal_course_registrations(class_id);
        CREATE INDEX ix_portal_reg_author ON portal_course_registrations(requested_by);
        CREATE TABLE portal_course_reviews (
            id BIGINT IDENTITY(1,1) PRIMARY KEY,
            student_id BIGINT NOT NULL, class_id BIGINT NOT NULL, author_user_id BIGINT NOT NULL,
            teaching_quality SMALLINT NOT NULL, facilities SMALLINT NOT NULL, center_support SMALLINT NOT NULL,
            comment NVARCHAR(1000) NOT NULL,
            created_at DATETIMEOFFSET(6) NOT NULL DEFAULT SYSDATETIMEOFFSET(),
            CONSTRAINT fk_portal_review_student FOREIGN KEY(student_id) REFERENCES students(id),
            CONSTRAINT fk_portal_review_class FOREIGN KEY(class_id) REFERENCES classes(id),
            CONSTRAINT fk_portal_review_author FOREIGN KEY(author_user_id) REFERENCES users(id),
            CONSTRAINT uq_portal_review_scope UNIQUE(student_id,class_id),
            CONSTRAINT ck_portal_review_scores CHECK(teaching_quality BETWEEN 1 AND 5 AND facilities BETWEEN 1 AND 5 AND center_support BETWEEN 1 AND 5),
            CONSTRAINT ck_portal_review_comment CHECK(LEN(LTRIM(RTRIM(comment)))>0)
        );
        CREATE INDEX ix_portal_review_class ON portal_course_reviews(class_id);
        CREATE TABLE portal_payment_requests (
            id BIGINT IDENTITY(1,1) PRIMARY KEY, invoice_id BIGINT NOT NULL, requested_by BIGINT NOT NULL,
            method NVARCHAR(20) NOT NULL, amount NUMERIC(12,0) NOT NULL,
            reference NVARCHAR(150) NOT NULL DEFAULT N'', request_key VARCHAR(64) NOT NULL,
            status NVARCHAR(20) NOT NULL DEFAULT N'PENDING', payment_id BIGINT NULL,
            created_at DATETIMEOFFSET(6) NOT NULL DEFAULT SYSDATETIMEOFFSET(),
            reviewed_by BIGINT NULL, reviewed_at DATETIMEOFFSET(6) NULL,
            review_note NVARCHAR(1000) NOT NULL DEFAULT N'',
            CONSTRAINT fk_portal_pay_invoice FOREIGN KEY(invoice_id) REFERENCES tuition_invoices(id),
            CONSTRAINT fk_portal_pay_author FOREIGN KEY(requested_by) REFERENCES users(id),
            CONSTRAINT fk_portal_pay_reviewer FOREIGN KEY(reviewed_by) REFERENCES users(id),
            CONSTRAINT fk_portal_pay_payment FOREIGN KEY(payment_id) REFERENCES payments(id),
            CONSTRAINT uq_portal_pay_key UNIQUE(request_key),
            CONSTRAINT ck_portal_pay_key CHECK(LEN(LTRIM(RTRIM(request_key)))>0),
            CONSTRAINT ck_portal_pay_method CHECK(method IN ('CASH','BANK_TRANSFER')),
            CONSTRAINT ck_portal_pay_amount CHECK(amount>0),
            CONSTRAINT ck_portal_pay_status CHECK(status IN ('PENDING','APPROVED','REJECTED')),
            CONSTRAINT ck_portal_pay_review CHECK(
                (status='PENDING' AND reviewed_by IS NULL AND reviewed_at IS NULL) OR
                (status IN ('APPROVED','REJECTED') AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND reviewed_at>=created_at)),
            CONSTRAINT ck_portal_pay_result CHECK(
                (status='APPROVED' AND payment_id IS NOT NULL) OR
                (status IN ('PENDING','REJECTED') AND payment_id IS NULL))
        );
        CREATE UNIQUE INDEX uq_portal_pay_pending ON portal_payment_requests(invoice_id) WHERE status='PENDING';
        CREATE UNIQUE INDEX uq_portal_pay_payment ON portal_payment_requests(payment_id) WHERE payment_id IS NOT NULL;
        CREATE INDEX ix_portal_pay_author ON portal_payment_requests(requested_by);
        CREATE TABLE portal_notification_replies (
            id BIGINT IDENTITY(1,1) PRIMARY KEY, notification_id BIGINT NOT NULL,
            student_id BIGINT NOT NULL, author_user_id BIGINT NOT NULL, content NVARCHAR(2000) NOT NULL,
            created_at DATETIMEOFFSET(6) NOT NULL DEFAULT SYSDATETIMEOFFSET(),
            CONSTRAINT fk_portal_reply_notification FOREIGN KEY(notification_id) REFERENCES notifications(id),
            CONSTRAINT fk_portal_reply_student FOREIGN KEY(student_id) REFERENCES students(id),
            CONSTRAINT fk_portal_reply_author FOREIGN KEY(author_user_id) REFERENCES users(id),
            CONSTRAINT ck_portal_reply_content CHECK(LEN(LTRIM(RTRIM(content)))>0)
        );
        CREATE INDEX ix_portal_reply_notification ON portal_notification_replies(notification_id);
        CREATE INDEX ix_portal_reply_student ON portal_notification_replies(student_id);
        CREATE INDEX ix_portal_reply_author ON portal_notification_replies(author_user_id);
    """)


def downgrade():
    op.execute("""
        DROP TABLE portal_notification_replies;
        DROP TABLE portal_payment_requests;
        DROP TABLE portal_course_reviews;
        DROP TABLE portal_course_registrations;
    """)
