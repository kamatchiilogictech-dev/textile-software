-- Manual SSMS Migration: Add UNIQUE constraint on tx_products.code
-- Project convention: Run manually in SQL Server Management Studio (SSMS) AFTER taking a database backup.
--
-- Step 0 (REQUIRED): Back up the database first, e.g.:
--   BACKUP DATABASE [tailor_testing] TO DISK = N'C:\backups\tailor_testing_before_uq_code.bak' WITH INIT;
--
-- Step 1: Verify there are no duplicate or NULL codes in tx_products before applying:
SELECT code, COUNT(*) AS cnt
FROM tx_products
WHERE is_deleted = 0
GROUP BY code
HAVING COUNT(*) > 1;

SELECT id, code, name
FROM tx_products
WHERE code IS NULL OR LTRIM(RTRIM(code)) = '';

-- Step 2: Add database-level UNIQUE constraint on tx_products.code (idempotent guard):
IF NOT EXISTS (
    SELECT 1
    FROM sys.key_constraints
    WHERE name = 'UQ_tx_products_code'
      AND parent_object_id = OBJECT_ID('dbo.tx_products')
)
BEGIN
    ALTER TABLE dbo.tx_products
    ADD CONSTRAINT UQ_tx_products_code UNIQUE (code);
END;
GO
