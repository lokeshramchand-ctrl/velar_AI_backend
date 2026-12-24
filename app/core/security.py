import hmac
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import Settings
from app.core.exceptions import AuthenticationError

_ALGORITHM = "HS256"


class TokenService:
    """Exchanges an API key for a short-lived JWT, and verifies that JWT on later calls."""

    def __init__(self, settings: Settings) -> None:
        self._owners_by_key = settings.owners_by_key
        self._secret = settings.jwt_secret.get_secret_value()
        self._ttl = timedelta(minutes=settings.jwt_ttl_minutes)

    def issue(self, api_key: str) -> str:
        owner_id = self._owner_of(api_key)
        claims = {"sub": owner_id, "exp": datetime.now(UTC) + self._ttl}
        return jwt.encode(claims, self._secret, algorithm=_ALGORITHM)

    def verify(self, token: str) -> str:
        """Return the owner ID the token was issued to."""
        try:
            claims = jwt.decode(
                token, self._secret, algorithms=[_ALGORITHM], options={"require": ["sub", "exp"]}
            )
        except jwt.InvalidTokenError as error:
            raise AuthenticationError("Invalid or expired token") from error
        return claims["sub"]

    def _owner_of(self, api_key: str) -> str:
        # Compare against every key in constant time, so timing reveals nothing about a near miss.
        matches = [
            owner
            for key, owner in self._owners_by_key.items()
            if hmac.compare_digest(key.encode(), api_key.encode())
        ]
        if not matches:
            raise AuthenticationError("Invalid API key")
        return matches[0]
