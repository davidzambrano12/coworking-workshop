# Informe de Chaos Engineering[cite: 1]

## Test 1: Caída de servicio dependiente[cite: 1]
- **Escenario**: Detención manual del contenedor `catalog-service` mediante el comando `docker compose stop catalog-service` mientras `orders-service` seguía recibiendo tráfico[cite: 1].
- **Impacto**: `orders-service` quedó imposibilitado para validar espacios y calcular tarifas, rechazando de forma controlada las peticiones con error HTTP 503 ("Catalog service unavailable")[cite: 1].
- **Tiempo de detección**: Inmediato (delimitado por la configuración del timeout de conexión de 3 segundos en el cliente HTTPX).
- **Recuperación**: Automática en cuanto el contenedor dependiente fue restaurado (`docker compose start catalog-service`), sin necesidad de reiniciar `orders-service`[cite: 1].

## Test 2: Cambio de contrato sin versionar[cite: 1]
- **Escenario**: Renombramiento del atributo `price_per_hour` por `hourly_rate` en las respuestas JSON del endpoint `/spaces/{space_id}` de `catalog-service` sin previo aviso ni versionado de API[cite: 1].
- **Impacto**: Ruptura de integración en tiempo de ejecución. `orders-service` no pudo procesar la respuesta al no encontrar la clave esperada (`KeyError: 'price_per_hour'`), fallando con código HTTP 500 (Internal Server Error) al intentar crear órdenes[cite: 1].
- **Causa raíz**: Acoplamiento fuerte al esquema de datos en comunicaciones síncronas directas, sumado a la ausencia de políticas de deprecación o versionamiento de endpoints[cite: 1].
- **Solución propuesta**: 
  1. Implementar versionado semántico en los endpoints (por ejemplo, `/api/v1/spaces` conservando `price_per_hour` y `/api/v2/spaces` con `hourly_rate`).
  2. Aplicar pruebas automatizadas de contrato impulsadas por el consumidor (Consumer-Driven Contract Testing) mediante herramientas como Pact.
  3. Utilizar esquemas tolerantes o modelos de deserialización con alias en el cliente consumidor para absorber cambios no disruptivos[cite: 1].