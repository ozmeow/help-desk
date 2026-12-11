import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import {
  getReferenceAssigneesListQueryKey, getTicketsListQueryKey,
  getTicketsRetrieveQueryKey, useReferenceAssigneesList, useTicketsAssignCreate,
} from '../../shared/api/generated/client'
import type { Assignee, TicketDetail } from '../../shared/api/generated/client/models'
import { TicketsAssignCreateBody } from '../../shared/api/generated/schemas'
import { Feedback } from '../../shared/ui'
import { csrfOptions, errorMessage } from './model'
import { publishTicket } from './ticketCache'

function name(person: Assignee) {
  return [person.first_name, person.last_name].filter(Boolean).join(' ') || person.email
}

function assignmentError(error: Error & { info?: unknown }) {
  const info = error.info
  if (info && typeof info === 'object' && 'assignee_id' in info && Array.isArray(info.assignee_id)) {
    if (typeof info.assignee_id[0] === 'string') return info.assignee_id[0]
  }
  return errorMessage(error, 'Не удалось назначить исполнителя. Попробуйте ещё раз.')
}

export function Assignment({ ticket }: { ticket: TicketDetail }) {
  const canChange = ticket.available_actions.includes('ASSIGN')
  const roster = useReferenceAssigneesList({ query: { enabled: canChange || !!ticket.assignee_id } })
  const [choice, setChoice] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const sending = useRef(false)
  const client = useQueryClient()
  const mutation = useTicketsAssignCreate({ fetch: csrfOptions(), mutation: {
    onSuccess: async updated => {
      await publishTicket(client, updated)
      setChoice(null)
      setEditing(false)
    },
    onError: (error, { id }) => {
      if (error.status === 400) void client.invalidateQueries({ queryKey: getReferenceAssigneesListQueryKey() })
      if (error.status === 409 || error.status === 404) {
        void client.invalidateQueries({ queryKey: getTicketsRetrieveQueryKey(id) })
        void client.invalidateQueries({ queryKey: getTicketsListQueryKey() })
      }
    },
    onSettled: () => { sending.current = false },
  } })
  const chosenId = choice ?? ticket.assignee_id ?? ''
  const current = roster.data?.find(person => person.id === ticket.assignee_id)
  const heading = ticket.assignee_id ? (current ? name(current) : 'Исполнитель назначен') : (canChange ? 'Выберите исполнителя' : 'Исполнитель')
  const selected = roster.data?.find(person => person.id === chosenId)
  const ready = canChange && selected && selected.id !== ticket.assignee_id
  function submit(event: FormEvent) {
    event.preventDefault()
    if (sending.current || !ready) return
    const body = TicketsAssignCreateBody.safeParse({ assignee_id: selected.id })
    if (!body.success) return
    sending.current = true
    mutation.mutate({ id: ticket.id, data: body.data })
  }

  return <section className={'assignment-panel dispatch-assignment' + (ticket.assignee_id ? ' assigned' : '')} aria-label="Назначение исполнителя">
    <div className="assignee-summary"><div><h2>{heading}</h2>
      {ticket.assignee_id && <p>Назначен на заявку</p>}</div>
      {ticket.assignee_id && canChange && <button type="button" className="assign-edit" aria-expanded={editing}
        onClick={() => setEditing(previous => !previous)}>{editing ? 'Свернуть' : 'Сменить'}</button>}</div>
    {canChange && (!ticket.assignee_id || editing) && <form onSubmit={submit}>
      {roster.isPending && <p role="status">Загрузка исполнителей…</p>}
      {roster.isError && <Feedback text="Не удалось загрузить исполнителей." retry={() => void roster.refetch()} />}
      {roster.data && (roster.data.length ? <>
        <select aria-label="Выберите исполнителя" value={selected?.id ?? ''} disabled={mutation.isPending}
          onChange={event => { setChoice(event.target.value); mutation.reset() }}>
          <option value="">Выберите исполнителя</option>
          {roster.data.map(person => <option key={person.id} value={person.id}>
            {name(person)}{(person.first_name || person.last_name) ? ` · ${person.email}` : ''}
          </option>)}
        </select>
        <button className="action assign-button" type="submit" disabled={!ready || mutation.isPending}>
          {mutation.isPending ? 'Сохраняем…' : ticket.assignee_id ? 'Сменить исполнителя' : 'Назначить'}
        </button>
      </> : <p>Сейчас нет доступных исполнителей.</p>)}
    </form>}
    {mutation.isError && <p role="alert" className="field-error">{assignmentError(mutation.error)}</p>}
    {mutation.isSuccess && <p role="status">Назначение сохранено.</p>}
    {!canChange && !ticket.assignee_id && <p>Исполнитель не назначен.</p>}
  </section>
}
