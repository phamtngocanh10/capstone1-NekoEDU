-- filepath: scripts/sql/create_table_ai02.sql
-- ==============================================================================
-- T-SQL Script: Khởi tạo bảng dữ liệu cho phân hệ AI02 - Tuyển sinh & Lead Conversion
-- Hệ thống: NEKO Edu AI Microservice
-- Bảng: dbo.levels, dbo.admission_leads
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

    PRINT N'Đã tạo thành công bảng dbo.levels.';
END
ELSE
BEGIN
    PRINT N'Bảng dbo.levels đã tồn tại.';
END
GO

-- 2. Bảng quản lý Lead tuyển sinh (dbo.admission_leads)
IF OBJECT_ID('dbo.admission_leads', 'U') IS NOT NULL
BEGIN
    DROP TABLE dbo.admission_leads;
    PRINT N'Đã xóa bảng dbo.admission_leads cũ để tái tạo cấu trúc chuẩn.';
END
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

CREATE NONCLUSTERED INDEX IX_admission_leads_created_at 
    ON dbo.admission_leads(created_at);

CREATE NONCLUSTERED INDEX IX_admission_leads_status 
    ON dbo.admission_leads(status);

CREATE NONCLUSTERED INDEX IX_admission_leads_source 
    ON dbo.admission_leads(source);

CREATE NONCLUSTERED INDEX IX_admission_leads_level 
    ON dbo.admission_leads(interested_level_id);

PRINT N'Đã tạo thành công bảng dbo.admission_leads.';
GO

-- 3. Phân quyền bảo mật cho tài khoản AI (neko_ai_reader)
IF EXISTS (SELECT 1 FROM sys.database_principals WHERE name = 'neko_ai_reader')
BEGIN
    GRANT SELECT ON dbo.admission_leads TO [neko_ai_reader];
    GRANT SELECT ON dbo.levels TO [neko_ai_reader];
    DENY INSERT, UPDATE, DELETE ON dbo.admission_leads TO [neko_ai_reader];
    DENY INSERT, UPDATE, DELETE ON dbo.levels TO [neko_ai_reader];
    PRINT N'Đã cấp quyền SELECT và DENY INSERT/UPDATE/DELETE cho neko_ai_reader.';
END
GO
