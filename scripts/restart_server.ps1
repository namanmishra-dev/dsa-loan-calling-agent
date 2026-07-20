$p = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue
if ($p) {
    $p | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
}
Start-Process -NoNewWindow -FilePath 'c:/Users/NAMAN/OneDrive/Desktop/New folder (5)/dsa calling agent/.venv/Scripts/python.exe' -ArgumentList '-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000'
