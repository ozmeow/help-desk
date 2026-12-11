from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.authentication import KeycloakJWTAuthentication, TokenRateThrottle
from apps.accounts.jwt import decode_access_token, token_issuers
from apps.accounts.models import User
from apps.accounts.oidc import KeycloakOIDCBackend
from apps.accounts.roles import django_role_from_claims, merge_role_sources


class MeViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='ivan',
            email='peer@example.ru',
            password='pass12345',
            first_name='Иван',
            last_name='Иванов',
            phone='+79990000000',
            role=User.Role.REQUESTER,
        )
        self.url = reverse('me')

    def test_without_token_returns_401(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

    def test_with_bearer_token_returns_current_user(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['email'], self.user.email)
        self.assertEqual(str(response.data['id']), str(self.user.id))
        self.assertEqual(response.data['first_name'], self.user.first_name)
        self.assertEqual(response.data['last_name'], self.user.last_name)
        self.assertIsNone(response.data['middle_name'])
        self.assertEqual(response.data['phone'], self.user.phone)
        self.assertEqual(response.data['requester_kind'], 'peer')
        self.assertEqual(response.data['roles'], ['REQUESTER'])


class AuthenticationRoutesTests(TestCase):
    def test_home_redirects_anonymous_user_to_login(self):
        response = self.client.get('/')

        self.assertRedirects(
            response,
            '/api/v1/login/?next=/',
            fetch_redirect_response=False,
        )

    def test_login_starts_keycloak_authentication(self):
        response = self.client.get('/api/v1/login/')
        parsed = urlparse(response.url)
        params = parse_qs(parsed.query)

        self.assertEqual(response.status_code, 302)
        self.assertTrue(parsed.path.endswith('/protocol/openid-connect/auth'))
        self.assertEqual(params['client_id'], ['helpdesk'])
        self.assertEqual(
            params['redirect_uri'],
            ['http://testserver/api/v1/callback/'],
        )

    def test_register_starts_keycloak_registration(self):
        response = self.client.get('/api/v1/register/')
        parsed = urlparse(response.url)
        params = parse_qs(parsed.query)

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            parsed.path.endswith('/protocol/openid-connect/registrations')
        )
        self.assertEqual(
            params['redirect_uri'],
            ['http://testserver/api/v1/callback/'],
        )

    def test_logout_uses_post_and_clears_session(self):
        user = User.objects.create_user(
            username='logout-user',
            email='logout-user@example.ru',
        )
        self.client.force_login(user)

        self.assertEqual(self.client.get('/api/v1/logout/').status_code, 405)

        response = self.client.post('/api/v1/logout/')
        self.assertEqual(response.status_code, 302)
        self.assertNotIn('_auth_user_id', self.client.session)


class RoleMappingTests(SimpleTestCase):
    def test_defaults_to_requester(self):
        self.assertEqual(django_role_from_claims({}), User.Role.REQUESTER)

    def test_maps_realm_role(self):
        claims = {'realm_access': {'roles': ['dispatcher', 'offline_access']}}
        self.assertEqual(django_role_from_claims(claims), User.Role.DISPATCHER)

    def test_highest_role_wins(self):
        claims = {'realm_access': {'roles': ['requester', 'admin']}}
        self.assertEqual(django_role_from_claims(claims), User.Role.ADMIN)

    def test_maps_client_role(self):
        claims = {
            'resource_access': {
                'helpdesk': {'roles': ['assignee']},
            }
        }
        self.assertEqual(
            django_role_from_claims(claims, client_id='helpdesk'),
            User.Role.ASSIGNEE,
        )

    def test_merges_roles_from_access_token_claims(self):
        merged = merge_role_sources(
            {'email': 'desk-admin@example.ru'},
            {'realm_access': {'roles': ['admin']}},
        )
        self.assertEqual(django_role_from_claims(merged), User.Role.ADMIN)


