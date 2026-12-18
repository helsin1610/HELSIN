<#
.SYNOPSIS  Creates a compressed PostgreSQL backup (pg_dump custom format) of the HELSIN database.
.DESCRIPTION
  Reads the connection settings from .env (the same variables Django uses) and writes
  backups\helsin-<timestamp>.dump.  Keep backups outside the web root and never commit them.
.PARAMETER PgBin  Folder that contains pg_dump.exe (not needed if it is on PATH)
#>
param([string]$PgBin = "")
$ErrorActionPreference = "Stop"
$project = Resolve-Path "$PSScriptRoot\.."
function EnvValue($name, $default = "") {
  $line = Get-Content (Join-Path $project ".env") | Where-Object { $_ -like "$name=*" } | Select-Object -First 1
  if ($line) { return ($line -replace "^$name=", "") } else { return $default }
}
$exe = if ($PgBin) { Join-Path $PgBin "pg_dump.exe" } else { "pg_dump" }
$dir = Join-Path $project "backups"
New-Item -ItemType Directory -Force $dir | Out-Null
$file = Join-Path $dir ("helsin-{0}.dump" -f (Get-Date -Format "yyyyMMdd-HHmmss"))
$env:PGPASSWORD = EnvValue "HELSIN_DB_PASSWORD"
& $exe -h (EnvValue "HELSIN_DB_HOST" "127.0.0.1") -p (EnvValue "HELSIN_DB_PORT" "5432") -U (EnvValue "HELSIN_DB_USER") `
  -d (EnvValue "HELSIN_DB_NAME" "helsin") -Fc -f $file
Remove-Item Env:PGPASSWORD
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed" }
"Backup written: $file ($([math]::Round((Get-Item $file).Length / 1KB)) KB)"
