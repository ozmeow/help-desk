# ER-диаграмма Help Desk

Предметная область без служебных таблиц Django (сессии, миграции, OIDC). Имена таблиц — как в PostgreSQL.

```mermaid
erDiagram
  accounts_user {
    uuid id PK
    varchar username
    varchar email UK
    varchar first_name
    varchar last_name
    varchar middle_name
    varchar phone
    varchar requester_kind
    varchar role
    boolean is_active
    boolean is_staff
  }

  locations_building {
    uuid id PK
    varchar code UK
    varchar name UK
    boolean is_active
  }

  locations_floor {
    uuid id PK
    varchar code
    varchar name
    uuid building_id FK
    boolean is_active
  }

  locations_room {
    uuid id PK
    varchar code
    varchar name
    uuid floor_id FK
    boolean is_active
  }

  catalog_tickettype {
    smallint id PK
    varchar code UK
    varchar name
    boolean is_active
  }

  tickets_category {
    uuid id PK
    varchar code UK
    varchar name
    boolean is_active
  }

  tickets_ticket {
    uuid id PK
    varchar code UK
    uuid requester_id FK
    uuid assignee_id FK
    uuid room_id FK
    uuid category_id FK
    varchar title
    varchar ticket_kind
    text description
    varchar status
    varchar priority
    timestamptz created_at
    timestamptz updated_at
    timestamptz closed_at
    timestamptz removed_at
  }

  tickets_ticketcomment {
    uuid id PK
    uuid ticket_id FK
    uuid author_id FK
    varchar comment_type
    text body
    timestamptz created_at
    timestamptz deleted_at
  }

  tickets_ticketnumbersequence {
    int year PK
    int last_number
  }

  notifications_notification {
    uuid id PK
    uuid recipient_id FK
    uuid ticket_id FK
    varchar event_type
    varchar title
    text body
    boolean is_read
    timestamptz created_at
  }

  locations_building ||--o{ locations_floor : "этажи"
  locations_floor ||--o{ locations_room : "помещения"
  locations_room ||--o{ tickets_ticket : "заявки в комнате"
  tickets_category ||--o{ tickets_ticket : "категория"
  accounts_user ||--o{ tickets_ticket : "requester"
  accounts_user ||--o{ tickets_ticket : "assignee"
  accounts_user ||--o{ tickets_ticketcomment : "автор"
  tickets_ticket ||--o{ tickets_ticketcomment : "комментарии"
  accounts_user ||--o{ notifications_notification : "получатель"
  tickets_ticket ||--o{ notifications_notification : "события"
```

## Ключевые связи

| Связь | Смысл |
|-------|--------|
| `User` 1—* `Ticket.requester` | кто создал заявку; удалить пользователя с заявками нельзя (`PROTECT`) |
| `User` 1—* `Ticket.assignee` | кто исполняет; при удалении пользователя поле обнуляется (`SET_NULL`) |
| `Building` → `Floor` → `Room` | адрес заявки; заявка ссылается только на комнату |
| `Ticket.category` | рубрика из справочника (`tickets_category`): электрика, вода, отопление… |
| `Ticket.ticket_kind` | `EMERGENCY` / `SERVICE`; в API это `ticket_type_id` `1` / `2` (справочник `catalog_tickettype`, без FK) |
| `Ticket.priority` | в БД `LOW` / `NRM` / `HGH`; в API `LOW` / `NORMAL` / `HIGH`. Задаёт заявитель при создании |
| `TicketComment` | сообщения общего и внутреннего чатов, служебные записи |
| `Notification` | in-app событие конкретному пользователю по заявке |
| `TicketNumberSequence` | счётчик кодов `T00001-2026` на год, без FK |

Уникальность: код этажа и имя этажа уникальны внутри корпуса; код и имя комнаты — внутри этажа.

Индексы заявок: `status`, `(requester, removed_at)`, `(assignee, removed_at)` — списки «мои / назначенные мне» без удалённых.
