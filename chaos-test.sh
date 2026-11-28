#!/bin/bash

echo "=== 1. Probando flujo normal (Ambos servicios activos) ==="
curl -s -o /dev/null -w "%{http_code}\n" -X POST "http://localhost:8002/orders?space_id=1&user_email=test@example.com&hours=2"

echo "=== 2. Deteniendo catalog-service ==="
docker-compose stop catalog-service

echo "=== 3. Probando creación de orden con catalog-service caído ==="
curl -i -X POST "http://localhost:8002/orders?space_id=1&user_email=test@example.com&hours=2"

echo -e "\n=== 4. Reiniciando catalog-service ==="
docker-compose start catalog-service
sleep 3

echo "=== 5. Probando flujo recuperado ==="
curl -i -X POST "http://localhost:8002/orders?space_id=1&user_email=test@example.com&hours=2"