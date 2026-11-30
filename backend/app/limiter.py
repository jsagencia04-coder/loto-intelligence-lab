from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request

from app.config import get_settings


def client_key(request: Request) -> str:
    # Atrás do Nginx, o IP real chega em X-Real-IP (definido pelo proxy, não pelo cliente).
    return request.headers.get("x-real-ip") or get_remote_address(request)


limiter = Limiter(key_func=client_key, default_limits=[get_settings().rate_limit_default])
