-- filepath: scripts/sql/create_table_ai03.sql
-- ==============================================================================
-- T-SQL Script: Khởi tạo bảng dữ liệu cho phân hệ AI03 - Phân tích Tài chính & Dòng tiền
-- Hệ thống: NEKO Edu AI Microservice
-- Bảng: dbo.financial_ledger
-- ==============================================================================

USE [neko_edu_ai];
GO

IF OBJECT_ID('dbo.financial_ledger', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.financial_ledger (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_financial_ledger PRIMARY KEY CLUSTERED,
        period_month VARCHAR(20) NOT NULL,  -- Định dạng YYYY-MM (ví dụ: '2026-11')
        total_revenue FLOAT NOT NULL CONSTRAINT DF_financial_ledger_total_revenue DEFAULT 0.0,
        total_expense FLOAT NOT NULL CONSTRAINT DF_financial_ledger_total_expense DEFAULT 0.0,
        marketing_cost FLOAT NOT NULL CONSTRAINT DF_financial_ledger_marketing_cost DEFAULT 0.0,
        facility_cost FLOAT NOT NULL CONSTRAINT DF_financial_ledger_facility_cost DEFAULT 0.0,
        staff_cost FLOAT NOT NULL CONSTRAINT DF_financial_ledger_staff_cost DEFAULT 0.0,
        debt_amount FLOAT NOT NULL CONSTRAINT DF_financial_ledger_debt_amount DEFAULT 0.0,
        created_at DATETIME2 NOT NULL CONSTRAINT DF_financial_ledger_created_at DEFAULT SYSUTCDATETIME()
    );

    CREATE NONCLUSTERED INDEX IX_financial_ledger_period_month 
        ON dbo.financial_ledger(period_month);

    PRINT N'Đã tạo thành công bảng dbo.financial_ledger.';
END
ELSE
BEGIN
    PRINT N'Bảng dbo.financial_ledger đã tồn tại.';
END
GO
