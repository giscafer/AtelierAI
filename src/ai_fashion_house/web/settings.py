import os
import uuid

from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv())

APP_NAME = os.getenv("APP_NAME", str(uuid.uuid4()))
