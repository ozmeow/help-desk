#!/usr/bin/env bash
# Создаёт демо-пользователей в Keycloak (realm helpdesk), если их ещё нет.
set -euo pipefail

KC="${KEYCLOAK_URL:-http://127.0.0.1:8080}"
ADMIN_USER="${KC_BOOTSTRAP_ADMIN_USERNAME:-admin}"
ADMIN_PASSWORD="${KC_BOOTSTRAP_ADMIN_PASSWORD:-admin}"

admin_token="$(
  curl -sf "$KC/realms/master/protocol/openid-connect/token" \
    -d "client_id=admin-cli" \
    -d "username=$ADMIN_USER" \
    -d "password=$ADMIN_PASSWORD" \
    -d "grant_type=password" \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])'
)"

auth=(-H "Authorization: Bearer $admin_token" -H "Content-Type: application/json")

role_json() {
  local name="$1"
  curl -sf "${auth[@]}" "$KC/admin/realms/helpdesk/roles/$name"
}

create_user() {
  local username="$1" email="$2" first="$3" last="$4" role="$5"
  local existing id
  existing="$(
    curl -sf "${auth[@]}" \
      "$KC/admin/realms/helpdesk/users?username=$username&exact=true"
  )"
  id="$(python3 -c 'import json,sys; data=json.load(sys.stdin); print(data[0]["id"] if data else "")' <<<"$existing")"
  if [[ -z "$id" ]]; then
    curl -sf "${auth[@]}" -X POST "$KC/admin/realms/helpdesk/users" \
      -d "$(python3 - <<PY
import json
print(json.dumps({
    "username": "$username",
    "email": "$email",
    "enabled": True,
    "emailVerified": True,
    "firstName": "$first",
    "lastName": "$last",
    "credentials": [{"type": "password", "value": "password", "temporary": False}],
}))
PY
)"
    existing="$(
      curl -sf "${auth[@]}" \
        "$KC/admin/realms/helpdesk/users?username=$username&exact=true"
    )"
    id="$(python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])' <<<"$existing")"
    echo "создан $username"
  else
    echo "уже есть $username"
  fi
  curl -sS "${auth[@]}" -o /dev/null -X POST \
    "$KC/admin/realms/helpdesk/users/$id/role-mappings/realm" \
    -d "[$(role_json "$role")]" || true
}

create_user peer peer@example.ru Иван Иванов requester
create_user anna anna@example.ru Анна Соколова requester
create_user dispatcher dispatcher@example.ru Дарья Диспетчерова dispatcher
create_user worker worker@example.ru Олег Сидоров assignee
create_user electrician electrician@example.ru Павел Электриков assignee
create_user desk-admin desk-admin@example.ru Админ Helpdesk admin

echo "Готово. Пароль у всех: password"
