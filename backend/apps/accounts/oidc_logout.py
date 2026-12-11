from urllib.parse import urlencode

from django.conf import settings


def keycloak_logout_url(request):
    params = {
        'post_logout_redirect_uri': request.build_absolute_uri(
            settings.LOGOUT_REDIRECT_URL
        ),
    }
    id_token = request.session.get('oidc_id_token')
    if id_token:
        params['id_token_hint'] = id_token
    return f'{settings.OIDC_OP_LOGOUT_ENDPOINT}?{urlencode(params)}'
