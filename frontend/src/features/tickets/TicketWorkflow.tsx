import { useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import {
  getTicketsListQueryKey, getTicketsRetrieveQueryKey, useTicketsPriorityCreate, useTicketsReopenCreate,
  useTicketsStatusCreate,
} from '../../shared/api/generated/client'
import type { AvailableActionsEnum, TicketDetail, TicketStatusEnum } from '../../shared/api/generated/client/models'
import { TicketsPriorityCreateBody, ticketsReopenCreateBodyCommentMax, ticketsStatusCreateBodyCommentMax } from '../../shared/api/generated/schemas'
import { csrfOptions, errorMessage, priorityNames } from './model'
import { publishTicket } from './ticketCache'

type Transition = 'START' | 'FINISH' | 'POSTPONE' | 'RESUME' | 'CLOSE' | 'REOPEN'
const labels: Record<Transition, string> = {
  START: 'Взять в работу', FINISH: 'Завершить работу', POSTPONE: 'Отложить',
  RESUME: 'Возобновить работу', CLOSE: 'Закрыть заявку', REOPEN: 'Вернуть на доработку',
}
const targets: Record<Exclude<Transition, 'REOPEN'>, TicketStatusEnum> = {
  START: 'IN_PROGRESS', FINISH: 'DONE', POSTPONE: 'POSTPONED', RESUME: 'IN_PROGRESS', CLOSE: 'CLOSED',
}
function isTransition(action: AvailableActionsEnum): action is Transition {
  return Object.hasOwn(labels, action)
}

export function TicketWorkflow({ ticket, assignedToMe }: { ticket: TicketDetail; assignedToMe: boolean }) {
  const client = useQueryClient()
  const [draft, setDraft] = useState<{ action: Transition; text: string } | null>(null)
  const [priorityDraft, setPriorityDraft] = useState<{ from: string; to: string } | null>(null)
  const priority = priorityDraft?.from === ticket.priority ? priorityDraft.to : ticket.priority
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const sending = useRef(false)
  const options = { fetch: csrfOptions() }
  const status = useTicketsStatusCreate(options)
  const reopen = useTicketsReopenCreate(options)
  const changePriority = useTicketsPriorityCreate(options)
  const pending = status.isPending || reopen.isPending || changePriority.isPending
  const transitions = ticket.available_actions.filter(isTransition)
  const canPrioritize = ticket.available_actions.includes('SET_PRIORITY')
  const noteAction = transitions.find(action => action === 'FINISH' || action === 'REOPEN')
  const note = draft && draft.action === noteAction ? draft.text : ''
  const directActions = transitions.filter(action => action !== noteAction)

  async function save(request: () => Promise<TicketDetail>, message: string, onSaved?: () => void) {
    if (sending.current) return
    sending.current = true
    setError('')
    setNotice('')
    try {
      const updated = await request()
      await publishTicket(client, updated)
      onSaved?.()
      setNotice(message)
    } catch (reason) {
      setError(errorMessage(reason, 'Не удалось сохранить изменение. Попробуйте ещё раз.'))
      void client.invalidateQueries({ queryKey: getTicketsRetrieveQueryKey(ticket.id) })
      void client.invalidateQueries({ queryKey: getTicketsListQueryKey() })
    } finally {
      sending.current = false
    }
  }
  function transition(action: Transition) {
    const comment = note.trim()
    if ((action === 'FINISH' || action === 'REOPEN') && !comment) return
    if (action === 'REOPEN') {
      void save(() => reopen.mutateAsync({ id: ticket.id, data: { comment } }), 'Заявка возвращена исполнителю.', () => setDraft(null))
    } else {
      void save(() => status.mutateAsync({
        id: ticket.id, data: { status: targets[action], ...(action === 'FINISH' ? { comment } : {}) },
      }), 'Статус обновлён.', () => setDraft(null))
    }
  }

  if (!assignedToMe && !canPrioritize && !transitions.length && !notice && !error) return null
  return <section className="assignment-panel workflow" aria-label="Работа с заявкой">
    <h2>{assignedToMe ? 'Назначено вам' : 'Работа с заявкой'}</h2>
    {canPrioritize && <form className="priority-control" onSubmit={event => {
      event.preventDefault()
      const body = TicketsPriorityCreateBody.safeParse({ priority })
      if (body.success && priority !== ticket.priority) {
        void save(() => changePriority.mutateAsync({ id: ticket.id, data: body.data }), 'Приоритет сохранён.', () => setPriorityDraft(null))
      }
    }}>
      <label>Приоритет<select value={priority} onChange={event => setPriorityDraft({ from: ticket.priority, to: event.target.value })} disabled={pending}>
        {Object.entries(priorityNames).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
      </select></label>
      {priority !== ticket.priority && <button className="action secondary" type="submit" disabled={pending}>Сохранить приоритет</button>}
    </form>}
    {directActions.length > 0 && <div className="workflow-buttons">{directActions.map(action =>
      <button type="button" className={'action ' + (action === 'POSTPONE' ? 'secondary' : 'yellow')}
        key={action} disabled={pending} onClick={() => transition(action)}>
        {labels[action]}
      </button>)}</div>}
    {noteAction && <form onSubmit={event => { event.preventDefault(); transition(noteAction) }}>
      <label>{noteAction === 'FINISH' ? 'Результат работы' : 'Причина возврата'}
        <textarea rows={3} value={note} onChange={event => setDraft({ action: noteAction, text: event.target.value })} disabled={pending}
          maxLength={noteAction === 'FINISH' ? ticketsStatusCreateBodyCommentMax : ticketsReopenCreateBodyCommentMax} required />
      </label>
      <button className={'action ' + (noteAction === 'FINISH' ? 'yellow' : 'secondary')} disabled={pending || !note.trim()}>
        {labels[noteAction]}
      </button>
    </form>}
    {error && <p role="alert" className="field-error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
  </section>
}
