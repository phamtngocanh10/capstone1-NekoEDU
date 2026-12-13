-- filepath: scripts/sql/create_table_ai01.sql
-- ==============================================================================
-- T-SQL Script: Khởi tạo bảng dữ liệu cho phân hệ AI01 - Học phí & Công nợ
-- Hệ thống: NEKO Edu AI Microservice
-- Bảng: dbo.tuition_records
-- ==============================================================================

USE [neko_edu_ai];
GO

IF OBJECT_ID('dbo.tuition_records', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.tuition_records (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_tuition_records PRIMARY KEY CLUSTERED,
        student_id VARCHAR(50) NOT NULL,
        total_sessions INT NOT NULL CONSTRAINT DF_tuition_records_total_sessions DEFAULT 8,
        absent_sessions INT NOT NULL CONSTRAINT DF_tuition_records_absent_sessions DEFAULT 0,
        prev_status_1 VARCHAR(50) NULL,  -- Trạng thái kỳ T-2 (ví dụ: PAID, PENDING, OVERDUE)
        prev_status_2 VARCHAR(50) NULL,  -- Trạng thái kỳ T-1 (ví dụ: PAID, PENDING, OVERDUE)
        has_deduction BIT NOT NULL CONSTRAINT DF_tuition_records_has_deduction DEFAULT 0,
        created_at DATETIME2 NOT NULL CONSTRAINT DF_tuition_records_created_at DEFAULT SYSUTCDATETIME()
    );

    CREATE NONCLUSTERED INDEX IX_tuition_records_student_id 
        ON dbo.tuition_records(student_id);

    PRINT N'Đã tạo thành công bảng dbo.tuition_records.';
END
ELSE
BEGIN
    PRINT N'Bảng dbo.tuition_records đã tồn tại.';
END
GO
