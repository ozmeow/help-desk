import type { Ticket } from '../../shared/api/generated/client/models'
import { priorityNames, statusNames } from './model'

export function Badges({ ticket }: {ticket: Ticket}) {
  return <span className="badges">
    <span className={`badge priority-${ticket.priority}`}>{priorityNames[ticket.priority]}</span>
    <span className={`badge status-${ticket.status}`}>{statusNames[ticket.status]}</span>
  </span>
}
