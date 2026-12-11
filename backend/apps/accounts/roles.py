from __future__ import annotations

from apps.accounts.models import User

_KEYCLOAK_ROLE_MAP = {
    'requester': User.Role.REQUESTER,
    'requestor': User.Role.REQUESTER,
    'user': User.Role.REQUESTER,
    'assignee': User.Role.ASSIGNEE,
    'executor': User.Role.ASSIGNEE,
    'dispatcher': User.Role.DISPATCHER,
    'aho': User.Role.AHO_HEAD,
    'aho_head': User.Role.AHO_HEAD,
    'admin': User.Role.ADMIN,
    'administrator': User.Role.ADMIN,
}

_ROLE_PRIORITY = (
    User.Role.ADMIN,
    User.Role.AHO_HEAD,
    User.Role.DISPATCHER,
    User.Role.ASSIGNEE,
    User.Role.REQUESTER,
)

_IGNORED_ROLES = {
    'offline_access',
    'uma_authorization',
    'default-roles-helpdesk',
    'account',
    'manage-account',
    'manage-account-links',
    'view-profile',
}


def keycloak_role_names(claims: dict, client_id: str = '') -> list[str]:
    names: list[str] = []
    realm_roles = claims.get('realm_access') or {}
    names.extend(realm_roles.get('roles') or [])

    resource_access = claims.get('resource_access') or {}
    if client_id and client_id in resource_access:
        names.extend((resource_access[client_id] or {}).get('roles') or [])

    extra = claims.get('roles')
    if isinstance(extra, list):
        names.extend(extra)

    return [str(name).strip() for name in names if name]


def django_role_from_claims(claims: dict, client_id: str = '') -> str:
    mapped: set[str] = set()
    for name in keycloak_role_names(claims, client_id=client_id):
        key = name.lower().replace(' ', '_')
        if key in _IGNORED_ROLES or key.startswith('default-roles-'):
            continue
        role = _KEYCLOAK_ROLE_MAP.get(key)
        if role:
            mapped.add(role)

    for role in _ROLE_PRIORITY:
        if role in mapped:
            return role
    return User.Role.REQUESTER


def can_assign_tickets(user) -> bool:
    return getattr(user, 'role', None) in (User.Role.DISPATCHER, User.Role.ADMIN)


def can_view_all_tickets(user) -> bool:
    return getattr(user, 'role', None) in (
        User.Role.DISPATCHER,
        User.Role.AHO_HEAD,
        User.Role.ADMIN,
    )


def can_manage_users(user) -> bool:
    return getattr(user, 'role', None) == User.Role.ADMIN


def merge_role_sources(*sources: dict) -> dict:
    realm_roles: list[str] = []
    extra_roles: list[str] = []
    resource_access: dict[str, list[str]] = {}

    for source in sources:
        if not source:
            continue
        realm_roles.extend((source.get('realm_access') or {}).get('roles') or [])
        extra = source.get('roles')
        if isinstance(extra, list):
            extra_roles.extend(extra)
        for client, access in (source.get('resource_access') or {}).items():
            resource_access.setdefault(client, [])
            resource_access[client].extend((access or {}).get('roles') or [])

    merged: dict = {}
    if realm_roles:
        merged['realm_access'] = {'roles': list(dict.fromkeys(realm_roles))}
    if extra_roles:
        merged['roles'] = list(dict.fromkeys(extra_roles))
    if resource_access:
        merged['resource_access'] = {
            client: {'roles': list(dict.fromkeys(names))}
            for client, names in resource_access.items()
        }
    return merged
