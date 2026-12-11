# Help Desk

Внутренняя система управления заявками для административно-хозяйственного отдела (АХО) Школы 21.  
Проект автоматизирует процесс приёма, обработки и контроля обращений сотрудников, обеспечивая прозрачность и ускорение решения инфраструктурных вопросов.

Права по ролям, контракт OpenAPI, макет Figma и решения по фронтенду собраны в [базе знаний проекта](KNOWLEDGE_BASE.md).

---

## О проекте

Система позволяет:
- **сотрудникам** (заявителям) описывать проблему и выбирать тип обращения, категорию и помещение;
- **исполнителям** принимать заявки в работу, оставлять комментарии и менять статусы;
- **администраторам** управлять ролями, локациями и контролировать загрузку подразделений.

Интеграция с Keycloak обеспечивает единую аутентификацию и централизованное управление пользователями.

---

## Основной функционал

- **Управление заявками** — создание, просмотр доступных по роли заявок и фильтрация по статусу.
- **Комментирование** — общий чат заявки и внутренний чат сотрудников после назначения.
- **Каталог локаций** — иерархия: корпус → этаж → помещение, что упрощает привязку заявок к реальным объектам.
- **Ролевая модель**:
  - `REQUESTER` – подаёт заявки, видит собственные обращения, может удалить свою заявку в статусе `NEW`;
  - `ASSIGNEE` – назначается на заявки, может менять статус и писать комментарии;
  - `DISPATCHER` – назначает исполнителей, пересматривает приоритет и принимает результат работ;
  - `AHO_HEAD` – руководитель АХО, контроль загрузки и эскалации;
  - `ADMIN` – управляет пользователями, локациями и всеми заявками.
- **Аутентификация** через Keycloak (OIDC) с автоматическим созданием профиля в Django при первом входе.
- **REST API** – все взаимодействия через API; живая документация — Swagger UI (`/api/v1/swagger/`).

---

## Стек

| Компонент | Что в репозитории |
|-----------|-------------------|
| Backend | Python 3.12, Django 6.1, Django REST Framework, drf-spectacular |
| Frontend | React, TypeScript, Vite, React Router, TanStack Query, Orval и Zod |
| БД | PostgreSQL 17 (порт хоста **5433**) |
| Auth | Keycloak 26 (OIDC + JWT) |
| Почта | Mailpit (`localhost:8025`) |
| Запуск | Docker Compose (`db`, `mailpit`, `keycloak`, `backend`, `frontend`) |

Redis и слой `services.py` в проекте нет. Интерактивная документация API — Swagger UI на `/api/v1/swagger/`.

## Структура

```text
backend/                # Django и REST API
  apps/                 # accounts, catalog, locations, tickets, notifications
  config/               # настройки, маршруты, ASGI и WSGI
  templates/            # серверные страницы Django
  manage.py
  requirements.txt
  Dockerfile
frontend/               # React, рабочие очереди и клиент OpenAPI
  src/                  # экраны, компоненты и сгенерированные хуки
  package.json
  Dockerfile
contracts/openapi.json  # общий контракт API
infra/keycloak/         # тестовый realm Help Desk
design/                 # исходный макет Figma
docs/                   # требования и материалы к защите
docker-compose.yml      # сборка и запуск обоих приложений
```

## Роли

Роли приходят из Keycloak и пишутся в `User.role`. В API роль отдаётся именем, не кодом из БД:

| Keycloak | В ответе `/me` |
|----------|----------------|
| `requester` | `REQUESTER` |
| `assignee` | `ASSIGNEE` |
| `dispatcher` | `DISPATCHER` |
| `aho_head` | `AHO_HEAD` |
| `admin` | `ADMIN` |

Повышение роли — в админке Keycloak. Django Admin нужен для локаций, назначения исполнителя и staff-доступа.

[Устройство проекта и выбор стека](docs/architecture.md) · [Сверка с Figma](docs/visual-comparison.html)

## Быстрый старт

```bash
cp -n .env.example .env
docker compose up -d --build
```

