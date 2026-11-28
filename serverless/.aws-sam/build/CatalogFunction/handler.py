import json
import os
import boto3
from datetime import datetime

eventbridge = boto3.client('events')
EVENT_BUS_NAME = os.environ.get('EVENT_BUS_NAME', 'default')

def lambda_handler(event, context):
    try:
        # Manejo de método HTTP
        http_method = event.get('httpMethod', 'POST')
        
        # Parseo del body
        body = {}
        if event.get('body'):
            body = json.loads(event['body']) if isinstance(event['body'], str) else event['body']

        space_id = body.get('space_id', 'space-001')
        status = body.get('status', 'available')  # e.g., 'available', 'reserved', 'maintenance'
        previous_status = body.get('previous_status', 'unknown')

        # Estructura del evento a emitir
        event_payload = {
            "space_id": space_id,
            "status": status,
            "previous_status": previous_status,
            "timestamp": datetime.utcnow().isoformat(),
            "updated_by": body.get('user', 'system')
        }

        # Publicación en Amazon EventBridge
        response = eventbridge.put_events(
            Entries=[
                {
                    'Source': 'catalog.service',
                    'DetailType': 'SpaceChanged',
                    'Detail': json.dumps(event_payload),
                    'EventBusName': EVENT_BUS_NAME
                }
            ]
        )

        return {
            "statusCode": 200,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*"
            },
            "body": json.dumps({
                "message": "Space status updated and event published successfully",
                "eventId": response['Entries'][0].get('EventId'),
                "data": event_payload
            })
        }

    except Exception as e:
        print(f"Error procesando la solicitud: {str(e)}")
        return {
            "statusCode": 500,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*"
            },
            "body": json.dumps({"error": str(e)})
        }