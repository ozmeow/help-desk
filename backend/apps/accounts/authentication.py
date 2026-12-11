from rest_framework.authentication import BaseAuthentication
from rest_framework.authentication import SessionAuthentication as BaseSessionAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.throttling import AnonRateThrottle

import jwt

from apps.accounts.jwt import decode_access_token
from apps.accounts.oidc import KeycloakOIDCBackend


class SessionAuthentication(BaseSessionAuthentication):
    def authenticate_header(self, request):
        return 'Session'


class TokenRateThrottle(AnonRateThrottle):
    scope = 'token'


class KeycloakJWTAuthentication(BaseAuthentication):
    def authenticate(self, request):
        header = request.headers.get('Authorization', '')
        if not header.startswith('Bearer '):
            return None
        token = header.split(' ', 1)[1].strip()
        if not token:
            return None

        try:
            payload = self.decode_token(token)
        except jwt.ExpiredSignatureError as exc:
            raise AuthenticationFailed('Срок действия токена истёк.') from exc
        except jwt.PyJWTError as exc:
            raise AuthenticationFailed('Недействительный токен.') from exc

        if not payload.get('email'):
            raise AuthenticationFailed('В токене нет email.')
        return self.get_or_sync_user(payload), token

    def authenticate_header(self, request):
        return 'Bearer'

    def decode_token(self, token: str) -> dict:
        return decode_access_token(token)

    def get_or_sync_user(self, payload: dict):
        backend = KeycloakOIDCBackend()
        users = list(backend.filter_users_by_claims(payload))
        if users:
            return backend.update_user(users[0], payload)
        return backend.create_user(payload)
