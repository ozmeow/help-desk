import assert from 'node:assert/strict'
import test from 'node:test'
import { requesterTicketBody, ticketTitle } from '../src/features/tickets/form.ts'

test('название заявки строится из очищенного многострочного описания', () => {
  assert.equal(ticketTitle('  Перегорела лампа\r\nПереговорная\n2 этаж  '), 'Перегорела лампа Переговорная 2 этаж')
  assert.equal(ticketTitle(' \n '), '')
})

test('в название помещаются первые 200 символов Unicode целиком', () => {
  const prefix = 'я'.repeat(199)
  assert.equal(ticketTitle(prefix + '💡 ещё текст'), prefix + '💡')
})

test('форма принимает описание на границе длины из OpenAPI и отклоняет лишний символ', () => {
  const description = '💡'.repeat(10000)
  const body = {
    room_id: crypto.randomUUID(), category_id: crypto.randomUUID(), ticket_type_id: 2,
    description, title: ticketTitle(description),
  }
  assert.equal(requesterTicketBody.safeParse(body).success, true)
  assert.equal(requesterTicketBody.safeParse({ ...body, description: description + 'a' }).success, false)
})
