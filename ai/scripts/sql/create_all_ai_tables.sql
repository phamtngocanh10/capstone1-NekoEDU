-- filepath: scripts/sql/create_all_ai_tables.sql
-- ==============================================================================
-- T-SQL Script: Khởi tạo đầy đủ các bảng dữ liệu cho toàn bộ hệ thống AI NEKO Edu
-- Phân hệ: AI01 (Học phí), AI02 (Tuyển sinh, Duy trì, Nghỉ học & Lớp học), AI03 (Tài chính & Chứng từ)
-- Bảo mật: Cấp quyền SELECT duy nhất và DENY INSERT/UPDATE/DELETE cho [neko_ai_reader]
-- ==============================================================================

USE [neko_edu_ai];
GO

-- 1. Bảng danh mục cấp độ học (dbo.levels)
IF OBJECT_ID('dbo.levels', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.levels (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_levels PRIMARY KEY CLUSTERED,
        name NVARCHAR(50) NOT NULL
    );
    SET IDENTITY_INSERT dbo.levels ON;
    INSERT INTO dbo.levels (id, name) VALUES
        (1, N'Kindy'),
        (2, N'Kid'),
        (3, N'Teen'),
        (4, N'IELTS');
    SET IDENTITY_INSERT dbo.levels OFF;
END
GO

-- 2. Bảng quản lý Lead tuyển sinh 60 tháng (dbo.admission_leads)
IF OBJECT_ID('dbo.admission_leads', 'U') IS NOT NULL
    DROP TABLE dbo.admission_leads;
GO

CREATE TABLE dbo.admission_leads (
    id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_admission_leads PRIMARY KEY CLUSTERED,
    lead_code VARCHAR(50) NULL,
    child_full_name NVARCHAR(150) NULL,
    full_name NVARCHAR(150) NULL,
    phone_number VARCHAR(20) NULL,
    email VARCHAR(255) NULL,
    child_dob DATE NULL,
    guardian_name NVARCHAR(150) NULL,
    guardian_phone VARCHAR(20) NULL,
    source VARCHAR(50) NOT NULL CONSTRAINT DF_admission_leads_source DEFAULT 'WALK_IN',
    interested_level_id INT NULL CONSTRAINT FK_admission_leads_levels REFERENCES dbo.levels(id),
    course_code VARCHAR(30) NULL,
    interested_course NVARCHAR(150) NULL,
    placement_score FLOAT NULL,
    status VARCHAR(50) NOT NULL CONSTRAINT DF_admission_leads_status DEFAULT 'NEW',
    student_id VARCHAR(50) NULL,
    consultant_user_id INT NULL,
    converted_at DATETIME2 NULL,
    note NVARCHAR(MAX) NULL,
    created_at DATETIME2 NOT NULL CONSTRAINT DF_admission_leads_created_at DEFAULT SYSUTCDATETIME(),
    updated_at DATETIME2 NULL CONSTRAINT DF_admission_leads_updated_at DEFAULT SYSUTCDATETIME()
);
CREATE NONCLUSTERED INDEX IX_admission_leads_created_at ON dbo.admission_leads(created_at);
CREATE NONCLUSTERED INDEX IX_admission_leads_status ON dbo.admission_leads(status);
CREATE NONCLUSTERED INDEX IX_admission_leads_source ON dbo.admission_leads(source);
CREATE NONCLUSTERED INDEX IX_admission_leads_level ON dbo.admission_leads(interested_level_id);
CREATE NONCLUSTERED INDEX IX_admission_leads_student_id ON dbo.admission_leads(student_id);
GO

-- 3. Bảng sổ cái tài chính 60 tháng (dbo.financial_ledger)
IF OBJECT_ID('dbo.financial_ledger', 'U') IS NOT NULL
    DROP TABLE dbo.financial_ledger;
GO

CREATE TABLE dbo.financial_ledger (
    id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_financial_ledger PRIMARY KEY CLUSTERED,
    period_month VARCHAR(10) NOT NULL,
    student_count INT NOT NULL DEFAULT 0,
    new_enrollments INT NOT NULL DEFAULT 0,
    expected_revenue FLOAT NOT NULL DEFAULT 0,
    total_revenue FLOAT NOT NULL,
    total_expense FLOAT NOT NULL,
    marketing_cost FLOAT NOT NULL DEFAULT 0,
    facility_cost FLOAT NOT NULL DEFAULT 0,
    staff_cost FLOAT NOT NULL DEFAULT 0,
    debt_amount FLOAT NOT NULL DEFAULT 0,
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE UNIQUE NONCLUSTERED INDEX UQ_financial_ledger_period ON dbo.financial_ledger(period_month);
GO

-- 4. Bảng theo dõi học phí chu kỳ hiện tại 387 HS (dbo.tuition_records)
IF OBJECT_ID('dbo.tuition_records', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.tuition_records (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_tuition_records PRIMARY KEY CLUSTERED,
        student_id VARCHAR(50) NOT NULL,
        total_sessions INT NOT NULL DEFAULT 8,
        absent_sessions INT NOT NULL DEFAULT 0,
        prev_status_1 VARCHAR(20) NOT NULL DEFAULT 'PAID',
        prev_status_2 VARCHAR(20) NOT NULL DEFAULT 'PAID',
        has_deduction BIT NOT NULL DEFAULT 0,
        created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
    );
END
GO

-- 5. Bảng lịch sử đóng học phí đa chu kỳ cho huấn luyện AI01 (dbo.tuition_historical_cycles)
IF OBJECT_ID('dbo.tuition_historical_cycles', 'U') IS NOT NULL
    DROP TABLE dbo.tuition_historical_cycles;
GO

CREATE TABLE dbo.tuition_historical_cycles (
    id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_tuition_historical_cycles PRIMARY KEY CLUSTERED,
    cycle_month VARCHAR(10) NOT NULL,
    student_id VARCHAR(50) NOT NULL,
    has_sibling_num INT NOT NULL DEFAULT 0,
    t7_status_code INT NOT NULL DEFAULT 0,
    t8_status_code INT NOT NULL DEFAULT 0,
    is_centre_cancel_deduction INT NOT NULL DEFAULT 0,
    is_student_absent_deduction INT NOT NULL DEFAULT 0,
    absent_sessions INT NOT NULL DEFAULT 0,
    absent_rate_prev FLOAT NOT NULL DEFAULT 0,
    days_since_enrollment INT NOT NULL DEFAULT 90,
    enrollment_month INT NOT NULL DEFAULT 6,
    level_group_code INT NOT NULL DEFAULT 1,
    sibling_payment_risk_flag INT NOT NULL DEFAULT 0,
    paid_streak_2m INT NOT NULL DEFAULT 2,
    tenure_x_absent FLOAT NOT NULL DEFAULT 0,
    target_overdue INT NOT NULL DEFAULT 0
);
CREATE NONCLUSTERED INDEX IX_tuition_hist_student_month ON dbo.tuition_historical_cycles(student_id, cycle_month);
GO

-- 6. Bảng lịch sử hoàn thành khóa & tái đăng ký AI02 (dbo.student_retention_records)
IF OBJECT_ID('dbo.student_retention_records', 'U') IS NOT NULL
    DROP TABLE dbo.student_retention_records;
GO

CREATE TABLE dbo.student_retention_records (
    id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_student_retention_records PRIMARY KEY CLUSTERED,
    student_id VARCHAR(50) NOT NULL,
    student_name NVARCHAR(150) NOT NULL,
    class_name NVARCHAR(80) NOT NULL,
    course_code VARCHAR(30) NOT NULL,
    course_name NVARCHAR(150) NOT NULL,
    level_group VARCHAR(20) NOT NULL,
    level_group_code INT NOT NULL,
    cohort_month VARCHAR(10) NOT NULL,
    record_status VARCHAR(20) NOT NULL, -- 'COMPLETED' hoặc 'COMPLETING'
    attendance_rate FLOAT NOT NULL,
    gpa_score FLOAT NOT NULL,
    score_delta FLOAT NOT NULL DEFAULT 0,
    tuition_late_count INT NOT NULL DEFAULT 0,
    has_sibling INT NOT NULL DEFAULT 0,
    prior_courses_completed INT NOT NULL DEFAULT 0,
    tenure_months INT NOT NULL DEFAULT 3,
    parent_engagement_score FLOAT NOT NULL DEFAULT 0.75,
    homework_rate FLOAT NOT NULL DEFAULT 0.78,
    parent_satisfaction FLOAT NOT NULL DEFAULT 0.78,
    teacher_changed INT NOT NULL DEFAULT 0,
    early_bird_offered INT NOT NULL DEFAULT 0,
    reenrolled INT NOT NULL DEFAULT -1 -- 1: đã tái đăng ký, 0: không tái đăng ký, -1: sắp hoàn thành khóa
);
CREATE NONCLUSTERED INDEX IX_retention_status_cohort ON dbo.student_retention_records(record_status, cohort_month);
GO

-- 7. Bảng lịch sử & kết quả học sinh nghỉ học AI02 (dbo.student_dropout_records)
IF OBJECT_ID('dbo.student_dropout_records', 'U') IS NOT NULL
    DROP TABLE dbo.student_dropout_records;
GO

CREATE TABLE dbo.student_dropout_records (
    id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_student_dropout_records PRIMARY KEY CLUSTERED,
    student_id VARCHAR(50) NOT NULL,
    student_name NVARCHAR(150) NOT NULL,
    class_name NVARCHAR(80) NOT NULL,
    course_code VARCHAR(30) NOT NULL,
    course_name NVARCHAR(150) NOT NULL,
    level_group VARCHAR(20) NOT NULL,
    level_group_code INT NOT NULL,
    observe_month VARCHAR(10) NOT NULL,
    record_status VARCHAR(30) NOT NULL, -- 'ACTIVE_HISTORY', 'DROPPED', 'CURRENT_ACTIVE'
    attendance_rate_recent FLOAT NOT NULL,
    attendance_delta FLOAT NOT NULL DEFAULT 0,
    consecutive_absences INT NOT NULL DEFAULT 0,
    tuition_overdue_cycles INT NOT NULL DEFAULT 0,
    gpa_recent FLOAT NOT NULL,
    gpa_delta FLOAT NOT NULL DEFAULT 0,
    leave_requests_count INT NOT NULL DEFAULT 0,
    has_sibling INT NOT NULL DEFAULT 0,
    tenure_months INT NOT NULL DEFAULT 3,
    dropped INT NOT NULL DEFAULT 0,
    dropout_reason_code VARCHAR(40) NULL,
    dropout_reason NVARCHAR(200) NULL
);
CREATE NONCLUSTERED INDEX IX_dropout_status_month ON dbo.student_dropout_records(record_status, observe_month);
GO

-- 8. Bảng danh sách lớp học & sức chứa phòng học AI02 (dbo.classes)
IF OBJECT_ID('dbo.classes', 'U') IS NOT NULL
    DROP TABLE dbo.classes;
GO

CREATE TABLE dbo.classes (
    id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_classes PRIMARY KEY CLUSTERED,
    class_code VARCHAR(30) NOT NULL,
    class_name NVARCHAR(120) NOT NULL,
    level_name NVARCHAR(60) NOT NULL,
    room_name NVARCHAR(60) NULL,
    schedule_info NVARCHAR(150) NULL,
    current_students INT NOT NULL DEFAULT 0,
    max_students INT NOT NULL DEFAULT 25,
    occupancy_rate_pct FLOAT NOT NULL DEFAULT 0,
    class_status NVARCHAR(60) NULL,
    vn_teacher_code VARCHAR(30) NULL,
    native_teacher_code VARCHAR(30) NULL,
    ta_code VARCHAR(30) NULL
);
CREATE UNIQUE NONCLUSTERED INDEX UQ_classes_code ON dbo.classes(class_code);
GO

-- 9. Bảng sổ quỹ chi tiết & hóa đơn chứng từ AI03 (dbo.cashbook_vouchers)
IF OBJECT_ID('dbo.cashbook_vouchers', 'U') IS NOT NULL
    DROP TABLE dbo.cashbook_vouchers;
GO

CREATE TABLE dbo.cashbook_vouchers (
    id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_cashbook_vouchers PRIMARY KEY CLUSTERED,
    voucher_code VARCHAR(40) NOT NULL,
    record_date DATE NULL,
    category NVARCHAR(120) NULL,
    description NVARCHAR(400) NULL,
    counterparty NVARCHAR(180) NULL,
    payment_method NVARCHAR(80) NULL,
    transaction_type NVARCHAR(40) NULL,
    amount_vnd FLOAT NOT NULL DEFAULT 0,
    approved_by NVARCHAR(120) NULL,
    voucher_status NVARCHAR(80) NULL
);
CREATE NONCLUSTERED INDEX IX_cashbook_date_type ON dbo.cashbook_vouchers(record_date, transaction_type);
GO

-- 10. Bảng lưu vết dự đoán & đối soát sai số thực tế sau triển khai (dbo.ai_prediction_logs)
IF OBJECT_ID('dbo.ai_prediction_logs', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.ai_prediction_logs (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_ai_prediction_logs PRIMARY KEY CLUSTERED,
        prediction_key NVARCHAR(128) NOT NULL,
        service_code NVARCHAR(40) NOT NULL,
        endpoint NVARCHAR(120) NOT NULL,
        target_period NVARCHAR(20) NOT NULL,
        entity_id NVARCHAR(64) NOT NULL DEFAULT 'CENTER',
        prediction_type NVARCHAR(30) NOT NULL,
        predicted_value FLOAT NOT NULL,
        predicted_label INT NULL,
        actual_value FLOAT NULL,
        abs_error FLOAT NULL,
        model_name NVARCHAR(100) NOT NULL,
        model_version NVARCHAR(40) NOT NULL,
        created_at_utc DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
        reconciled_at_utc DATETIME2 NULL
    );
    CREATE UNIQUE NONCLUSTERED INDEX UQ_ai_pred_key ON dbo.ai_prediction_logs(prediction_key);
    CREATE NONCLUSTERED INDEX IX_ai_pred_svc_period ON dbo.ai_prediction_logs(service_code, target_period);
END
GO

-- 11. Phân quyền chỉ đọc nghiêm ngặt cho tài khoản AI [neko_ai_reader] trên toàn bộ bảng nghiệp vụ,
--     và cấp quyền ghi nhật ký đối soát riêng trên bảng dbo.ai_prediction_logs
IF EXISTS (SELECT 1 FROM sys.database_principals WHERE name = 'neko_ai_reader')
BEGIN
    GRANT SELECT ON dbo.levels TO [neko_ai_reader];
    GRANT SELECT ON dbo.admission_leads TO [neko_ai_reader];
    GRANT SELECT ON dbo.financial_ledger TO [neko_ai_reader];
    GRANT SELECT ON dbo.tuition_records TO [neko_ai_reader];
    GRANT SELECT ON dbo.tuition_historical_cycles TO [neko_ai_reader];
    GRANT SELECT ON dbo.student_retention_records TO [neko_ai_reader];
    GRANT SELECT ON dbo.student_dropout_records TO [neko_ai_reader];
    GRANT SELECT ON dbo.classes TO [neko_ai_reader];
    GRANT SELECT ON dbo.cashbook_vouchers TO [neko_ai_reader];
    GRANT SELECT, INSERT, UPDATE ON dbo.ai_prediction_logs TO [neko_ai_reader];

    DENY INSERT, UPDATE, DELETE ON dbo.levels TO [neko_ai_reader];
    DENY INSERT, UPDATE, DELETE ON dbo.admission_leads TO [neko_ai_reader];
    DENY INSERT, UPDATE, DELETE ON dbo.financial_ledger TO [neko_ai_reader];
    DENY INSERT, UPDATE, DELETE ON dbo.tuition_records TO [neko_ai_reader];
    DENY INSERT, UPDATE, DELETE ON dbo.tuition_historical_cycles TO [neko_ai_reader];
    DENY INSERT, UPDATE, DELETE ON dbo.student_retention_records TO [neko_ai_reader];
    DENY INSERT, UPDATE, DELETE ON dbo.student_dropout_records TO [neko_ai_reader];
    DENY INSERT, UPDATE, DELETE ON dbo.classes TO [neko_ai_reader];
    DENY INSERT, UPDATE, DELETE ON dbo.cashbook_vouchers TO [neko_ai_reader];
END
GO
