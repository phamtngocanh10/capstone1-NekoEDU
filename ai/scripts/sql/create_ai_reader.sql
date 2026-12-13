:setvar AI_LOGIN "neko_ai_reader"
:setvar AI_PASSWORD "replace-at-runtime"

USE [master];
IF NOT EXISTS (SELECT 1 FROM sys.sql_logins WHERE name = '$(AI_LOGIN)')
BEGIN
    DECLARE @create_login nvarchar(max) =
        N'CREATE LOGIN ' + QUOTENAME('$(AI_LOGIN)') +
        N' WITH PASSWORD = ' + QUOTENAME('$(AI_PASSWORD)', '''') +
        N', CHECK_POLICY = ON, CHECK_EXPIRATION = OFF;';
    EXEC (@create_login);
END;

USE [neko_edu_ai];
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = '$(AI_LOGIN)')
    CREATE USER [$(AI_LOGIN)] FOR LOGIN [$(AI_LOGIN)];

GRANT SELECT ON dbo.admission_leads TO [$(AI_LOGIN)];
GRANT SELECT ON dbo.levels TO [$(AI_LOGIN)];
DENY INSERT, UPDATE, DELETE ON dbo.admission_leads TO [$(AI_LOGIN)];
DENY INSERT, UPDATE, DELETE ON dbo.levels TO [$(AI_LOGIN)];

