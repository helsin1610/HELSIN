<#
.SYNOPSIS  Restores a backup made by backup_postgres.ps1 into a database (default: a NEW database, never the live one).
.PARAMETER Dump      Path of the .dump file
.PARAMETER TargetDb  Database to restore into; it is created if missing.  Refuses to overwrite the configured live database
                     unless -AllowLive is given.
.PARAMETER PgBin     Folder that contains psql.exe / pg_restore.exe
#>
param(
  [Parameter(Mandatory = $true)][string]$Dump,
  [string]$TargetDb = "helsin_restored",
  [string]$PgBin = "",
  [switch]$AllowLive
)
$ErrorActionPreference = "Stop"
$project = Resolve-Path "$PSScriptRoot\.."
function EnvValue($name, $default = "") {
  $line = Get-Content (Join-Path $project ".env") | Where-Object { $_ -like "$name=*" } | Select-Object -First 1
  if ($line) { return ($line -replace "^$name=", "") } else { return $default }
}
$live = EnvValue "HELSIN_DB_NAME" "helsin"
if ($TargetDb -eq $live -and -not $AllowLive) { throw "Refusing to restore over the live database '$live'. Restore to a new name, check it, then switch (or pass -AllowLive)." }
function Tool($n) { if ($PgBin) { Join-Path $PgBin "$n.exe" } else { $n } }
$env:PGPASSWORD = EnvValue "HELSIN_DB_PASSWORD"
$common = @("-h", (EnvValue "HELSIN_DB_HOST" "127.0.0.1"), "-p", (EnvValue "HELSIN_DB_PORT" "5432"), "-U", (EnvValue "HELSIN_DB_USER"))
$exists = & (Tool "psql") @common -d postgres -At -c "select 1 from pg_database where datname='$TargetDb'" 2>$null
if (-not $exists) {
  & (Tool "psql") @common -d postgres -q -c "CREATE DATABASE `"$TargetDb`" ENCODING 'UTF8' TEMPLATE template0 LOCALE_PROVIDER icu ICU_LOCALE 'fa-IR' LOCALE 'C';"
}
& (Tool "pg_restore") @common -d $TargetDb --no-owner --clean --if-exists $Dump
Remove-Item Env:PGPASSWORD
"Restored $Dump into database '$TargetDb'. Verify the data, then point HELSIN_DB_NAME at it if you want to use it."
