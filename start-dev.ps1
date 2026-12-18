# Starts the Urban ATC prototype: local database, backend (reachable from phones on the LAN),
# admin website (http://localhost:5173) and the Expo dev server for the mobile app.
# Missing demo accounts (password UrbanATC@2026) are created on each start; existing ones are kept.
$root = $PSScriptRoot
& "$root\start-db.ps1"
$env:OPENBLAS_NUM_THREADS = '1'
Start-Process powershell -ArgumentList '-NoExit', '-Command', "`$env:OPENBLAS_NUM_THREADS='1'; Set-Location '$root\backend'; .\.venv\Scripts\python -m alembic upgrade head; .\.venv\Scripts\python -m app.auth.demo_users; .\.venv\Scripts\python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"
Start-Process powershell -ArgumentList '-NoExit', '-Command', "Set-Location '$root\admin-web'; npm run dev"
Start-Process powershell -ArgumentList '-NoExit', '-Command', "Set-Location '$root\CityServicesMobile'; npx expo start"
Write-Host 'Backend http://localhost:8000/docs | Admin http://localhost:5173 | Expo: scan the QR code in its window'
