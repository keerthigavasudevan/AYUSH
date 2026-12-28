import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parents[1] / ".env")


class Config:
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=15)
    JWT_TOKEN_LOCATION = ["headers"]
    NOTIFICATION_ADAPTER = os.environ.get("NOTIFICATION_ADAPTER", "console")
    CARRIER_ADAPTER = os.environ.get("CARRIER_ADAPTER", "simulated")
    NOTIFICATION_WEBHOOK_URL = os.environ.get("NOTIFICATION_WEBHOOK_URL")
    CARRIER_WEBHOOK_URL = os.environ.get("CARRIER_WEBHOOK_URL")
