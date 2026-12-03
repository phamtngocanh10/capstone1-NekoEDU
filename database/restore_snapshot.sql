-- Restore the complete snapshot into a NEW database on SQL Server 17.x+.
-- Edit these two values for the receiving machine. Existing databases are preserved.
USE [master];
GO

DECLARE @DatabaseName sysname = N'NEKO_EDU';
DECLARE @BackupFile nvarchar(4000) = N'C:\NekoEDU-backup\NEKO_EDU.bak';

IF DB_ID(@DatabaseName) IS NOT NULL
    THROW 51000, 'The target database already exists. Choose a new database name; this script does not overwrite existing data.', 1;

IF CONVERT(int, SERVERPROPERTY('ProductMajorVersion')) < 17
    THROW 51001, 'This backup requires SQL Server engine 17.x or newer.', 1;

DECLARE @DataRoot nvarchar(4000) = CONVERT(nvarchar(4000), SERVERPROPERTY('InstanceDefaultDataPath'));
DECLARE @LogRoot nvarchar(4000) = CONVERT(nvarchar(4000), SERVERPROPERTY('InstanceDefaultLogPath'));

IF NULLIF(@DataRoot, N'') IS NULL OR NULLIF(@LogRoot, N'') IS NULL
    THROW 51002, 'Configure the target SQL Server default data/log directories before restoring.', 1;

IF RIGHT(@DataRoot, 1) NOT IN (N'\', N'/')
    SET @DataRoot += CASE WHEN CHARINDEX(N'/', @DataRoot) > 0 THEN N'/' ELSE N'\' END;
IF RIGHT(@LogRoot, 1) NOT IN (N'\', N'/')
    SET @LogRoot += CASE WHEN CHARINDEX(N'/', @LogRoot) > 0 THEN N'/' ELSE N'\' END;

DECLARE @DataFile nvarchar(4000) = @DataRoot + @DatabaseName + N'.mdf';
DECLARE @LogFile nvarchar(4000) = @LogRoot + @DatabaseName + N'_log.ldf';

RESTORE VERIFYONLY FROM DISK = @BackupFile WITH CHECKSUM;

RESTORE DATABASE @DatabaseName
FROM DISK = @BackupFile
WITH MOVE N'NEKO_EDU' TO @DataFile,
     MOVE N'NEKO_EDU_log' TO @LogFile,
     CHECKSUM,
     RECOVERY,
     STATS = 10;

DECLARE @CheckSql nvarchar(max) = N'DBCC CHECKDB (' + QUOTENAME(@DatabaseName, '''') + N') WITH NO_INFOMSGS, ALL_ERRORMSGS;';
EXEC sys.sp_executesql @CheckSql;

SELECT @DatabaseName AS restored_database;
