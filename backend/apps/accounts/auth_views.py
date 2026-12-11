import requests
from django.conf import settings
from drf_spectacular.utils import OpenApiExample, extend_schema
from mozilla_django_oidc.views import (
    OIDCAuthenticationRequestView,
    OIDCLogoutView,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import TokenRateThrottle
from apps.accounts.serializers import TokenRequestSerializer, TokenResponseSerializer


class LoginView(OIDCAuthenticationRequestView):
    """Start authentication in Keycloak."""


class RegistrationView(OIDCAuthenticationRequestView):
    """Start self-registration in Keycloak."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        endpoint_base, _, _ = self.OIDC_OP_AUTH_ENDPOINT.rpartition('/')
        self.OIDC_OP_AUTH_ENDPOINT = f'{endpoint_base}/registrations'


class TokenView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)
    throttle_classes = (TokenRateThrottle,)

    @extend_schema(
        tags=['Auth'],
        summary='Получить JWT',
        description=(
            'Password grant: `username` и `password`. '
            'Обновление: `refresh_token`.'
        ),
        request=TokenRequestSerializer,
        responses={200: TokenResponseSerializer},
        auth=[],
        examples=[
            OpenApiExample(
                'Заявитель',
                value={'username': 'peer', 'password': 'password'},
                request_only=True,
            ),
            OpenApiExample(
                'Админ',
                value={'username': 'desk-admin', 'password': 'password'},
                request_only=True,
            ),
            OpenApiExample(
                'Обновить токен',
                value={'refresh_token': '<refresh_token>'},
                request_only=True,
            ),
        ],
    )
    def post(self, request):
        refresh_token = request.data.get('refresh_token')
        username = request.data.get('username')
        password = request.data.get('password')

        if refresh_token:
            payload = {
                'grant_type': 'refresh_token',
                'refresh_token': refresh_token,
            }
        elif username and password:
            payload = {
                'grant_type': 'password',
                'username': username,
                'password': password,
                'scope': settings.OIDC_RP_SCOPES,
            }
        else:
            return Response(
                {'detail': 'Нужны username и password или refresh_token.'},
                status=400,
            )

        payload.update(
            {
                'client_id': settings.OIDC_RP_CLIENT_ID,
                'client_secret': settings.OIDC_RP_CLIENT_SECRET,
            }
        )
        try:
            keycloak = requests.post(
                settings.OIDC_OP_TOKEN_ENDPOINT,
                data=payload,
                timeout=10,
            )
        except requests.RequestException:
            return Response({'detail': 'Keycloak недоступен.'}, status=503)

        try:
            body = keycloak.json()
        except ValueError:
            return Response({'detail': 'Некорректный ответ Keycloak.'}, status=502)
        return Response(body, status=keycloak.status_code)


logout_view = OIDCLogoutView.as_view()
