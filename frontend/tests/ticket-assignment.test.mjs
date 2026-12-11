import assert from 'node:assert/strict'
import { Readable } from 'node:stream'
import test from 'node:test'
import { demoApi } from '../dev/demo-api.mjs'
import { createDemoData } from '../dev/demo-data.mjs'
import { ticketWorkspace } from '../src/features/tickets/workspace.ts'

test('профиль из /me открывает соответствующую рабочую очередь', () => {
  for (const [role, workspace] of Object.entries({
    REQUESTER: 'requester', DISPATCHER: 'dispatcher', ADMIN: 'dispatcher', ASSIGNEE: 'assignee', AHO_HEAD: 'overview',
  })) assert.equal(ticketWorkspace({ roles: [role] }), workspace)
})

function demoRequests(state) {
  const handlers = new Map()
  demoApi(state).configureServer({ middlewares: { use: (path, handler) => handlers.set(path, handler) } })
  return async function request(user, url, method = 'GET', body) {
    const req = Readable.from(body ? [Buffer.from(JSON.stringify(body))] : [])
    Object.assign(req, { url, method, headers: { cookie: 'helpdesk_demo_actor=' + user.id } })
    const result = {}
    await handlers.get('/api/v1')(req, {
      writeHead(status) { result.status = status },
      end(content) { result.data = content && JSON.parse(content) },
    })
    return result
  }
}

test('после назначения заявку и уведомление получают выбранный исполнитель и автор', async () => {
  const state = createDemoData()
  const request = demoRequests(state)
  const [requester, dispatcher, assigned, other] = state.users
  const ticket = state.tickets.find(t => t.status === 'NEW')
  const path = '/tickets/' + ticket.id
  const body = { assignee_id: assigned.id }
  assert.equal((await request(requester, path + '/assign', 'POST', body)).status, 403)
  assert.equal((await request(assigned, '/reference/assignees')).status, 403)
  const updated = await request(dispatcher, path + '/assign', 'POST', body)
  assert.equal(updated.status, 200)
  assert.equal(updated.data.status, 'ASSIGNED')
  assert.equal(updated.data.assignee_id, assigned.id)
  assert.ok(!(await request(dispatcher, '/tickets?status=NEW')).data.items.some(t => t.id === ticket.id))
  assert.ok((await request(assigned, '/tickets?status=ASSIGNED')).data.items.some(t => t.id === ticket.id))
  assert.equal((await request(other, path)).status, 404)
  assert.ok(!('assignee_id' in (await request(requester, path)).data))
  for (const recipient of [requester, assigned]) {
    assert.ok((await request(recipient, '/notifications')).data.items.some(n => n.ticket_id === ticket.id && n.event_type === 'TICKET_ASSIGNED'))
  }
  assert.ok(!(await request(other, '/notifications')).data.items.some(n => n.ticket_id === ticket.id))
})

test('демо сохраняет публичный результат и причину возврата до закрытия', async () => {
  const state = createDemoData()
  const request = demoRequests(state)
  const [requester, dispatcher, assigned] = state.users
  const ticket = state.tickets.find(t => t.status === 'NEW')
  const path = '/tickets/' + ticket.id
  const post = (who, action, body) => request(who, path + '/' + action, 'POST', body)
  assert.equal((await post(requester, 'priority', { priority: 'LOW' })).status, 403)
  assert.equal((await post(dispatcher, 'priority', { priority: 'LOW' })).data.priority, 'LOW')
  await post(dispatcher, 'assign', { assignee_id: assigned.id })
  assert.ok((await request(assigned, path)).data.available_actions.includes('START'))
  await post(assigned, 'status', { status: 'IN_PROGRESS' })
  assert.equal((await post(assigned, 'status', { status: 'DONE', comment: ' ' })).status, 400)
  await post(assigned, 'status', { status: 'DONE', comment: 'Лампа заменена' })
  assert.equal((await post(dispatcher, 'priority', { priority: 'HIGH' })).status, 409)
  assert.equal((await post(dispatcher, 'reopen', { comment: ' ' })).status, 400)
  const returned = await post(dispatcher, 'reopen', { comment: 'Проверить ещё раз' })
  assert.equal(returned.data.status, 'IN_PROGRESS')
  assert.equal(returned.data.assignee_id, assigned.id)
  assert.ok((await request(assigned, '/notifications')).data.items.some(n => n.ticket_id === ticket.id && n.event_type === 'TICKET_RETURNED'))
  await post(assigned, 'status', { status: 'DONE', comment: 'Проверено' })
  const closed = await post(dispatcher, 'status', { status: 'CLOSED' })
  assert.ok(closed.data.closed_at)
  assert.deepEqual(closed.data.available_actions, ['COMMENT', 'INTERNAL_COMMENT'])
  assert.deepEqual((await request(requester, path + '/comments')).data.map(c => c.body), ['Лампа заменена', 'Проверить ещё раз', 'Проверено'])
})

test('демо разделяет чаты, переназначение и права администратора', async () => {
  const state = createDemoData()
  const request = demoRequests(state)
  const [owner, dispatcher, worker, successor, admin] = state.users
  const path = '/tickets/' + state.tickets.find(t => t.status === 'ASSIGNED').id
  const privateChat = path + '/comments?channel=internal'
  assert.equal((await request(admin, path + '/status', 'POST', { status: 'IN_PROGRESS' })).status, 403)
  assert.ok(!(await request(admin, path)).data.available_actions.includes('START'))
  assert.ok((await request(worker, path)).data.available_actions.includes('START'))
  assert.equal((await request(owner, privateChat)).status, 403)
  assert.equal((await request(admin, privateChat, 'POST', { body: 'Сверим показания' })).status, 201)
  assert.equal((await request(worker, privateChat)).data[0].author_role, 'ADMIN')
  assert.deepEqual((await request(owner, path)).data.public_comments, [])
  assert.deepEqual((await request(owner, path + '/comments')).data, [])
  assert.ok((await request(worker, '/notifications')).data.items.some(n => n.event_type === 'INTERNAL_COMMENT'))
  await request(dispatcher, path + '/assign', 'POST', { assignee_id: successor.id })
  assert.equal((await request(worker, privateChat)).status, 404)
  assert.ok(!(await request(worker, '/notifications')).data.items.some(n => n.event_type === 'INTERNAL_COMMENT'))
  assert.equal((await request(successor, privateChat)).data[0].body, 'Сверим показания')
})
