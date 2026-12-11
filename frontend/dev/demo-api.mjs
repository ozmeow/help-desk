import { randomUUID } from 'node:crypto'
import { createDemoData, makeNotification, makeTicket } from './demo-data.mjs'

function pageOf(items, url) {
  const page = Number(url.searchParams.get('page') ?? 1)
  if (!Number.isInteger(page) || page < 1 || (page > 1 && (page - 1) * 20 >= items.length)) return null
  return { items: items.slice((page - 1) * 20, page * 20), page, total: items.length }
}

async function requestBody(req) {
  const chunks = []
  for await (const chunk of req) chunks.push(chunk)
  return Buffer.concat(chunks).toString()
}

function json(res, status, value) {
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' })
  res.end(value === undefined ? undefined : JSON.stringify(value))
}

const notFound = res => json(res, 404, { detail: 'Не найдено.' })
const forbidden = res => json(res, 403, { detail: 'Недостаточно прав.' })
const conflict = (res, code, message) => json(res, 409, { code, message, details: {}, trace_id: randomUUID() })
const canAssign = user => user.roles.includes('DISPATCHER') || user.roles.includes('ADMIN')
const canSeeAll = user => canAssign(user) || user.roles.includes('AHO_HEAD')

function visible(ticket, user) {
  if (canSeeAll(user)) return true
  return user.roles.includes('ASSIGNEE') ? ticket.assignee_id === user.id : ticket.requester_id === user.id
}

function actionsFor(ticket, user) {
  const dispatch = canAssign(user)
  const worker = user.roles.includes('ASSIGNEE') && ticket.assignee_id === user.id
  const actions = []
  if (dispatch || worker || (user.roles.includes('REQUESTER') && ticket.requester_id === user.id)) actions.push('COMMENT')
  if (ticket.assignee_id && (dispatch || worker)) actions.push('INTERNAL_COMMENT')
  if (dispatch && ['NEW', 'ASSIGNED'].includes(ticket.status)) actions.push('ASSIGN')
  if (dispatch && !['DONE', 'CLOSED'].includes(ticket.status)) actions.push('SET_PRIORITY')
  if (ticket.status === 'ASSIGNED' && worker) actions.push('START')
  if (ticket.status === 'IN_PROGRESS' && worker) actions.push('FINISH')
  if (ticket.status === 'IN_PROGRESS' && ticket.ticket_type_id !== 1 && (dispatch || worker)) actions.push('POSTPONE')
  if (ticket.status === 'POSTPONED' && (dispatch || worker)) actions.push('RESUME')
  if (ticket.status === 'DONE' && dispatch) {
    actions.push('CLOSE')
    if (ticket.assignee_id) actions.push('REOPEN')
  }
  return actions
}

const transitions = {
  ASSIGNED: { IN_PROGRESS: 'START' },
  IN_PROGRESS: { DONE: 'FINISH', POSTPONED: 'POSTPONE' },
  POSTPONED: { IN_PROGRESS: 'RESUME' },
  DONE: { CLOSED: 'CLOSE' },
}
const statusTitles = { IN_PROGRESS: 'Заявка принята в работу', DONE: 'Заявка выполнена', CLOSED: 'Заявка закрыта', POSTPONED: 'Заявка отложена' }

function demoSession(users) {
  return async (req, res) => {
    if (req.method === 'GET') {
      const labels = { REQUESTER: 'Заявитель', DISPATCHER: 'Диспетчер', ASSIGNEE: 'Исполнитель', ADMIN: 'Администратор' }
      return json(res, 200, users.map(user => ({
        id: user.id, label: user.roles[0] === 'ASSIGNEE' ? 'Исполнитель · ' + user.first_name : labels[user.roles[0]],
      })))
    }
    if (req.method !== 'POST') return json(res, 405, { detail: 'Метод недоступен.' })
    const id = new URLSearchParams(await requestBody(req)).get('actor')
    if (!users.some(user => user.id === id)) return json(res, 400, { detail: 'Демопрофиль недоступен.' })
    res.writeHead(303, { Location: '/tickets', 'Cache-Control': 'no-store', 'Set-Cookie': 'helpdesk_demo_actor=' + id + '; Path=/api/v1; HttpOnly; SameSite=Lax' })
    res.end()
  }
}

