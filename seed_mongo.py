# seed_mongo.py
import os
import json
from datetime import datetime
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DB = os.getenv("MONGO_DB", "flightops")
COLLECTION = os.getenv("MONGO_COLLECTION", "flightLegs")

client = MongoClient(MONGO_URI)
db = client[DB]
col = db[COLLECTION]

doc = {
    "flightLegState": {
        "carrier": "6E",
        "flightNumber": 215,
        "dateOfOrigin": "2024-06-23",
        "startStation": "DEL",
        "endStation": "BOM",
        "scheduledStartTime": "2024-06-23T09:30:00",
        "scheduledEndTime": "2024-06-23T11:30:00",
        "operation": {
            "actualTimes": {"offBlock": "2024-06-23T10:05:00", "onBlock": "2024-06-23T12:05:00"},
            "estimatedTimes": {}
        },
        "delays": {"total": "00:35", "reasons": [{"code": "ATC", "minutes": 15}, {"code": "TECH", "minutes": 20}]},
        "pax": {"passengerCount": 180},
        "crewConnections": [],
        "equipment": {"plannedAircraftType": "A320", "aircraftRegistration": "VT-ABC"},
        "flightStatus": "LANDED"
    },
    "ingestedAt": datetime.utcnow()
}

res = col.insert_one(doc)
print("Inserted id:", res.inserted_id)
