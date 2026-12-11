from functools import lru_cache

import jwt
from django.conf import settings
from jwt import PyJWKClient


@lru_cache(maxsize=1)
def _jwks_client() -> PyJWKClient:
    return PyJWKClient(settings.OIDC_OP_JWKS_ENDPOINT)


def token_issuers() -> list[str]:
    """localhost и 127.0.0.1 — один хост; Keycloak пишет в iss hostname из KC_HOSTNAME."""
    issuers: list[str] = []
    for base in (settings.KEYCLOAK_BASE, settings.KEYCLOAK_INTERNAL_BASE):
        if not base or base in issuers:
            continue
        issuers.append(base)
        if '://localhost' in base:
            alias = base.replace('://localhost', '://127.0.0.1', 1)
        elif '://127.0.0.1' in base:
            alias = base.replace('://127.0.0.1', '://localhost', 1)
        else:
            continue
        if alias not in issuers:
            issuers.append(alias)
    return issuers


def token_audiences() -> set[str]:
    return {settings.OIDC_RP_CLIENT_ID, 'account'}


def decode_access_token(token: str) -> dict:
    signing_key = _jwks_client().get_signing_key_from_jwt(token).key
    payload = jwt.decode(
        token,
        signing_key,
        algorithms=['RS256'],
        issuer=token_issuers(),
        options={'verify_aud': False},
    )
    if payload.get('azp') != settings.OIDC_RP_CLIENT_ID:
        raise jwt.InvalidTokenError('Токен выдан другому клиенту.')
    aud = payload.get('aud')
    if aud is not None:
        values = {aud} if isinstance(aud, str) else set(aud)
        if token_audiences().isdisjoint(values):
            raise jwt.InvalidTokenError('Токен выдан другому клиенту.')
    return payload
