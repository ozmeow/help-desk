import assert from 'node:assert/strict'
import test from 'node:test'
import { MutationObserver, QueryClient } from '@tanstack/react-query'
import {
  getTicketsDestroyMutationOptions,
  ticketsDestroy,
} from '../src/shared/api/generated/client/index.ts'

const ticketId = 'c1fcb4fb-16f0-424c-b27a-465b8bcff26f'

test('TanStack Query получает причину отказа при удалении назначенной заявки', async (t) => {
  const conflict = {
    code: 'TICKET_NOT_NEW',
    message: 'Удаление из рабочего процесса разрешено только для новой заявки.',
    details: {},
    trace_id: '89146dc7-4f3d-4c00-8683-9c58616b9623',
  }
  t.mock.method(globalThis, 'fetch', async () => Response.json(conflict, { status: 409 }))
  const mutation = new MutationObserver(new QueryClient(), getTicketsDestroyMutationOptions())

  await assert.rejects(mutation.mutate({ id: ticketId }), (error) => {
    assert.equal(error.status, 409)
    assert.deepEqual(error.info, conflict)
    return true
  })
  assert.equal(mutation.getCurrentResult().status, 'error')
})

test('успешное удаление принимает ответ 204 без тела', async (t) => {
  const request = t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 204 }))

  assert.equal(await ticketsDestroy(ticketId), undefined)
  const [url, options] = request.mock.calls[0].arguments
  assert.equal(url, `/api/v1/tickets/${ticketId}`)
  assert.equal(options.method, 'DELETE')
})
