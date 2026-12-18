# Stops the project's local database (data stays in .localdb\data).
$db = Join-Path $PSScriptRoot '.localdb'
& "$db\pgsql\bin\pg_ctl.exe" -D "$db\data" -m fast stop
