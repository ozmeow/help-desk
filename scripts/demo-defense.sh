#!/usr/bin/env bash
# Пошаговый прогон сценария защиты Help Desk.
# Показывает: JWT, справочники (тип/категория/помещение), сервисную и аварийную
# заявки, ЖЦ, RBAC (403/404/405/409), смену роли.
# После каждого шага ждёт Enter. Без пауз: DEMO_PAUSE=0 ./scripts/demo-defense.sh
# Требует: запущенный backend на :8000, python3, curl.
set -euo pipefail

API="${API:-http://127.0.0.1:8000/api/v1}"
PASSWORD="${PASSWORD:-password}"

pretty() {
  python3 -c 'import json,sys; print(json.dumps(json.load(sys.stdin), ensure_ascii=False, indent=2))'
}

json_get() {
  python3 -c "import json,sys; print(json.load(sys.stdin)$1)"
}

# Подпись запроса на экран (stderr), JSON ответа остаётся в stdout.
req() {
  echo "→ $*" >&2
}

token() {
  local username="$1" raw
  req "POST /token/  [$username] получить JWT"
  raw="$(
    curl -sS "$API/token/" \
      -H 'Content-Type: application/json' \
      -d "{\"username\":\"$username\",\"password\":\"$PASSWORD\"}"
  )"
  python3 -c 'import json,sys; data=json.load(sys.stdin); print(data["access_token"])' <<<"$raw" \
    || { echo "Не удалось получить токен для $username:" >&2; echo "$raw" >&2; exit 1; }
}

auth_get() {
  local path="$1" jwt="$2" note="${3:-}"
  if [[ -n "$note" ]]; then
    req "GET  $path  — $note"
  else
    req "GET  $path"
  fi
  curl -sf "$API$path" -H "Authorization: Bearer $jwt"
}

auth_json() {
  local method="$1" path="$2" jwt="$3" body="${4:-}" note="${5:-}"
  if [[ -n "$note" ]]; then
    req "$method $path  — $note"
  else
    req "$method $path"
  fi
  if [[ -n "$body" ]]; then
    curl -sS -X "$method" "$API$path" \
      -H "Authorization: Bearer $jwt" \
      -H 'Content-Type: application/json' \
      -d "$body"
  else
    curl -sS -X "$method" "$API$path" \
      -H "Authorization: Bearer $jwt"
  fi
}

pause() {
  if [[ "${DEMO_PAUSE:-1}" != "0" ]]; then
    echo
    read -r -p "Enter — дальше..."
  fi
}

step() {
  echo
  echo "======== $1 ========"
}

echo "Пошаговый прогон. После каждого шага нажмите Enter."
echo "Без пауз: DEMO_PAUSE=0 $0"
pause

step "1. Авторизация: JWT для всех ролей"
PEER="$(token peer)"                 # заявитель Иван
ANNA="$(token anna)"                 # заявитель Анна (чужая заявка → 404)
DISPATCHER="$(token dispatcher)"     # диспетчер
WORKER="$(token worker)"             # исполнитель
ELECTRICIAN="$(token electrician)"   # второй исполнитель (справочник)
ADMIN="$(token desk-admin)"          # администратор
pause

# Первый GET /me создаёт профили в Django — иначе исполнителей не будет в справочнике.
step "1b. Первый вход: создать профили в Django"
auth_get /me "$PEER" "peer: создать профиль заявителя" >/dev/null
auth_get /me "$ANNA" "anna: создать профиль заявителя" >/dev/null
auth_get /me "$DISPATCHER" "dispatcher: создать профиль диспетчера" >/dev/null
auth_get /me "$WORKER" "worker: создать профиль исполнителя" >/dev/null
auth_get /me "$ELECTRICIAN" "electrician: создать профиль исполнителя" >/dev/null
auth_get /me "$ADMIN" "desk-admin: создать профиль администратора" >/dev/null
pause

step "2. Авторизация: профили ролей"
auth_get /me "$PEER" "peer: роль REQUESTER" | pretty
auth_get /me "$DISPATCHER" "dispatcher: роль DISPATCHER" | pretty
auth_get /me "$WORKER" "worker: роль ASSIGNEE" | pretty
auth_get /me "$ADMIN" "desk-admin: роль ADMIN" | pretty
pause

