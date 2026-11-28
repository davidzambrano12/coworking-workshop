# Script de Pruebas Automatizadas - Taller 3
Write-Host "=========================================================="
Write-Host "           INICIANDO VERIFICACION DEL TALLER 3            "
Write-Host "=========================================================="

# 1. Estado de los contenedores
Write-Host "`n[1/6] Verificando contenedores Docker..."
docker compose ps

# 2. Health Checks
Write-Host "`n[2/6] Probando Health Checks..."
try {
    $ordersHealth = Invoke-RestMethod -Uri "http://localhost:8002/health" -Method Get
    Write-Host "  -> orders-service (PostgreSQL): OK"
    $ordersHealth | ConvertTo-Json
} catch {
    Write-Host "  -> Error orders-service: $_"
}

try {
    $analyticsHealth = Invoke-RestMethod -Uri "http://localhost:8003/health" -Method Get
    Write-Host "  -> analytics-service (MongoDB): OK"
    $analyticsHealth | ConvertTo-Json
} catch {
    Write-Host "  -> Error analytics-service: $_"
}

# 3. Migraciones Alembic
Write-Host "`n[3/6] Ejecutando migraciones de Alembic en PostgreSQL..."
docker exec orders-service alembic upgrade head
docker exec orders-service alembic current

# 4. LAB 8: Crear orden en PostgreSQL
Write-Host "`n[4/6] Probando LAB 8 (Creacion de Orden en PostgreSQL)..."
$orderBody = '{"user_email": "david.taller3@coworking.com", "space_id": 1, "hours": 3}'
$createdOrder = Invoke-RestMethod -Uri "http://localhost:8002/orders" -Method Post -Body $orderBody -ContentType "application/json"
Write-Host "  -> Orden creada exitosamente:"
$createdOrder | ConvertTo-Json

Write-Host "`nConsultando lista de ordenes en BD PostgreSQL:"
$ordersList = Invoke-RestMethod -Uri "http://localhost:8002/orders" -Method Get
$ordersList | ConvertTo-Json

# 5. LAB 9: Eventos, Metricas y Logs en MongoDB
Write-Host "`n[5/6] Probando LAB 9 (MongoDB Atlas / Analytics Service)..."

$event1 = '{"space_id": 1, "event_type": "booking", "user_email": "david.taller3@coworking.com", "details": {"duration_hours": 3, "total_price": 45.0}}'
$resEvent1 = Invoke-RestMethod -Uri "http://localhost:8003/events" -Method Post -Body $event1 -ContentType "application/json"
Write-Host "  -> Evento 1 registrado:"
$resEvent1 | ConvertTo-Json

$metric = '{"metric_name": "api_latency_ms", "value": 42.5, "tags": {"service": "orders-service", "endpoint": "/orders"}}'
$resMetric = Invoke-RestMethod -Uri "http://localhost:8003/metrics" -Method Post -Body $metric -ContentType "application/json"
Write-Host "  -> Metrica registrada:"
$resMetric | ConvertTo-Json

$logEntry = '{"level": "INFO", "service": "orders-service", "message": "Orden procesada en PostgreSQL", "extra": {"order_id": 1}}'
$resLog = Invoke-RestMethod -Uri "http://localhost:8003/logs" -Method Post -Body $logEntry -ContentType "application/json"
Write-Host "  -> Log registrado en MongoDB:"
$resLog | ConvertTo-Json

# 6. Queries de Analytics
Write-Host "`n[6/6] Consultando reportes y agregaciones en MongoDB..."
Write-Host "`nEstadisticas del Espacio 1:"
$stats = Invoke-RestMethod -Uri "http://localhost:8003/analytics/space/1" -Method Get
$stats | ConvertTo-Json -Depth 4

Write-Host "`nEspacios Mas Populares:"
$popular = Invoke-RestMethod -Uri "http://localhost:8003/analytics/popular" -Method Get
$popular | ConvertTo-Json -Depth 4

Write-Host "`n=========================================================="
Write-Host "           TODAS LAS PRUEBAS COMPLETADAS                  "
Write-Host "=========================================================="
