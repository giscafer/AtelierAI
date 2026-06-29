import os
import uuid

from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv())

# ADK 应用标识；见 config/env_vars.py → APP_NAME
APP_NAME = os.getenv("APP_NAME", str(uuid.uuid4()))
