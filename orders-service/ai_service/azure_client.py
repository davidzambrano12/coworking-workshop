import os
from contextlib import contextmanager

from azure.ai.textanalytics import TextAnalyticsClient
from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import AzureError
from fastapi import HTTPException


@contextmanager
def client():
    endpoint = os.getenv("AZURE_ENDPOINT", "").strip()
    key = os.getenv("AZURE_KEY", "").strip()
    if not endpoint or not key:
        raise HTTPException(503, "Configura AZURE_ENDPOINT y AZURE_KEY para usar Azure  AI Language.")
    try:
        with TextAnalyticsClient(endpoint, AzureKeyCredential(key)) as connection:
            yield connection
    except AzureError as exc:
        raise HTTPException(503, "Azure AI Language no pudo procesar la solicitud. Revisa el recurso, las credenciales y su cuota.") from exc


def validate_text(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 5000:
        raise ValueError("El comentario debe contener entre 1 y 5000 caracteres.")
    return text.strip()


def checked(result):
    if result.is_error:
        raise HTTPException(502, "Azure no pudo analizar el documento recibido.")
    return result


def extract_aspects(result):
    return [
        {
            "aspect": opinion.target.text,
            "sentiment": opinion.target.sentiment,
            "assessments": [
                {"text": item.text, "sentiment": item.sentiment, "is_negated": item.is_negated}
                for item in opinion.assessments
            ],
        }
        for sentence in result.sentences
        for opinion in (sentence.mined_opinions or [])
    ]


def analyze_sentiment(feedback_text, language="es"):
    text = validate_text(feedback_text)
    with client() as connection:
        result = checked(connection.analyze_sentiment(
            [text], language=language, show_opinion_mining=True,
        )[0])
    return {
        "sentiment": result.sentiment,
        "confidence": {
            "positive": result.confidence_scores.positive,
            "neutral": result.confidence_scores.neutral,
            "negative": result.confidence_scores.negative,
        },
        "aspects": extract_aspects(result),
    }


def extract_key_phrases(feedback_text, language="es"):
    with client() as connection:
        result = checked(connection.extract_key_phrases(
            [validate_text(feedback_text)], language=language,
        )[0])
    return list(result.key_phrases)


def detect_language(feedback_text):
    with client() as connection:
        result = checked(connection.detect_language([validate_text(feedback_text)])[0])
    return {
        "name": result.primary_language.name,
        "iso6391_name": result.primary_language.iso6391_name,
        "confidence": result.primary_language.confidence_score,
    }


def analyze_feedback(text):
    text = validate_text(text)
    language = detect_language(text)
    code = language["iso6391_name"]
    if not code or code == "(Unknown)":
        raise HTTPException(422, "No fue posible identificar el idioma del comentario.")
    return {
        "sentiment": analyze_sentiment(text, language=code),
        "key_phrases": extract_key_phrases(text, language=code),
        "language": language,
    }
