import os

from slowapi import Limiter
from slowapi.util import get_remote_address

RATE_LIMIT_INGEST = os.getenv("RATE_LIMIT_INGEST", "30/minute")
RATE_LIMIT_OVERRIDE = os.getenv("RATE_LIMIT_OVERRIDE", "30/minute")
# Kept high enough for local k6 read_load (~370 req/min from one host IP); tighten in prod.
RATE_LIMIT_LIST = os.getenv("RATE_LIMIT_LIST", "600/minute")
RATE_LIMIT_STREAM = os.getenv("RATE_LIMIT_STREAM", "20/minute")

limiter = Limiter(key_func=get_remote_address, headers_enabled=False)