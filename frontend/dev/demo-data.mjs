import { randomUUID } from 'node:crypto'

function actor(role, firstName, lastName, email) {
  return {
    id: randomUUID(), first_name: firstName, last_name: lastName, middle_name: null,
    email, phone: null, requester_kind: 'peer', roles: [role],
  }
}

export function makeTicket({ number, requester, category, type, room, title, description = title, status = 'NEW', assigneeId = null, time = new Date() }) {
  const date = time.toISOString()
  return {
    id: randomUUID(), code: 'T' + String(number).padStart(5, '0') + '-' + time.getFullYear(),
    title, description, category_id: category.id, room_id: room.id, ticket_type_id: type.id,
    priority: type.id === 1 ? 'HIGH' : 'NORMAL', status, current_status: status, requester_id: requester.id,
    assignee_id: assigneeId, created_at: date, updated_at: date, closed_at: status === 'CLOSED' ? date : null,
  }
}

export function makeNotification(recipientId, ticket, eventType, title, body) {
  return { id: randomUUID(), recipient_id: recipientId, ticket_id: ticket.id, event_type: eventType, title, body, created_at: ticket.updated_at, is_read: false }
}

export function createDemoData() {
  const users = [
    actor('REQUESTER', 'Алекс', 'Волков', 'alex@example.test'),
    actor('DISPATCHER', 'Дарья', 'Макарова', 'dispatcher@example.test'),
    actor('ASSIGNEE', 'Ирина', 'Соколова', 'irina@example.test'),
    actor('ASSIGNEE', 'Олег', 'Орлов', 'oleg@example.test'),
    actor('ADMIN', 'Анна', 'Белова', 'admin@example.test'),
  ]
  const categories = [
    ['ELECTRO', 'Электроснабжение'], ['WATER', 'Водоснабжение и канализация'], ['HEATING', 'Отопление'],
    ['AC', 'Кондиционирование'], ['PREMISES', 'Помещения'], ['OTHER', 'Прочее'], ['VENT', 'Вентиляция'],
    ['FIRE', 'Пожарная безопасность'], ['LIFT', 'Лифтовое хозяйство'], ['BOILER', 'Котельная и инженерные системы'],
    ['GROUNDS', 'Благоустройство территории'],
  ].map(([code, name]) => ({ id: randomUUID(), code, name }))
  const types = [{ id: 1, code: 'EMERGENCY', name: 'Аварийная' }, { id: 2, code: 'SERVICE', name: 'Обслуживание' }]
  const buildings = ['А', 'Б'].map(code => ({ code, id: randomUUID(), name: 'Корпус ' + code }))
  const floors = buildings.flatMap(b => ['1', '3'].map(code => ({ id: randomUUID(), code, name: code, building_id: b.id })))
  const rooms = floors.flatMap(f => ['04', '10'].map(suffix => ({ id: randomUUID(), code: f.code + suffix, name: f.code + suffix, floor_id: f.id })))
  const examples = [
    ['Не закрывается дверь в серверную', 'PREMISES', 2, 'CLOSED', users[2]],
    ['Заменить лампы в коридоре', 'ELECTRO', 2, 'DONE', users[3]],
    ['Настроить пропуск в серверную', 'PREMISES', 2, 'ASSIGNED', users[2]],
    ['Протекает кулер на кухне', 'WATER', 2, 'NEW', null],
    ['Не работает кондиционер в переговорной', 'AC', 1, 'IN_PROGRESS', users[3]],
  ]
  const tickets = examples.map(([title, code, typeId, status, worker], i) => makeTicket({
    number: 17 + i, requester: users[0], category: categories.find(c => c.code === code), type: types[typeId - 1],
    room: rooms.at(-2), title, status, assigneeId: worker?.id, time: new Date(Date.now() - (5 - i) * 86400000),
  })).reverse()
  const sample = tickets[0]
  sample.description = 'После включения кондиционер мигает красным индикатором и не охлаждает помещение.'
  const comments = { [sample.id]: [{ id: randomUUID(), ticket_id: sample.id, author_user_id: users[1].id, author_role: 'DISPATCHER', created_at: sample.updated_at, body: 'Мастер по вентиляции направлен в переговорную.' }] }
  const notifications = [makeNotification(users[0].id, sample, 'TICKET_STATUS_CHANGED', 'Заявка взята в работу', sample.title)]
  return { users, categories, types, buildings, floors, rooms, tickets, comments, internalComments: {}, notifications }
}