class TokenIssuerTests(SimpleTestCase):
    def test_accepts_localhost_and_loopback(self):
        internal = 'http://keycloak:8080/realms/helpdesk'
        localhost = 'http://localhost:8180/realms/helpdesk'
        loopback = 'http://127.0.0.1:8180/realms/helpdesk'
        for public in (localhost, loopback):
            with self.subTest(public=public), self.settings(KEYCLOAK_BASE=public, KEYCLOAK_INTERNAL_BASE=internal):
                self.assertCountEqual(token_issuers(), [localhost, loopback, internal])


class KeycloakOIDCBackendTests(TestCase):
    def setUp(self):
        self.backend = KeycloakOIDCBackend()
        self.claims = {
            'email': 'peer@example.ru',
            'preferred_username': 'peer',
            'given_name': 'Иван',
            'family_name': 'Иванов',
            'phone_number': '+79990000000',
            'realm_access': {'roles': ['requester']},
        }

    def test_create_user_from_claims(self):
        user = self.backend.create_user(self.claims)
        self.assertEqual(user.email, 'peer@example.ru')
        self.assertEqual(user.username, 'peer')
        self.assertEqual(user.first_name, 'Иван')
        self.assertEqual(user.role, User.Role.REQUESTER)
        self.assertEqual(user.phone, '+79990000000')
        self.assertFalse(user.is_staff)

    def test_create_user_applies_admin_role(self):
        claims = {**self.claims, 'email': 'desk-admin@example.ru'}
        claims['preferred_username'] = 'desk-admin'
        claims['realm_access'] = {'roles': ['admin']}
        user = self.backend.create_user(claims)
        self.assertEqual(user.role, User.Role.ADMIN)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)

    def test_update_keeps_django_assigned_role(self):
        user = self.backend.create_user(self.claims)
        user.role = User.Role.DISPATCHER
        user.save(update_fields=['role'])
        user = self.backend.update_user(user, self.claims)
        self.assertEqual(user.role, User.Role.DISPATCHER)
        self.assertFalse(user.is_staff)

    def test_finds_existing_user_by_email(self):
        created = self.backend.create_user(self.claims)
        found = self.backend.filter_users_by_claims(self.claims)
        self.assertEqual(list(found), [created])

    def test_reads_admin_role_from_access_token_payload(self):
        with (
            patch(
                'mozilla_django_oidc.auth.OIDCAuthenticationBackend.get_userinfo',
                return_value={'email': 'desk-admin@example.ru'},
            ),
            patch(
                'apps.accounts.oidc.decode_access_token',
                return_value={'realm_access': {'roles': ['admin']}},
            ),
        ):
            userinfo = self.backend.get_userinfo('token', '', {})

        self.assertEqual(django_role_from_claims(userinfo), User.Role.ADMIN)


class TokenViewTests(APITestCase):
    def test_requires_credentials(self):
        response = self.client.post('/api/v1/token/', {}, format='json')
        self.assertEqual(response.status_code, 400)

    @patch('apps.accounts.auth_views.requests.post')
    def test_returns_keycloak_tokens(self, mocked_post):
        mocked_post.return_value.status_code = 200
        mocked_post.return_value.json.return_value = {
            'access_token': 'abc',
            'refresh_token': 'def',
            'token_type': 'Bearer',
            'expires_in': 300,
        }

        response = self.client.post(
            '/api/v1/token/',
            {'username': 'peer', 'password': 'password'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['access_token'], 'abc')
        self.assertEqual(response.data['token_type'], 'Bearer')

    @patch.object(TokenRateThrottle, 'get_rate', return_value='1/min')
    @patch('apps.accounts.auth_views.requests.post')
    def test_token_endpoint_is_throttled(self, mocked_post, _rate):
        cache.clear()
        mocked_post.return_value.status_code = 200
        mocked_post.return_value.json.return_value = {'access_token': 'abc'}
        payload = {'username': 'peer', 'password': 'password'}

        first = self.client.post('/api/v1/token/', payload, format='json')
        second = self.client.post('/api/v1/token/', payload, format='json')

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)


class JwtAuthenticationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='ivan',
            email='peer@example.ru',
            first_name='Иван',
            last_name='Иванов',
        )
        self.url = reverse('me')

    def test_invalid_bearer_returns_401(self):
        import jwt as pyjwt

        with patch.object(
            KeycloakJWTAuthentication,
            'decode_token',
            side_effect=pyjwt.InvalidTokenError,
        ):
            response = self.client.get(self.url, HTTP_AUTHORIZATION='Bearer bad')
        self.assertEqual(response.status_code, 401)

    def test_valid_bearer_syncs_user(self):
        with patch.object(
            KeycloakJWTAuthentication,
            'decode_token',
            return_value={
                'email': self.user.email,
                'preferred_username': 'ivan',
                'given_name': 'Иван',
                'family_name': 'Иванов',
                'realm_access': {'roles': ['requester']},
            },
        ):
            response = self.client.get(self.url, HTTP_AUTHORIZATION='Bearer good')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['email'], self.user.email)

    def test_token_from_other_client_is_rejected(self):
        import jwt as pyjwt

        with patch(
            'apps.accounts.jwt.jwt.decode',
            return_value={'azp': 'other-client', 'email': self.user.email},
        ), patch('apps.accounts.jwt._jwks_client') as jwks:
            jwks.return_value.get_signing_key_from_jwt.return_value.key = 'secret'
            with self.assertRaises(pyjwt.InvalidTokenError):
                decode_access_token('header.payload.sig')

    def test_token_with_foreign_audience_is_rejected(self):
        import jwt as pyjwt

        with patch(
            'apps.accounts.jwt.jwt.decode',
            return_value={
                'azp': 'helpdesk',
                'aud': 'other-api',
                'email': self.user.email,
            },
        ), patch('apps.accounts.jwt._jwks_client') as jwks:
            jwks.return_value.get_signing_key_from_jwt.return_value.key = 'secret'
            with self.assertRaises(pyjwt.InvalidTokenError):
                decode_access_token('header.payload.sig')


class OpenAPISchemaTests(APITestCase):
    def test_schema_describes_profiles_lists_and_ticket_actions(self):
        schema = self.client.get(reverse('schema'), HTTP_ACCEPT='application/json').data
        paths = schema['paths']
        components = schema['components']['schemas']

        def response_schema(path, method='get', code='200'):
            response = paths[path][method]['responses'][code]
            body = response['content']['application/json']['schema']
            return components[body['$ref'].split('/')[-1]] if '$ref' in body else body

        self.assertIn('roles', response_schema('/api/v1/me')['properties'])
        for path in ('/api/v1/tickets', '/api/v1/notifications'):
            with self.subTest(path=path):
                page = response_schema(path)
                self.assertEqual(set(page['required']), {'items', 'page', 'total'})
                self.assertEqual(page['properties']['items']['type'], 'array')
        for path in (
            '/api/v1/users', '/api/v1/reference/assignees', '/api/v1/reference/buildings',
            '/api/v1/reference/buildings/{building_id}/floors',
            '/api/v1/reference/floors/{floor_id}/rooms', '/api/v1/tickets/{id}/comments',
        ):
            with self.subTest(path=path):
                self.assertEqual(response_schema(path)['type'], 'array')
        self.assertIn('roles', response_schema('/api/v1/users/{user_id}', 'patch')['properties'])
        detail = response_schema('/api/v1/tickets/{id}')
        self.assertIn('status', detail['required'])
        for field in ('requester', 'assignee_id'):
            self.assertIn(field, detail['properties'])
            self.assertNotIn(field, detail['required'])
        self.assertEqual(components['PriorityEnum']['enum'], ['LOW', 'NORMAL', 'HIGH'])

    def test_schema_is_public_and_documents_api(self):
        response = self.client.get(
            reverse('schema'),
            HTTP_ACCEPT='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('openapi', response.data)
        self.assertIn('/api/v1/tickets', response.data['paths'])
        self.assertIn('/api/v1/token/', response.data['paths'])
        self.assertIn(
            'bearerAuth',
            response.data['components']['securitySchemes'],
        )

    def test_swagger_ui_is_public(self):
        response = self.client.get(reverse('swagger-ui'))

        self.assertEqual(response.status_code, 200)
        self.assertIn('text/html', response['Content-Type'])
