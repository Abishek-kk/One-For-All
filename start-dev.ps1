# Starts the Urban ATC stack for local development: backend (reachable from phones on the LAN),
# admin website (http://localhost:5173, proxies /api to the backend) and the Expo dev server.
# Needs backend/.env, admin-web/.env.local and CityServicesMobile/.env.local filled in.
$root = $PSScriptRoot
Start-Process powershell -ArgumentList '-NoExit', '-Command', "Set-Location '$root\backend'; .\.venv\Scripts\python -m alembic upgrade head; .\.venv\Scripts\python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"
Start-Process powershell -ArgumentList '-NoExit', '-Command', "Set-Location '$root\admin-web'; npm run dev"
Start-Process powershell -ArgumentList '-NoExit', '-Command', "Set-Location '$root\CityServicesMobile'; npx expo start"
Write-Host 'Backend http://localhost:8000/docs | Admin http://localhost:5173 | Expo: scan the QR code in its window'
