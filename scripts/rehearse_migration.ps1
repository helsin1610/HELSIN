<#
.SYNOPSIS
  Rehearses the SQLite -> PostgreSQL migration on a THROWAWAY database and cross-checks the result with SQL.

.DESCRIPTION
  1. creates an empty scratch PostgreSQL database,
  2. applies all migrations,
  3. runs `manage.py migrate_sqlite_to_postgres` against a copy of the legacy SQLite file,
  4. verifies row counts / prices / stock / order totals independently (SQLite vs PostgreSQL),
  5. proves the safety guard (second run is refused) and that the SQLite file was not modified,
  6. drops the scratch database.
  The real database is never touched.  Output is written to docs/submission/migration_rehearsal.log.

.PARAMETER PgBin     Folder containing psql.exe
.PARAMETER Python    Python interpreter of the project's virtual environment
.PARAMETER SqliteFile  Legacy SQLite file (default: backups/db.pre-postgres.sqlite3, else db.sqlite3)
#>
param(
  [string]$PgBin = "$PSScriptRoot\..\..\_tools\pgsql\bin",
  [string]$Python = "$PSScriptRoot\..\..\_tools\venv\Scripts\python.exe",
  [string]$SqliteFile = "",
  [string]$LogName = "migration_rehearsal.log"
)
$ErrorActionPreference = "Continue"      # native tools write NOTICE lines to stderr; results are checked explicitly below
$project = Resolve-Path "$PSScriptRoot\.."
Set-Location $project
if (-not $SqliteFile) {
  # preference: your own backup/original file, otherwise the synthetic sample shipped with the submission (fictional data only)
  foreach ($candidate in ".\backups\db.pre-postgres.sqlite3", ".\db.sqlite3", ".\docs\submission\legacy_sample\db_legacy_sample.sqlite3") {
    if (Test-Path $candidate) { $SqliteFile = $candidate; break }
  }
}
$log = Join-Path $project "docs\submission\$LogName"
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
$env:PYTHONUTF8 = "1"
$scratch = "helsin_rehearsal"
$psql = Join-Path $PgBin "psql.exe"
$dbPassword = (Get-Content ".env" | Where-Object { $_ -like "HELSIN_DB_PASSWORD=*" }) -replace "^HELSIN_DB_PASSWORD=", ""
$dbUser = ((Get-Content ".env" | Where-Object { $_ -like "HELSIN_DB_USER=*" }) -replace "^HELSIN_DB_USER=", "")
$dbPort = ((Get-Content ".env" | Where-Object { $_ -like "HELSIN_DB_PORT=*" }) -replace "^HELSIN_DB_PORT=", "")
$env:PGPASSWORD = $dbPassword

function Q($sql, $db = $scratch) { & $psql -h 127.0.0.1 -p $dbPort -U $dbUser -d $db -At -c $sql 2>$null }
$out = New-Object System.Collections.Generic.List[string]
function Say($t) { $out.Add($t); Write-Host $t }

Say "=== HELSIN SQLite -> PostgreSQL migration rehearsal ($(Get-Date -Format s)) ==="
Say "source SQLite file : $SqliteFile"
$before = (Get-FileHash $SqliteFile -Algorithm SHA256).Hash
Say "source SHA-256     : $before"
Say "PostgreSQL         : $(Q 'select version();' 'postgres')"

Q "DROP DATABASE IF EXISTS $scratch WITH (FORCE);" "postgres" | Out-Null
Q "CREATE DATABASE $scratch ENCODING 'UTF8' TEMPLATE template0 LOCALE_PROVIDER icu ICU_LOCALE 'fa-IR' LOCALE 'C';" "postgres" | Out-Null
$env:HELSIN_DB_NAME = $scratch
Say "`n[1] scratch database created: $scratch"
& $Python manage.py migrate -v 0 | Out-Null
Say "[2] schema migrations applied"
Say "`n[3] running the transfer command:"
(& $Python manage.py migrate_sqlite_to_postgres --source $SqliteFile --backup-dir "$env:TEMP\helsin_rehearsal_backup" 2>&1 | ForEach-Object { "$_" }) | ForEach-Object { Say "    $_" }

Say "`n[4] independent cross-check (SQLite via Python sqlite3, PostgreSQL via psql):"
$check = @'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
for table in ("auth_user", "products_category", "products_product", "products_order", "products_orderitem"):
    print(table, db.execute(f"select count(*) from {table}").fetchone()[0])
print("price_sum", db.execute("select coalesce(sum(price),0) from products_product").fetchone()[0])
print("stock_sum", db.execute("select coalesce(sum(stock),0) from products_product").fetchone()[0])
print("order_total_sum", db.execute("select coalesce(sum(total_price),0) from products_order").fetchone()[0])
'@
$checkFile = Join-Path $env:TEMP "helsin_sqlite_counts.py"
Set-Content $checkFile $check -Encoding utf8
$src = & $Python -I $checkFile $SqliteFile
$pg = @(
  "auth_user $(Q 'select count(*) from auth_user')",
  "products_category $(Q 'select count(*) from products_category')",
  "products_product $(Q 'select count(*) from products_product')",
  "products_order $(Q 'select count(*) from products_order')",
  "products_orderitem $(Q 'select count(*) from products_orderitem')",
  "price_sum $(Q 'select coalesce(sum(price),0) from products_product')",
  "stock_sum $(Q 'select coalesce(sum(stock),0) from products_product')",
  "order_total_sum $(Q 'select coalesce(sum(total_price),0) from products_order')"
)
$ok = $true
for ($i = 0; $i -lt $src.Count; $i++) {
  $match = ($src[$i].Trim() -eq $pg[$i].Trim())
  if (-not $match) { $ok = $false }
  Say ("    {0,-28} sqlite={1,-8} postgres={2,-8} {3}" -f ($src[$i] -split ' ')[0], ($src[$i] -split ' ')[1], ($pg[$i] -split ' ')[1], $(if ($match) { 'MATCH' } else { 'MISMATCH' }))
}
$orphans = Q "select count(*) from products_orderitem oi left join products_order o on o.id=oi.order_id where o.id is null"
$badTotals = Q "select count(*) from products_order o where o.total_price <> o.subtotal - o.discount_total + o.shipping_fee"
Say "    orphan order items     : $orphans (expected 0)"
Say "    inconsistent totals    : $badTotals (expected 0)"
Say "    sequence next product id: $(Q "select nextval('products_product_id_seq')") (must exceed the largest copied id $(Q 'select max(id) from products_product'))"

Say "`n[5] safety guard: a second run must be refused"
$second = & $Python manage.py migrate_sqlite_to_postgres --source $SqliteFile --backup-dir "$env:TEMP\helsin_rehearsal_backup" 2>&1 | ForEach-Object { "$_" }
$refused = ($second -join ' ') -match 'already has users or orders'
Say "    second run refused: $refused"

$after = (Get-FileHash $SqliteFile -Algorithm SHA256).Hash
Say "`n[6] source file unchanged: $($before -eq $after)"
Remove-Item Env:HELSIN_DB_NAME
Q "DROP DATABASE IF EXISTS $scratch WITH (FORCE);" "postgres" | Out-Null
Say "[7] scratch database dropped"
$verdict = if ($ok -and $orphans -eq '0' -and $badTotals -eq '0' -and $refused -and ($before -eq $after)) { 'REHEARSAL PASSED' } else { 'REHEARSAL FAILED' }
Say "`n=== $verdict ==="
Set-Content -Path $log -Value $out -Encoding utf8
Remove-Item Env:PGPASSWORD
if ($verdict -ne 'REHEARSAL PASSED') { exit 1 }
