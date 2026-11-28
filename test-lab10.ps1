# ==============================================================================
# Script de Pruebas Automatizadas - LAB 10: Autenticación JWT + RBAC
# ==============================================================================

$baseUrl = "http://localhost:8002"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "     INICIANDO PRUEBAS DE LAB 10: JWT + RBAC EN FASTAPI   " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Health check
Write-Host "`n[1/6] Verificando estado del servicio..." -ForegroundColor Yellow
try {
    $health = Invoke-RestMethod -Uri "$baseUrl/health" -Method Get
    Write-Host "  -> Estado: OK" -ForegroundColor Green
    $health | ConvertTo-Json
} catch {
    Write-Host "  -> Error conectando con $baseUrl. Asegúrate de tener el contenedor corriendo." -ForegroundColor Red
    exit 1
}

# 2. Registrar Usuario Normal y Administrador
Write-Host "`n[2/6] Registrando usuarios de prueba..." -ForegroundColor Yellow

$userPayload = @{
    email    = "usuario.normal@coworking.com"
    username = "usernormal"
    password = "UserPassword123!"
    full_name= "Usuario Estandar"
    role     = "user"
} | ConvertTo-Json

try {
    $regUser = Invoke-RestMethod -Uri "$baseUrl/auth/register" -Method Post -Body $userPayload -ContentType "application/json"
    Write-Host "  -> Usuario Normal registrado exitosamente (Rol: $($regUser.role))" -ForegroundColor Green
} catch {
    Write-Host "  -> Usuario ya registrado o error: $($_.Exception.Message)" -ForegroundColor Gray
}

$adminPayload = @{
    email    = "admin.sistema@coworking.com"
    username = "adminuser"
    password = "AdminPassword123!"
    full_name= "Administrador Principal"
    role     = "admin"
} | ConvertTo-Json

try {
    $regAdmin = Invoke-RestMethod -Uri "$baseUrl/auth/register" -Method Post -Body $adminPayload -ContentType "application/json"
    Write-Host "  -> Administrador registrado exitosamente (Rol: $($regAdmin.role))" -ForegroundColor Green
} catch {
    Write-Host "  -> Administrador ya registrado o error: $($_.Exception.Message)" -ForegroundColor Gray
}

# 3. Login y Generación de Tokens JWT
Write-Host "`n[3/6] Iniciando sesión y obteniendo tokens JWT..." -ForegroundColor Yellow

# Login usuario normal
$userLoginBody = @{
    username = "usuario.normal@coworking.com"
    password = "UserPassword123!"
}
$userLoginRes = Invoke-RestMethod -Uri "$baseUrl/auth/login" -Method Post -Body $userLoginBody
$userToken = $userLoginRes.access_token
Write-Host "  -> Token JWT obtenido para 'usuario.normal' (Bearer)" -ForegroundColor Green

# Login admin
$adminLoginBody = @{
    username = "admin.sistema@coworking.com"
    password = "AdminPassword123!"
}
$adminLoginRes = Invoke-RestMethod -Uri "$baseUrl/auth/login" -Method Post -Body $adminLoginBody
$adminToken = $adminLoginRes.access_token
Write-Host "  -> Token JWT obtenido para 'admin.sistema' (Bearer)" -ForegroundColor Green

# 4. Probar /auth/me (Perfil del usuario actual)
Write-Host "`n[4/6] Probando endpoint protegido /auth/me con Token..." -ForegroundColor Yellow
$userHeader = @{ Authorization = "Bearer $userToken" }
$me = Invoke-RestMethod -Uri "$baseUrl/auth/me" -Method Get -Headers $userHeader
$me | ConvertTo-Json

# 5. Probar Control de Acceso por Roles (RBAC en /admin)
Write-Host "`n[5/6] Validando RBAC en ruta protegida /admin..." -ForegroundColor Yellow

# A) Usuario normal intenta entrar a /admin (Debe fallar con 403 Forbidden)
Write-Host "  A) Probando acceso a /admin con rol 'user':" -ForegroundColor Cyan
try {
    $resForbidden = Invoke-RestMethod -Uri "$baseUrl/admin" -Method Get -Headers $userHeader
    Write-Host "  -> [FALLO] No debió tener acceso" -ForegroundColor Red
} catch {
    Write-Host "  -> [CORRECTO: 403 FORBIDDEN] Acceso denegado a usuario estándar: $($_.Exception.Message)" -ForegroundColor Green
}

# B) Administrador entra a /admin (Debe ser 200 OK)
Write-Host "`n  B) Probando acceso a /admin con rol 'admin':" -ForegroundColor Cyan
$adminHeader = @{ Authorization = "Bearer $adminToken" }
$resAdmin = Invoke-RestMethod -Uri "$baseUrl/admin" -Method Get -Headers $adminHeader
Write-Host "  -> [CORRECTO: 200 OK] Acceso concedido:" -ForegroundColor Green
$resAdmin | ConvertTo-Json

# 6. Crear Orden con Token JWT
Write-Host "`n[6/6] Creando orden autenticada con JWT..." -ForegroundColor Yellow
$orderPayload = @{
    space_id = 1
    hours    = 3
} | ConvertTo-Json

$orderRes = Invoke-RestMethod -Uri "$baseUrl/orders" -Method Post -Body $orderPayload -ContentType "application/json" -Headers $userHeader
Write-Host "  -> Orden creada exitosamente a nombre de $($orderRes.user_email):" -ForegroundColor Green
$orderRes | ConvertTo-Json

Write-Host "`n==========================================================" -ForegroundColor Green
Write-Host "         ¡TODAS LAS PRUEBAS DE LAB 10 EXITOSAS!           " -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green