// This adapter is registered only by Vite's local demo server.
export function demoApi(state = createDemoData()) {
  const { users, categories, types, buildings, floors, rooms, tickets, comments, internalComments = {}, notifications } = state
  let sequence = tickets.reduce((max, ticket) => Math.max(max, Number(ticket.code.slice(1).split('-')[0])), 16)
  function asTicket(ticket, user) {
    const { assignee_id, ...result } = ticket
    if (canSeeAll(user)) result.assignee_id = assignee_id
    if (canSeeAll(user) || user.roles.includes('ASSIGNEE')) {
      const owner = users.find(person => person.id === ticket.requester_id)
      if (owner) {
        const { id, email, first_name, last_name, phone } = owner
        result.requester = { id, email, first_name, last_name, phone }
      }
    }
    return result
  }
  function asDetail(ticket, user) {
    const room = rooms.find(r => r.id === ticket.room_id)
    const floor = floors.find(f => f.id === room.floor_id)
    const building = buildings.find(b => b.id === floor.building_id)
    return { ...asTicket(ticket, user), location_label: [building.name, floor.name, room.name].join(' / '),
      public_comments: comments[ticket.id] ?? [], available_actions: actionsFor(ticket, user) }
  }
  function addComment(ticket, user, body, storage = comments) {
    const comment = { id: randomUUID(), ticket_id: ticket.id, author_user_id: user.id, author_role: user.roles[0], created_at: new Date().toISOString(), body }
    const thread = storage[ticket.id] ??= []
    thread.push(comment)
    return comment
  }
  function notify(recipient, ticket, type, title, note = '') {
    const body = [ticket.code + ' · ' + ticket.title, note].filter(Boolean).join('\n')
    notifications.unshift({ ...makeNotification(recipient, ticket, type, title, body), created_at: new Date().toISOString() })
  }
  function workflow(res, user, ticket, operation, body) {
    const actions = actionsFor(ticket, user)
    if (operation === 'priority') {
      if (!canAssign(user)) return forbidden(res)
      if (!['LOW', 'NORMAL', 'HIGH'].includes(body?.priority)) return json(res, 400, { priority: ['Недопустимый приоритет.'] })
      if (!actions.includes('SET_PRIORITY')) return conflict(res, 'TICKET_PRIORITY_LOCKED', 'Приоритет можно изменить только до передачи на приёмку.')
      if (ticket.priority !== body.priority) Object.assign(ticket, { priority: body.priority, updated_at: new Date().toISOString() })
      return json(res, 200, asDetail(ticket, user))
    }
    const reopening = operation === 'reopen'
    const target = reopening ? 'IN_PROGRESS' : body?.status
    const note = typeof body?.comment === 'string' ? body.comment.trim() : ''
    if (!Object.hasOwn(statusTitles, target) && !['NEW', 'ASSIGNED'].includes(target)) return json(res, 400, { status: ['Недопустимый статус.'] })
    if (note.length > 5000 || ((reopening || target === 'DONE') && !note)) return json(res, 400, { comment: ['Укажите комментарий длиной до 5000 символов.'] })
    if (reopening && !canAssign(user)) return forbidden(res)
    if (reopening && ticket.status !== 'DONE') return conflict(res, 'TICKET_NOT_REOPENABLE', 'Вернуть в работу можно только выполненную заявку.')
    if (reopening && !ticket.assignee_id) return conflict(res, 'TICKET_HAS_NO_ASSIGNEE', 'У заявки нет исполнителя.')
    if (!reopening && ticket.status === 'DONE' && target === 'IN_PROGRESS') return conflict(res, 'REOPEN_REQUIRED', 'При возврате укажите причину.')
    if (target === ticket.status) return conflict(res, 'TICKET_STATUS_UNCHANGED', 'Заявка уже в этом статусе.')
    if (target === 'POSTPONED' && ticket.ticket_type_id === 1) return conflict(res, 'EMERGENCY_NOT_POSTPONABLE', 'Аварийную заявку нельзя отложить.')
    const action = reopening ? 'REOPEN' : transitions[ticket.status]?.[target]
    if (!action) return conflict(res, 'TICKET_STATUS_CONFLICT', 'Этот переход статуса не предусмотрен.')
    if (!actions.includes(action)) return forbidden(res)
    const savedNote = reopening || target === 'DONE' ? note : ''
    if (savedNote) addComment(ticket, user, savedNote)
    const time = new Date().toISOString()
    Object.assign(ticket, { status: target, current_status: target, updated_at: time, closed_at: target === 'CLOSED' ? time : null })
    const title = reopening ? 'Заявка переоткрыта' : statusTitles[target]
    if (reopening) notify(ticket.assignee_id, ticket, 'TICKET_RETURNED', title, savedNote)
    notify(ticket.requester_id, ticket, 'TICKET_STATUS_CHANGED', title, savedNote)
    return json(res, 200, asDetail(ticket, user))
  }
  function assign(res, user, ticket, body) {
    if (!canAssign(user)) return forbidden(res)
    const assignee = users.find(person => person.id === body?.assignee_id && person.roles.includes('ASSIGNEE'))
    if (!assignee) return json(res, 400, { assignee_id: ['Выберите действующего исполнителя.'] })
    if (!['NEW', 'ASSIGNED'].includes(ticket.status)) return conflict(res, 'TICKET_NOT_ASSIGNABLE', 'Назначить исполнителя можно только для новой или уже назначенной заявки.')
    if (ticket.assignee_id !== assignee.id || ticket.status !== 'ASSIGNED') {
      Object.assign(ticket, { status: 'ASSIGNED', current_status: 'ASSIGNED', assignee_id: assignee.id, updated_at: new Date().toISOString() })
      const label = ticket.code + ' · ' + ticket.title
      notifications.unshift(makeNotification(assignee.id, ticket, 'TICKET_ASSIGNED', 'Вам назначили заявку', label))
      if (ticket.requester_id !== assignee.id) notifications.unshift(makeNotification(ticket.requester_id, ticket, 'TICKET_ASSIGNED', 'Ваша заявка назначена', label))
    }
    return json(res, 200, asDetail(ticket, user))
  }
  return {
    name: 'helpdesk-demo', apply: 'serve',
    configureServer(server) {
      server.middlewares.use('/__demo/session', demoSession(users))
      server.middlewares.use('/api/v1', async (req, res) => {
        const url = new URL(req.url, 'http://localhost')
        const path = url.pathname
        const actorId = req.headers.cookie?.match(/(?:^|;\s*)helpdesk_demo_actor=([^;]+)/)?.[1]
        const user = users.find(person => person.id === actorId) ?? users[0]
        if (req.method === 'GET') {
          const fixed = { '/me': user, '/reference/categories': categories, '/reference/ticket-types': types, '/reference/buildings': buildings }
          if (Object.hasOwn(fixed, path)) return json(res, 200, fixed[path])
          if (path === '/reference/assignees') {
            if (!canAssign(user)) return forbidden(res)
            return json(res, 200, users.filter(p => p.roles.includes('ASSIGNEE')).map(({ id, email, first_name, last_name }) => ({ id, email, first_name, last_name })))
          }
          const [, section, level, parent, child] = path.split('/')
          if (section === 'reference' && level === 'buildings' && child === 'floors') return json(res, 200, floors.filter(f => f.building_id === parent))
          if (section === 'reference' && level === 'floors' && child === 'rooms') return json(res, 200, rooms.filter(r => r.floor_id === parent))
          if (path === '/tickets' || path === '/notifications') {
            const status = url.searchParams.get('status')
            const items = path === '/tickets'
              ? tickets.filter(t => visible(t, user) && (!status || t.status === status)).map(t => asTicket(t, user))
              : notifications.filter(n => n.recipient_id === user.id && (n.event_type !== 'INTERNAL_COMMENT' ||
                tickets.some(t => t.id === n.ticket_id && actionsFor(t, user).includes('INTERNAL_COMMENT')))).map(({ recipient_id, ...event }) => event)
            const page = pageOf(items, url)
            return page ? json(res, 200, page) : notFound(res)
          }
        }
        let body
        if (req.method === 'POST') {
          try { body = JSON.parse(await requestBody(req)) }
          catch { return json(res, 400, { detail: 'Некорректный запрос.' }) }
        }
        if (req.method === 'POST' && path === '/tickets') {
          const category = categories.find(c => c.id === body?.category_id)
          const room = rooms.find(r => r.id === body?.room_id)
          const type = types.find(t => t.id === body?.ticket_type_id)
          if (!category || !room || !type || !body?.title?.trim()) return json(res, 400, { detail: 'Проверьте поля заявки.' })
          const ticket = makeTicket({ number: ++sequence, requester: user, category, room, type, title: body.title, description: body.description ?? '' })
          tickets.unshift(ticket)
          for (const dispatcher of users.filter(canAssign)) {
            notifications.unshift(makeNotification(dispatcher.id, ticket, 'TICKET_NEEDS_ASSIGNMENT', 'Новая заявка', ticket.code + ' · ' + ticket.title))
          }
          return json(res, 201, asTicket(ticket, user))
        }
        const match = path.match(/^\/tickets\/([\w-]+)(?:\/(assign|priority|status|reopen|comments))?$/)
        const ticket = match && tickets.find(t => t.id === match[1] && visible(t, user))
        if (!ticket) return notFound(res)
        if (match[2] === 'comments' && ['GET', 'POST'].includes(req.method)) {
          const channel = url.searchParams.get('channel') ?? 'public'
          if (!['public', 'internal'].includes(channel)) return json(res, 400, { channel: 'Недопустимый канал.' })
          const internal = channel === 'internal'
          const allowed = actionsFor(ticket, user)
          if (internal && !allowed.includes('INTERNAL_COMMENT')) return forbidden(res)
          const storage = internal ? internalComments : comments
          if (req.method === 'GET') return json(res, 200, storage[ticket.id] ?? [])
          if (!allowed.includes('COMMENT')) return forbidden(res)
          const text = typeof body?.body === 'string' ? body.body.trim() : ''
          if (!text || text.length > 5000) return json(res, 400, { body: ['Введите от 1 до 5000 символов.'] })
          const comment = addComment(ticket, user, text, storage)
          if (internal) {
            const recipients = users.filter(person => user.roles.includes('ASSIGNEE') ? canAssign(person) : person.id === ticket.assignee_id)
            for (const recipient of recipients) notify(recipient.id, ticket, 'INTERNAL_COMMENT', 'Сообщение во внутреннем чате')
          } else if (ticket.requester_id !== user.id) notify(ticket.requester_id, ticket, 'PUBLIC_COMMENT', 'Новый комментарий к заявке', text)
          return json(res, 201, comment)
        }
        if (match[2] === 'assign' && req.method === 'POST') return assign(res, user, ticket, body)
        if (match[2] && req.method === 'POST') return workflow(res, user, ticket, match[2], body)
        if (!match[2] && req.method === 'GET') return json(res, 200, asDetail(ticket, user))
        if (!match[2] && req.method === 'DELETE') {
          if (ticket.requester_id !== user.id) return forbidden(res)
          if (ticket.status !== 'NEW') return conflict(res, 'TICKET_NOT_NEW', 'Удалить можно только новую заявку.')
          tickets.splice(tickets.indexOf(ticket), 1)
          return json(res, 204)
        }
        return json(res, 405, { detail: 'Метод недоступен.' })
      })
    },
  }
}
