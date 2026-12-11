from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from mozilla_django_oidc.views import OIDCAuthenticationCallbackView
from rest_framework.permissions import AllowAny

from apps.accounts.auth_views import LoginView, RegistrationView, TokenView, logout_view
from apps.accounts.urls import urlpatterns as accounts_urls
from apps.catalog.urls import urlpatterns as catalog_urls
from apps.locations.urls import urlpatterns as locations_urls
from apps.notifications.urls import urlpatterns as notifications_urls
from apps.tickets.urls import urlpatterns as tickets_urls

urlpatterns = [
    path(
        'schema/',
        SpectacularAPIView.as_view(permission_classes=(AllowAny,)),
        name='schema',
    ),
    path(
        'swagger/',
        SpectacularSwaggerView.as_view(
            url_name='schema',
            permission_classes=(AllowAny,),
        ),
        name='swagger-ui',
    ),
    path('login/', LoginView.as_view(), name='oidc_authentication_init'),
    path('register/', RegistrationView.as_view(), name='user_registration'),
    path(
        'callback/',
        OIDCAuthenticationCallbackView.as_view(),
        name='oidc_authentication_callback',
    ),
    path('logout/', logout_view, name='oidc_logout'),
    path('token/', TokenView.as_view(), name='api_token'),
    *accounts_urls,
    *catalog_urls,
    *locations_urls,
    *tickets_urls,
    *notifications_urls,
]
