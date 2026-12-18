<#
.SYNOPSIS  (Re)creates the throw-away DEMO database "helsin_demo": migrate + sample data + demo users.  Your real database is never touched.
.DESCRIPTION
  Uses the connection settings of .env (the app role needs CREATEDB, which docs/OPERATIONS.md grants).
  Afterwards start the demo server on another port:
      $env:HELSIN_DB_NAME = "helsin_demo"; python manage.py runserver 127.0.0.1:8001
  Demo logins are written to demo_accounts.json (git-ignored).
.PARAMETER PgBin   Folder containing psql.exe (omit if psql is on PATH)
.PARAMETER Python  Python interpreter of your virtual environment (default: python)
#>
param([string]$PgBin = "", [string]$Python = "python")
$ErrorActionPreference = "Stop"
$project = Resolve-Path "$PSScriptRoot\.."
Set-Location $project
function EnvValue($name, $default = "") {
  $line = Get-Content ".env" | Where-Object { $_ -like "$name=*" } | Select-Object -First 1
  if ($line) { return ($line -replace "^$name=", "") } else { return $default }
}
$psql = if ($PgBin) { Join-Path $PgBin "psql.exe" } else { "psql" }
$demo = "helsin_demo"
$env:PGPASSWORD = EnvValue "HELSIN_DB_PASSWORD"
$conn = @("-h", (EnvValue "HELSIN_DB_HOST" "127.0.0.1"), "-p", (EnvValue "HELSIN_DB_PORT" "5432"), "-U", (EnvValue "HELSIN_DB_USER"))
& $psql @conn -d postgres -q -c "DROP DATABASE IF EXISTS $demo WITH (FORCE);" 2>$null
& $psql @conn -d postgres -q -c "CREATE DATABASE $demo ENCODING 'UTF8' TEMPLATE template0 LOCALE_PROVIDER icu ICU_LOCALE 'fa-IR' LOCALE 'C';"
Remove-Item Env:PGPASSWORD
$env:PYTHONUTF8 = "1"
$env:HELSIN_DB_NAME = $demo
& $Python manage.py migrate -v 0
& $Python manage.py shell -c "exec(open('scripts/seed_demo_activity.py', encoding='utf-8').read())"
Remove-Item Env:HELSIN_DB_NAME
"Demo database '$demo' is ready. Start it with:  `$env:HELSIN_DB_NAME='$demo'; $Python manage.py runserver 127.0.0.1:8001"