step "Справочники: типы, категории, корпуса, помещения"
auth_get /reference/ticket-types "$PEER" "1 аварийная / 2 обслуживание" | pretty
auth_get /reference/categories "$PEER" "категории заявок" | pretty
auth_get /reference/buildings "$PEER" "список корпусов" | pretty
BUILDING_A="$(auth_get /reference/buildings "$PEER" "id корпуса A" | python3 -c '
import json,sys
items=json.load(sys.stdin)
print(next(b["id"] for b in items if b["code"]=="A"))
')"
echo "Корпус A: $BUILDING_A"
auth_get "/reference/buildings/$BUILDING_A/floors" "$PEER" "этажи корпуса A" | pretty
FLOOR_1="$(auth_get "/reference/buildings/$BUILDING_A/floors" "$PEER" "id 1 этажа" | python3 -c '
import json,sys
items=json.load(sys.stdin)
print(next(f["id"] for f in items if f["code"]=="1"))
')"
auth_get "/reference/floors/$FLOOR_1/rooms" "$PEER" "помещения 1 этажа" | pretty
ROOM_102="$(auth_get "/reference/floors/$FLOOR_1/rooms" "$PEER" "id аудитории 102" | python3 -c '
import json,sys
items=json.load(sys.stdin)
print(next(r["id"] for r in items if r["code"]=="102"))
')"
CATEGORY="$(auth_get /reference/categories "$PEER" "id категории ELECTRO" | python3 -c '
import json,sys
items=json.load(sys.stdin)
print(next(c["id"] for c in items if c["code"]=="ELECTRO"))
')"
echo "room_id 102 Лекторий = $ROOM_102"
echo "category_id ELECTRO = $CATEGORY"
pause

step "3. Заявитель создаёт сервисную заявку (категория + приоритет)"
CREATED="$(auth_json POST /tickets "$PEER" "$(cat <<EOF
{
  "ticket_type_id": 2,
  "category_id": "$CATEGORY",
  "room_id": "$ROOM_102",
  "title": "Не горят лампы над доской",
  "description": "В лектории 102 не горят лампы над доской",
  "priority": "HIGH"
}
EOF
)" "peer: обслуживание + ELECTRO + priority HIGH → NEW")"
echo "$CREATED" | pretty
TICKET="$(echo "$CREATED" | json_get '["id"]')"
CODE="$(echo "$CREATED" | json_get '["code"]')"
echo "TICKET=$TICKET"
echo "CODE=$CODE"
pause

step "3b. Аварийная заявка без priority → HIGH"
EMERGENCY="$(auth_json POST /tickets "$PEER" "$(cat <<EOF
{
  "ticket_type_id": 1,
  "category_id": "$CATEGORY",
  "room_id": "$ROOM_102",
  "title": "Искрит щиток",
  "description": "Пахнет гарью у щитка на 1 этаже"
}
EOF
)" "peer: авария, priority не передали → HIGH")"
echo "$EMERGENCY" | pretty
EMERGENCY_ID="$(echo "$EMERGENCY" | json_get '["id"]')"
echo "EMERGENCY_ID=$EMERGENCY_ID"
pause

step "4. Просмотр своей заявки и списка"
auth_get "/tickets/$TICKET" "$PEER" "peer: своя заявка" | pretty
auth_get "/tickets?status=NEW" "$PEER" "peer: свои заявки со статусом NEW" | pretty
pause

step "5. Диспетчер: уведомление «надо назначить» и назначение исполнителя"
auth_get /notifications "$DISPATCHER" "dispatcher: сервисная и аварийная в очереди" | pretty
auth_get /reference/assignees "$DISPATCHER" "dispatcher: справочник исполнителей" | pretty
WORKER_ID="$(auth_get /me "$WORKER" "worker: id исполнителя для assign" | json_get '["id"]')"
auth_json POST "/tickets/$TICKET/assign" "$DISPATCHER" \
  "{\"assignee_id\":\"$WORKER_ID\"}" \
  "dispatcher: сервисную → worker (ASSIGNED)" | pretty
auth_get /notifications "$PEER" "peer: «заявка назначена» (без ФИО исполнителя)" | pretty
pause

step "6–8. Исполнитель: свои заявки, комментарий, IN_PROGRESS, DONE"
auth_get /tickets "$WORKER" "worker: назначенные мне заявки" | pretty
auth_json POST "/tickets/$TICKET/comments" "$WORKER" \
  '{"body":"Проверил щиток, меняю лампы"}' \
  "worker: комментарий по заявке" | pretty
