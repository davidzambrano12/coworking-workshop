import os
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import ConnectionFailure
from datetime import datetime, timedelta

# Configuración de conexión a MongoDB Atlas (o local)
MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://mongo-db:27017"
)
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "coworking_analytics")

# Configuración de reintentos y timeouts
client = None
db = None


def get_mongo_client():
    """Obtener cliente MongoDB con manejo de conexión y retry."""
    global client, db
    if client is None:
        try:
            client = MongoClient(
                MONGO_URI,
                serverSelectionTimeoutMS=5000,   # Timeout de selección de servidor
                connectTimeoutMS=10000,          # Timeout de conexión
                socketTimeoutMS=10000,           # Timeout de socket
                maxPoolSize=50,                  # Máximo de conexiones en el pool
                minPoolSize=5,                   # Mínimo de conexiones en el pool
                retryWrites=True,                # Reintentar escrituras automáticamente
                retryReads=True                  # Reintentar lecturas automáticamente
            )
            # Verificar conexión
            client.admin.command('ping')
            db = client[MONGO_DB_NAME]
            print(f"[MongoDB] Conectado exitosamente a {MONGO_DB_NAME}")
            _create_indexes()
        except ConnectionFailure as e:
            print(f"[MongoDB] Error de conexión: {e}")
            raise
    return db


def _create_indexes():
    """Crear índices para optimizar queries de analytics."""
    global db
    if db is not None:
        # Índices para la colección de eventos de uso
        db.usage_events.create_index([("space_id", ASCENDING)])
        db.usage_events.create_index([("timestamp", DESCENDING)])
        db.usage_events.create_index([("event_type", ASCENDING)])
        db.usage_events.create_index([
            ("space_id", ASCENDING),
            ("timestamp", DESCENDING)
        ])

        # Índices para la colección de métricas
        db.metrics.create_index([("metric_name", ASCENDING)])
        db.metrics.create_index([("recorded_at", DESCENDING)])

        # Índice TTL para logs (se borran después de 30 días)
        db.logs.create_index(
            [("created_at", ASCENDING)],
            expireAfterSeconds=30 * 24 * 3600  # 30 días
        )

        print("[MongoDB] Índices creados exitosamente")


def log_usage_event(space_id: int, event_type: str, user_email: str, details: dict = None):
    """Registrar un evento de uso de espacio."""
    database = get_mongo_client()
    event = {
        "space_id": space_id,
        "event_type": event_type,  # "booking", "checkin", "checkout", "cancellation"
        "user_email": user_email,
        "details": details or {},
        "timestamp": datetime.utcnow()
    }
    result = database.usage_events.insert_one(event)
    return str(result.inserted_id)


def log_metric(metric_name: str, value: float, tags: dict = None):
    """Registrar una métrica del sistema."""
    database = get_mongo_client()
    metric = {
        "metric_name": metric_name,
        "value": value,
        "tags": tags or {},
        "recorded_at": datetime.utcnow()
    }
    result = database.metrics.insert_one(metric)
    return str(result.inserted_id)


def log_entry(level: str, service: str, message: str, extra: dict = None):
    """Registrar un log de aplicación."""
    database = get_mongo_client()
    log = {
        "level": level,  # "INFO", "WARNING", "ERROR"
        "service": service,
        "message": message,
        "extra": extra or {},
        "created_at": datetime.utcnow()
    }
    result = database.logs.insert_one(log)
    return str(result.inserted_id)


def get_space_usage_stats(space_id: int, days: int = 30):
    """Obtener estadísticas de uso de un espacio en los últimos N días."""
    database = get_mongo_client()
    since = datetime.utcnow() - timedelta(days=days)

    pipeline = [
        {
            "$match": {
                "space_id": space_id,
                "timestamp": {"$gte": since}
            }
        },
        {
            "$group": {
                "_id": "$event_type",
                "count": {"$sum": 1},
                "last_event": {"$max": "$timestamp"}
            }
        },
        {
            "$sort": {"count": -1}
        }
    ]

    results = list(database.usage_events.aggregate(pipeline))
    return {
        "space_id": space_id,
        "period_days": days,
        "stats": [
            {
                "event_type": r["_id"],
                "count": r["count"],
                "last_event": r["last_event"].isoformat()
            }
            for r in results
        ]
    }


def get_popular_spaces(limit: int = 10, days: int = 30):
    """Obtener los espacios más populares por cantidad de bookings."""
    database = get_mongo_client()
    since = datetime.utcnow() - timedelta(days=days)

    pipeline = [
        {
            "$match": {
                "event_type": "booking",
                "timestamp": {"$gte": since}
            }
        },
        {
            "$group": {
                "_id": "$space_id",
                "booking_count": {"$sum": 1},
                "unique_users": {"$addToSet": "$user_email"}
            }
        },
        {
            "$project": {
                "space_id": "$_id",
                "booking_count": 1,
                "unique_users_count": {"$size": "$unique_users"}
            }
        },
        {
            "$sort": {"booking_count": -1}
        },
        {
            "$limit": limit
        }
    ]

    results = list(database.usage_events.aggregate(pipeline))
    return [
        {
            "space_id": r["_id"],
            "booking_count": r["booking_count"],
            "unique_users": r["unique_users_count"]
        }
        for r in results
    ]


def get_hourly_usage(days: int = 7):
    """Obtener distribución de uso por hora del día."""
    database = get_mongo_client()
    since = datetime.utcnow() - timedelta(days=days)

    pipeline = [
        {
            "$match": {
                "timestamp": {"$gte": since}
            }
        },
        {
            "$group": {
                "_id": {"$hour": "$timestamp"},
                "event_count": {"$sum": 1}
            }
        },
        {
            "$sort": {"_id": 1}
        }
    ]

    results = list(database.usage_events.aggregate(pipeline))
    return [
        {"hour": r["_id"], "event_count": r["event_count"]}
        for r in results
    ]

