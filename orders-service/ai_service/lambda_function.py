"""Entrada para AWS Lambda. Empaquetar ai_service y sus dependencias."""
import base64
import json

from fastapi import HTTPException
from ai_service.azure_client import analyze_feedback


def lambda_handler(event, context):
    try:
        body = event.get("body", {})
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body, validate=True).decode("utf-8")
        if isinstance(body, str):
            body = json.loads(body)
        if not isinstance(body, dict):
            raise ValueError("El cuerpo debe ser un objeto JSON.")
        result = analyze_feedback(body.get("text", body.get("feedback", "")))
        status = 200
    except (ValueError, UnicodeError):
        status, result = 400, {"error": "Envía un comentario válido de entre 1 y 5000 caracteres."}
    except HTTPException as exc:
        status, result = exc.status_code, {"error": exc.detail}
    except Exception:
        status, result = 500, {"error": "No fue posible analizar el comentario."}
    return {"statusCode": status, "headers": {"Content-Type": "application/json"}, "body": json.dumps(result, ensure_ascii=False)}
