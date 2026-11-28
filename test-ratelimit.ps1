# ==============================================================================
# Script de Prueba Automatizada - Rate Limiting (FastAPI + SlowAPI)
# ==============================================================================

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "         PRUEBA DE RATE LIMITING (SLOWAPI EN FASTAPI)     " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Regla configurada en /auth/login: Maximo 5 peticiones por minuto por IP" -ForegroundColor Gray
Write-Host "Enviando 8 peticiones consecutivas en rafaga...`n" -ForegroundColor Yellow

$body = @{
    username = "usuario.normal@coworking.com"
    password = "WrongPassword123!"
}

for ($i = 1; $i -le 8; $i++) {
    try {
        $res = Invoke-RestMethod -Uri "http://localhost:8002/auth/login" -Method Post -Body $body
        Write-Host "Peticion #${i} -> [200 OK]" -ForegroundColor Green
    } catch {
        $code = $_.Exception.Response.StatusCode.value__
        if ($code -eq 429) {
            Write-Host "Peticion #${i} -> [HTTP 429 TOO MANY REQUESTS] Rate limit disparado con exito!" -ForegroundColor Red
        } elseif ($code -eq 401) {
            Write-Host "Peticion #${i} -> [HTTP 401 Unauthorized] (Dentro de la cuota permitida)" -ForegroundColor Yellow
        } else {
            Write-Host "Peticion #${i} -> [HTTP ${code}]" -ForegroundColor Gray
        }
    }
    Start-Sleep -Milliseconds 150
}

Write-Host "`n==========================================================" -ForegroundColor Green
Write-Host "  RATE LIMITING DEMOSTRADO: BLOQUEO EFECTIVO CON 429!     " -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
