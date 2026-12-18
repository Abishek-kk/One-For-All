# Starts the project's local database (PostgreSQL 18 + PostGIS) stored in .localdb\data.
# No Windows service and no administrator rights needed. Stop it with .\stop-db.ps1.
$db = Join-Path $PSScriptRoot '.localdb'
$bin = Join-Path $db 'pgsql\bin'
& "$bin\pg_ctl.exe" -D "$db\data" status *> $null
if ($LASTEXITCODE -eq 0) { Write-Host 'Local database already running (localhost:5432).'; return }
& "$bin\pg_ctl.exe" -D "$db\data" -l "$db\postgres.log" -o '-p 5432 -c listen_addresses=localhost' -w start
