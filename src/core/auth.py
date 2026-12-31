import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.core.config import settings


bearer_scheme = HTTPBearer(auto_error=False)
JWT_ALGORITHM = "HS256"


def get_current_solicitante(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)
) -> str:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciais ausentes ou inválidas",
        headers={"WWW-Authenticate": "Bearer"}
    )

    if credentials is None:
        raise unauthorized

    secret_key = settings.jwt_secret_key
    if secret_key is None or len(secret_key.encode("utf-8")) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Autenticação JWT não configurada"
        )

    try:
        claims = jwt.decode(
            credentials.credentials,
            secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "sub"]}
        )
    except jwt.InvalidTokenError:
        raise unauthorized from None

    solicitante_id = claims.get("sub")
    if not isinstance(solicitante_id, str) or not solicitante_id.strip():
        raise unauthorized

    return solicitante_id
