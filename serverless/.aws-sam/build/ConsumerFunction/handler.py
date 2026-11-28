import json
import os
import urllib.request
from datetime import datetime

ORDERS_SERVICE_URL = os.environ.get('ORDERS_SERVICE_URL', 'http://orders-service.local:8000/api/v1/sync-catalog')

def lambda_handler(event, context):
    print(f"Batch recibido con {len(event.get('Records', []))} registros.")
    
    for record in event.get('Records', []):
        try:
            # SQS entrega el mensaje en 'body'
            sqs_body = json.loads(record['body'])
            
            # Si el evento vino de EventBridge a través de SQS, el detalle viene en 'detail'
            event_detail = sqs_body.get('detail', sqs_body)
            detail_type = sqs_body.get('detail-type', 'DirectMessage')
            
            print(f"Procesando evento tipo [{detail_type}]: {event_detail}")

            # Notificar al orders-service (FastAPI/ECS)
            payload = json.dumps({
                "source_event": detail_type,
                "data": event_detail,
                "processed_at": datetime.utcnow().isoformat()
            }).encode('utf-8')

            req = urllib.request.Request(
                ORDERS_SERVICE_URL,
                data=payload,
                headers={'Content-Type': 'application/json'},
                method='POST'
            )

            try:
                with urllib.request.urlopen(req, timeout=5) as response:
                    print(f"Respuesta de orders-service: {response.status}")
            except Exception as http_err:
                print(f"[Simulación / Aviso] No se pudo contactar orders-service directamente: {http_err}")
                # En desarrollo o pruebas locales sin VPC/ECS activo, continuamos el flujo

        except Exception as err:
            print(f"Error procesando registro individual: {str(err)}")
            raise err  # Provoca reintento en SQS o envío a Dead-Letter Queue (DLQ)

    return {
        "statusCode": 200,
        "body": json.dumps({"status": "Batch processed successfully"})
    }