Откройте интерфейс заявителя и войдите через Keycloak. Для проверки выберите категорию, тип и помещение, опишите проблему и отправьте заявку. Номер из подтверждения появится в списке. [Открыть Help Desk](http://127.0.0.1:5173/)

Compose подключает русскую тему HELP 21 и хранит пользователей Keycloak в томе `keycloak_data`. При обновлении старого стенда, у которого `/opt/keycloak/data/h2` находится внутри контейнера, перед его пересозданием перенесите содержимое этого каталога из остановленного Keycloak в том с сохранением владельца. В уже импортированном realm тему `help21` и русский язык можно выбрать в настройках realm. [Настройки темы](infra/keycloak/theme.properties) · [Макеты и состояние реализации](docs/figma-handoff.md)

Сервисы:

- API: http://127.0.0.1:8000/api/v1/
- Swagger UI: http://127.0.0.1:8000/api/v1/swagger/
- OpenAPI JSON: http://127.0.0.1:8000/api/v1/schema/
- Django Admin: http://127.0.0.1:8000/admin/
- Keycloak: http://localhost:8080 (`admin` / `admin`)
- Mailpit: http://localhost:8025

Для входа в интерфейс используйте один адрес, например `127.0.0.1:5173`, в течение всей сессии. При первом запуске Keycloak импортирует настройки клиента из репозитория. Если realm уже существует, добавьте его клиенту `helpdesk` адреса для порта 5173 из полей `redirectUris`, `webOrigins` и `post.logout.redirect.uris`. [Настройки клиента](infra/keycloak/realm-helpdesk.json)

Тестовые пользователи realm `helpdesk` (пароль у всех `password`):

- заявитель: `peer`, `anna`
- исполнитель: `worker`, `electrician`
- диспетчер: `dispatcher`
- админ: `desk-admin`

На чистой базе сначала войдите один раз под `dispatcher` и `worker`. Django создаст их профили, диспетчер получит уведомление о новой заявке, а исполнитель появится в списке назначения. Для проверки полного цикла откройте роли в отдельных профилях браузера, создайте заявку под `peer`, назначьте её и передайте результат на приёмку.

После регистрации письмо подтверждения приходит в Mailpit, не на реальную почту.

Демо-помещение после миграций: корпус `A`, этаж `1`, комнаты `101` и `102`.

Пошаговый показ на защите (нужен запущенный backend):

```bash
DEMO_PAUSE=0 ./scripts/demo-defense.sh
```

Материалы к защите: `docs/defense.md`, схема БД: `docs/er-diagram.md`.

Локально без контейнера backend (Postgres/Keycloak/Mailpit всё равно из Compose):

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cp -n .env.example .env
docker compose up -d db keycloak mailpit
python backend/manage.py migrate
python backend/manage.py runserver
```

Postgres с хоста: `localhost:5433`.

### Фронтенд без Docker

Для разработки нужны Node.js 24 и pnpm 10. Из корня проекта установите зависимости и запустите демоверсию.

```bash
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend dev:demo
```

На порту 5174 доступны те же экраны с демонстрационными заявками. Для проверки назначения создайте заявку, выберите «Диспетчер» в верхней строке и назначьте сотрудника из её карточки. Откройте «Назначено мне» от лица выбранного исполнителя, возьмите заявку в работу и укажите результат. В профиле диспетчера выберите фильтр «К приёмке», затем закройте заявку или верните её на доработку с причиной. Изменения хранятся до перезапуска демосервера. Для работы с Django на порту 8000 используйте `pnpm --dir frontend dev` и откройте порт 5173. Для сборки выполните `pnpm --dir frontend build`. [Открыть демоверсию](http://127.0.0.1:5174/)

## Авторизация API

Для JSON-запросов — Bearer JWT:

```bash
curl -s http://127.0.0.1:8000/api/v1/token/ \
  -H 'Content-Type: application/json' \
  -d '{"username":"peer","password":"password"}'
```

Дальше: `Authorization: Bearer <access_token>`. В Swagger UI токен вставляется через **Authorize**.

Браузер проходит OIDC-вход и работает через сессию Django на одном origin с API. `GET /api/v1/me` устанавливает cookie `csrftoken`. Для запросов на изменение интерфейс отправляет `X-CSRFToken`.

- войти: http://127.0.0.1:8000/api/v1/login/
- регистрация: http://127.0.0.1:8000/api/v1/register/
- выйти: `POST /api/v1/logout/`

## API v1 (сейчас)

Все ручки ниже, кроме `/token/`, `/login/`, `/register/`, `/callback/`, требуют авторизации. У заявок слэша в конце нет.

| Метод | Путь | Что делает |
|-------|------|------------|
| POST | `/api/v1/token/` | access/refresh JWT |
| GET | `/api/v1/me` | текущий пользователь |
| GET | `/api/v1/reference/ticket-types` | аварийная / обслуживание |
| GET | `/api/v1/reference/categories` | категории заявки |
| GET | `/api/v1/reference/buildings` | корпуса |
| GET | `/api/v1/reference/buildings/{id}/floors` | этажи корпуса |
| GET | `/api/v1/reference/floors/{id}/rooms` | помещения этажа |
| GET | `/api/v1/reference/assignees` | список исполнителей для диспетчера и администратора |
| GET | `/api/v1/tickets` | доступные по роли заявки, фильтр `?status=` |
| POST | `/api/v1/tickets` | создать: обязательны `ticket_type_id`, `category_id`, `room_id`, `title`; `description` и `priority` необязательны |
| GET | `/api/v1/tickets/{id}` | заявка |
| DELETE | `/api/v1/tickets/{id}` | логическое удаление только `NEW` |
| POST | `/api/v1/tickets/{id}/assign` | диспетчер или администратор назначает исполнителя |
| POST | `/api/v1/tickets/{id}/priority` | диспетчер или администратор меняет приоритет до приёмки |
| POST | `/api/v1/tickets/{id}/status` | смена статуса |
| POST | `/api/v1/tickets/{id}/reopen` | возврат из `DONE` с комментарием |
| GET/POST | `/api/v1/tickets/{id}/comments` | переписка заявки, параметр `channel` принимает `public` (по умолчанию) или `internal` |
| GET | `/api/v1/notifications` | свои уведомления |
| GET | `/api/v1/users` | список пользователей (админ) |
| PATCH | `/api/v1/users/{id}` | смена роли (админ) |

Пример запроса из формы заявителя

```json
{
  "ticket_type_id": 2,
  "category_id": "<uuid>",
  "room_id": "<uuid>",
  "title": "В переговорной мигают лампы",
  "description": "В переговорной мигают лампы"
}
```

`ticket_type_id`: `1` — аварийная (если `priority` не указан, ставится `HIGH`; отложить нельзя), `2` — обслуживание (приоритет по умолчанию `NORMAL`).

Категорию берут из `GET /api/v1/reference/categories` и передают как `category_id`.

Форма заявителя использует начальный приоритет по типу. Другие клиенты API могут передать `LOW`, `NORMAL` или `HIGH` при создании. Диспетчер меняет приоритет в карточке до передачи на приёмку. [Решение по форме](KNOWLEDGE_BASE.md#решение-по-форме-заявителя)

Заявитель в JSON заявки не видит исполнителя. Список заявок — только свои.

При назначении исполнителя в Admin заявитель и исполнитель получают in-app уведомление и письмо в Mailpit. В тексте заявителю нет ФИО/email исполнителя.

## Документация требований

- [Архитектура фронтенда](docs/frontend-architecture.md) — реализованные экраны, контракт API и вопросы к рабочей панели
- [Генерация клиента API](docs/frontend-architecture.md#генерация-схем-и-хуков) — установка зависимостей, обновление схем и хуков, проверка типов
- `docs/defense.md` — что показывать на защите
- `docs/er-diagram.md` — ER-диаграмма
- `docs/artifacts-helpdesk.xlsx` — артефакты и OpenAPI из ТЗ
- `docs/bootcamp-implementation.docx` — план буткемпа
