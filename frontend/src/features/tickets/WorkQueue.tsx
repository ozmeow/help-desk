import { useEffect } from 'react'
import { Link, Outlet, useSearchParams } from 'react-router'
import { useTicketsList } from '../../shared/api/generated/client'
import type { Ticket, TicketsListStatus } from '../../shared/api/generated/client/models'
import { Feedback, Pagination } from '../../shared/ui'
import { TicketStack } from './TicketStack'
import { statusNames } from './model'
import type { TicketWorkspace } from './workspace'

type Filter = TicketsListStatus | 'all'
type Tile = { status: Filter; label: string }
const dispatchFilters: readonly Tile[] = [
  { status: 'NEW', label: 'Новые' }, { status: 'ASSIGNED', label: 'Назначены' },
  { status: 'IN_PROGRESS', label: 'В работе' }, { status: 'all', label: 'Все заявки' },
]
const assigneeFilters: readonly Tile[] = [
  { status: 'ASSIGNED', label: 'Назначены' }, { status: 'IN_PROGRESS', label: 'В работе' },
  { status: 'DONE', label: 'Выполнены' }, { status: 'all', label: 'Все мои' },
]
const historyDate = new Intl.DateTimeFormat('ru-RU', { timeZone: 'Europe/Moscow', day: 'numeric', month: 'long', year: 'numeric' })

function TicketHistory({ tickets }: { tickets: readonly Ticket[] }) {
  const days = new Map<string, Ticket[]>()
  for (const ticket of tickets) {
    const date = historyDate.format(new Date(ticket.created_at))
    const group = days.get(date)
    if (group) group.push(ticket)
    else days.set(date, [ticket])
  }
  return <>{Array.from(days, ([date, items]) => <section key={date} className="history-day">
    <h2>{date}</h2><TicketStack label={`Заявки за ${date}`} tickets={items} />
  </section>)}</>
}

function listParams(status: Filter, page: number) {
  return status === 'all' ? { page } : { page, status }
}

function QueueTile({ tile, selected }: { tile: Tile; selected: boolean }) {
  const count = useTicketsList(listParams(tile.status, 1), { query: { staleTime: 0 } })
  return <Link to={`/tickets?status=${tile.status}`} className="queue-tile" aria-current={selected ? 'true' : undefined}>
    <strong>{count.data?.total ?? (count.isError ? '—' : '…')}</strong><span>{tile.label}</span>
  </Link>
}

export function WorkQueue({ workspace, admin }: { workspace: Exclude<TicketWorkspace, 'requester'>; admin: boolean }) {
  const [params, setParams] = useSearchParams()
  const history = workspace === 'assignee' && params.get('view') === 'history'
  const filters = workspace === 'assignee' ? assigneeFilters : dispatchFilters
  const defaultStatus = workspace === 'overview' ? 'all' : filters[0].status
  const value = params.get('status')
  const status: Filter = history ? 'all' : value === 'all' || (value && Object.hasOwn(statusNames, value)) ? value as Filter : defaultStatus
  const requestedPage = Number(params.get('page'))
  const page = Number.isSafeInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1
  const list = useTicketsList(listParams(status, page), { query: { staleTime: 0 } })
  const title = { dispatcher: 'Очередь диспетчера', assignee: 'Назначено мне', overview: 'Очередь АХО' }[workspace]
  const mobileTitle = admin ? 'Админ-панель' : workspace === 'assignee' ? 'Мои заявки' : workspace === 'dispatcher' ? 'Панель диспетчера' : title
  useEffect(() => {
    if (page > 1 && list.error?.status === 404) setParams(history ? { view: 'history' } : { status }, { replace: true })
  }, [page, list.error, setParams, status, history])

  return <main className={`tickets-page staff-queue ${workspace}-queue`}>
    {history ? <header className="page-paper history-heading"><h1>Заявки</h1></header> : <header className="queue-hero">
      <h1><span className="mobile-only">{mobileTitle}</span><span className="desktop-only">{title}</span></h1>
      <nav className="queue-tiles" aria-label="Фильтр заявок">
        {filters.map(tile => <QueueTile key={tile.status} tile={tile} selected={tile.status === status} />)}
      </nav>
      <label className="queue-filter" title="Статус заявок в очереди"><span className="filter-glyph" aria-hidden="true" />
      <select className="queue-status" aria-label="Статус заявок в очереди" value={status}
        onChange={event => setParams({ status: event.target.value })}>
        <option value="all">Все статусы</option>
        {Object.entries(statusNames).filter(([code]) => workspace !== 'assignee' || code !== 'NEW')
          .map(([code, label]) => <option key={code} value={code}>{code === 'DONE' && workspace === 'dispatcher' ? 'К приёмке' : label}</option>)}
      </select></label>
      {!filters.some(tile => tile.status === status) && status !== 'all' && <span className="queue-active-filter mobile-only">{statusNames[status]}</span>}
    </header>}
    {list.isPending && <Feedback text="Загрузка заявок…" />}
    {list.isError && <Feedback text="Не удалось загрузить очередь." retry={() => void list.refetch()} />}
    {list.data && (list.data.items.length ? <>
      {history ? <TicketHistory tickets={list.data.items} /> : <TicketStack tickets={list.data.items} label={title} />}
      <Pagination page={page} hasNext={page * 20 < list.data.total} onChange={next => setParams(history ? { view: 'history', page: String(next) } : { status, page: String(next) })} />
    </> : <section className="empty-panel"><h2>{status === 'NEW' ? 'Новых заявок пока нет' : 'Заявок пока нет'}</h2></section>)}
    <Outlet />
  </main>
}
