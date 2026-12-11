import type { ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import type { Ticket } from '../../shared/api/generated/client/models'
import { Icon } from '../../shared/ui'
import { Badges } from './Badges'
import { formatDate } from './model'

export function TicketStack({ tickets, label, renderMenu }: {
  tickets: readonly Ticket[]
  label: string
  renderMenu?: (ticket: Ticket) => ReactNode
}) {
  const { search } = useLocation()
  if (!tickets.length) return null
  return <div className="ticket-register">
    <div className="list-labels" aria-hidden="true"><span>Заявка</span><span>Приоритет</span><span>Статус</span><span>Создана</span></div>
    <ul className="ticket-stack" aria-label={label}>{tickets.map((ticket, index) =>
    <li key={ticket.id} className={`ticket-paper ${index === 0 ? 'paper-sky' : index % 2 ? 'paper-silver' : 'paper-blue'}`}>
      <Link className="ticket-link" to={{ pathname: `/tickets/${ticket.id}`, search }} aria-label={`Открыть заявку № ${ticket.code}. ${ticket.title}`}>
        <strong className="ticket-code">Заявка № {ticket.code}</strong>
        <span className="ticket-title">{ticket.title}</span>
        <span className="ticket-footer"><span className="ticket-date"><Icon name="date" />{formatDate(ticket.created_at)}</span>
          <Badges ticket={ticket} />
        </span>
      </Link>
      <Link className="ticket-chat" to={{ pathname: `/tickets/${ticket.id}`, search, hash: '#comments' }} aria-label={`Открыть чат заявки № ${ticket.code}`}><Icon name="comments" /></Link>
      {renderMenu?.(ticket)}
    </li>)}
  </ul></div>
}