auth_json POST "/tickets/$TICKET/status" "$WORKER" \
  '{"status":"IN_PROGRESS"}' \
  "worker: принята в работу" | pretty
auth_json POST "/tickets/$TICKET/status" "$WORKER" \
  '{"status":"DONE","comment":"Лампы заменены, свет горит"}' \
  "worker: выполнена + комментарий исполнителя" | pretty
auth_get "/tickets/$TICKET" "$PEER" "peer: заявка выполнена и комментарий исполнителя" | pretty
auth_get /notifications "$PEER" "peer: «выполнена. Комментарий исполнителя: …»" | pretty
pause

step "9. Диспетчер возвращает в работу (комментарий обязателен)"
auth_json POST "/tickets/$TICKET/reopen" "$DISPATCHER" \
  '{"comment":"Свет снова мигает, вернуть тому же исполнителю"}' \
  "dispatcher: переоткрыта, комментарий диспетчера" | pretty
auth_get /notifications "$WORKER" "worker: «переоткрыта. Комментарий диспетчера: …»" | pretty
auth_json POST "/tickets/$TICKET/status" "$WORKER" \
  '{"status":"DONE","comment":"Повторно заменил лампы, проверил"}' \
  "worker: снова DONE + комментарий" | pretty
auth_json POST "/tickets/$TICKET/status" "$DISPATCHER" \
  '{"status":"CLOSED"}' \
  "dispatcher: статус CLOSED" | pretty
pause

step "10. Админ смотрит пользователей"
auth_get /users "$ADMIN" "desk-admin: список пользователей" | pretty
ANNA_ID="$(auth_get /me "$ANNA" "anna: id для смены роли" | json_get '["id"]')"
pause

step "11–12. Запрещённые действия и коды ошибок"
req "GET  /me  — без токена → 401"
curl -sS -o /tmp/helpdesk-demo-401.json -w "HTTP %{http_code}\n" "$API/me"
pretty < /tmp/helpdesk-demo-401.json

auth_json POST "/tickets/$TICKET/assign" "$PEER" \
  "{\"assignee_id\":\"$WORKER_ID\"}" \
  "peer: назначить исполнителя → 403" | pretty

req "GET  /tickets/$TICKET  [anna] чужая заявка заявителя → 404"
curl -sS -o /tmp/helpdesk-demo-404.json -w "HTTP %{http_code}\n" \
  "$API/tickets/$TICKET" -H "Authorization: Bearer $ANNA"
pretty < /tmp/helpdesk-demo-404.json

auth_json PATCH "/tickets/$TICKET" "$PEER" \
  '{"description":"уже нельзя"}' \
  "peer: править заявку нельзя → 405" | pretty

auth_json POST "/tickets/$EMERGENCY_ID/assign" "$DISPATCHER" \
  "{\"assignee_id\":\"$WORKER_ID\"}" \
  "dispatcher: аварийную → worker" | pretty
auth_json POST "/tickets/$EMERGENCY_ID/status" "$WORKER" \
  '{"status":"IN_PROGRESS"}' \
  "worker: аварийная в работе" | pretty
auth_json POST "/tickets/$EMERGENCY_ID/status" "$WORKER" \
  '{"status":"POSTPONED"}' \
  "worker: отложить аварию → 409 EMERGENCY_NOT_POSTPONABLE" | pretty
pause

step "10b. Админ меняет роль Анне: REQUESTER → DISPATCHER"
auth_json PATCH "/users/$ANNA_ID" "$ADMIN" '{"role":"DISPATCHER"}' \
  "desk-admin: роль Анны → DISPATCHER" | pretty
auth_get /me "$ANNA" "anna: профиль после смены роли" | pretty
auth_get "/tickets/$TICKET" "$ANNA" "anna-диспетчер: та же заявка уже не 404" | pretty
pause

echo
echo "Готово."
echo "Сервисная $TICKET ($CODE): NEW → ASSIGNED → IN_PROGRESS → DONE → IN_PROGRESS → DONE → CLOSED."
echo "Аварийная $EMERGENCY_ID: создана с priority HIGH, отложить нельзя."
echo "Письма: http://127.0.0.1:8025"
echo "Swagger: http://127.0.0.1:8000/api/v1/swagger/"
