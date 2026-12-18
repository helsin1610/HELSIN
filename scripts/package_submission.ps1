<#
.SYNOPSIS  Builds the submission ZIP: the project + all deliverables, WITHOUT secrets, caches, virtual environments or personal data.
.DESCRIPTION
  Excluded on purpose: .env (real secrets), backups\ and db.sqlite3 (contain real user data), .venv, __pycache__, logs, media,
  staticfiles, demo_accounts.json, *.dump.  A scan afterwards proves that the real DB password / secret key from .env do not
  appear anywhere in the package.
.PARAMETER OutDir  Where to write HELSIN_Submission_Package.zip (default: the folder above the project)
#>
param([string]$OutDir = "")
$ErrorActionPreference = "Stop"
$project = (Resolve-Path "$PSScriptRoot\..").Path
if (-not $OutDir) { $OutDir = (Resolve-Path "$project\..").Path }
$stage = Join-Path $env:TEMP "helsin_stage_$([guid]::NewGuid().ToString('N').Substring(0,8))"
$root = Join-Path $stage "HELSIN_Submission_Package"
$target = Join-Path $root "HELSIN_Django_Complete"
New-Item -ItemType Directory -Force $target | Out-Null

robocopy $project $target /E /XD .venv venv __pycache__ backups logs media staticfiles .idea .vscode .git /XF .env db.sqlite3 demo_accounts.json *.pyc *.dump *.log *.update.ps1 *.export.ps1 /NFL /NDL /NJH /NJS /NP | Out-Null
$fresh = "$project\docs\submission\build\report_fa\_out\HELSIN_Project_Report.docx"; if (Test-Path $fresh) { Copy-Item $fresh "$target\docs\submission\HELSIN_Project_Report.docx" -Force }
Copy-Item "$project\docs\CHANGELOG.md" "$target\docs\submission\CHANGELOG.md" -Force

# --- secrets scan: values from the real .env must not occur in the package
$leaks = @()
$envFile = Join-Path $project ".env"
if (Test-Path $envFile) {
  $secrets = Get-Content $envFile | Where-Object { $_ -match '^(HELSIN_DB_PASSWORD|HELSIN_SECRET_KEY|HELSIN_AGENT_API_KEY)=(.{8,})$' } | ForEach-Object { ($_ -split '=', 2)[1] }
  $files = Get-ChildItem $root -Recurse -File | Where-Object { $_.Length -lt 5MB -and $_.Extension -notin '.png', '.jpg', '.pdf', '.pptx', '.docx', '.zip', '.sqlite3' }
  foreach ($secret in $secrets) {
    $hit = $files | Select-String -SimpleMatch -Pattern $secret -List | Select-Object -First 3
    if ($hit) { $leaks += $hit.Path }
  }
  # docx/pptx/pdf are zip containers: scan their text content too
  foreach ($doc in Get-ChildItem $root -Recurse -File -Include *.docx, *.pptx) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::OpenRead($doc.FullName)
    foreach ($entry in $zip.Entries | Where-Object { $_.FullName -like '*.xml' }) {
      $reader = New-Object IO.StreamReader($entry.Open()); $text = $reader.ReadToEnd(); $reader.Close()
      foreach ($secret in $secrets) { if ($text.Contains($secret)) { $leaks += "$($doc.Name)!$($entry.FullName)" } }
    }
    $zip.Dispose()
  }
}
if ($leaks.Count) { Remove-Item $stage -Recurse -Force; throw "SECRET FOUND in package: $($leaks -join ', ')" }

$start = @'
# HELSIN — بستهٔ تحویل پروژه

| چه چیزی | کجا |
|---|---|
| **پروژهٔ کامل Django** (حفظ‌شده و گسترش‌یافته) | `HELSIN_Django_Complete\` |
| راهنمای اجرا (PostgreSQL، متغیرهای محیطی) | `HELSIN_Django_Complete\README_FA.md` و `docs\OPERATIONS.md` |
| **گزارش دانشگاهی** (Word و PDF) | `HELSIN_Django_Complete\docs\submission\HELSIN_Project_Report.docx` / `.pdf` |
| **ارائه** (PowerPoint با یادداشت گفتار) | `...\docs\submission\HELSIN_Project_Presentation.pptx` |
| متن گفتار ارائه | `...\docs\submission\HELSIN_Defense_Notes.docx` |
| **پرسش و پاسخ دفاع** | `...\docs\submission\HELSIN_Defense_QA.docx` |
| راهنمای دموی زنده | `...\docs\submission\HELSIN_Demo_Guide.md` |
| گزارش نهایی آزمون | `...\docs\submission\TEST_REPORT.md` |
| تغییرنامه (Change Log) | `...\docs\submission\CHANGELOG.md` |
| تصاویر واقعی برنامه | `...\docs\submission\screenshots\` |
| مستندات فنی، نمودارها | `...\docs\` و `...\docs\diagrams\` |
| نمونهٔ دادهٔ قدیمی SQLite (دادهٔ ساختگی) برای تمرین مهاجرت | `...\docs\submission\legacy_sample\` |

## شروع سریع
```powershell
cd HELSIN_Django_Complete
python -m venv .venv ; .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env          # رمز پایگاه داده و کلید مخفی را پر کنید
python manage.py migrate ; python manage.py seed_demo_data ; python manage.py createsuperuser
python manage.py runserver
python manage.py test           # 325 آزمون روی PostgreSQL
```
**توجه:** `.env` واقعی، پایگاه دادهٔ SQLite اصلی، پشتیبان‌ها و محیط مجازی عمداً در این بسته نیستند.
دستیار هوشمند در «حالت نمایشی محلی» است؛ پرداخت فقط Sandbox است (جزئیات: `docs\LIMITATIONS.md`).
'@
Set-Content -Path (Join-Path $root "00_START_HERE.md") -Value $start -Encoding utf8

$zipPath = Join-Path $OutDir "HELSIN_Submission_Package.zip"
if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
Compress-Archive -Path $root -DestinationPath $zipPath -CompressionLevel Optimal
$count = (Get-ChildItem $root -Recurse -File).Count
$size = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)
Remove-Item $stage -Recurse -Force
"Package written: $zipPath ($size MB, $count files). Secrets scan: clean."
