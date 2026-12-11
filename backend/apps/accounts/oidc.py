from django.conf import settings
from jwt import PyJWTError
from mozilla_django_oidc.auth import OIDCAuthenticationBackend

from apps.accounts.jwt import decode_access_token
from apps.accounts.models import User
from apps.accounts.roles import django_role_from_claims, merge_role_sources


class KeycloakOIDCBackend(OIDCAuthenticationBackend):
    def filter_users_by_claims(self, claims):
        email = claims.get('email')
        if not email:
            return self.UserModel.objects.none()
        return self.UserModel.objects.filter(email__iexact=email)

    def get_username(self, claims):
        return claims.get('preferred_username') or claims.get('email')

    def get_userinfo(self, access_token, id_token, payload):
        userinfo = super().get_userinfo(access_token, id_token, payload)
        access_claims = {}
        if access_token:
            try:
                access_claims = decode_access_token(access_token)
            except PyJWTError:
                access_claims = {}
        userinfo.update(merge_role_sources(userinfo, payload, access_claims))
        return userinfo

    def create_user(self, claims):
        user = self.UserModel.objects.create_user(
            username=self.get_username(claims),
            email=claims['email'],
            first_name=claims.get('given_name') or '',
            last_name=claims.get('family_name') or '',
            middle_name=claims.get('middle_name') or claims.get('middleName') or '',
        )
        return self.update_user(user, claims, apply_keycloak_role=True)

    def update_user(self, user, claims, apply_keycloak_role=False):
        updates = {
            'first_name': claims.get('given_name') or user.first_name,
            'last_name': claims.get('family_name') or user.last_name,
            'middle_name': (
                claims.get('middle_name')
                or claims.get('middleName')
                or user.middle_name
            ),
            'email': claims.get('email') or user.email,
            'phone': claims.get('phone_number') or user.phone,
            'requester_kind': claims.get('requester_kind') or user.requester_kind,
        }
        if apply_keycloak_role:
            updates['role'] = django_role_from_claims(
                claims,
                client_id=getattr(settings, 'OIDC_RP_CLIENT_ID', ''),
            )
        changed = []
        for field, value in updates.items():
            if getattr(user, field) != value:
                setattr(user, field, value)
                changed.append(field)
        is_admin = user.role == User.Role.ADMIN
        if user.is_staff != is_admin:
            user.is_staff = is_admin
            changed.append('is_staff')
        if user.is_superuser != is_admin:
            user.is_superuser = is_admin
            changed.append('is_superuser')
        if changed:
            user.save(update_fields=changed)
        return user

    def verify_claims(self, claims):
        return bool(claims.get('email'))
