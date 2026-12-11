import { useState } from 'react'
import { Link, Outlet, useNavigate, useSearchParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import {
  getTicketsListQueryKey, useTicketsDestroy, useTicketsList,
} from '../../shared/api/generated/client'
import type { Ticket } from '../../shared/api/generated/client/models'
import { Dialog, Feedback, Icon, Pagination } from '../../shared/ui'
import { TicketStack } from './TicketStack'
import { csrfOptions, errorMessage } from './model'

type Menu = { ticket: Ticket; top: number; left: number }

export function Tickets() {
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Number(params.get('page')) || 1)
  const list = useTicketsList({ page }, { query: { staleTime: 0 } })
  const [menu, setMenu] = useState<Menu | null>(null)
  const [notice, setNotice] = useState('')
  const client = useQueryClient()
  const navigate = useNavigate()
  const remove = useTicketsDestroy({ fetch: csrfOptions() })

  function openMenu(ticket: Ticket, button: HTMLButtonElement) {
    const box = button.getBoundingClientRect()
    const height = 144
    const top = box.bottom + height < window.innerHeight ? box.bottom + 3 : box.top - height
    setMenu({ ticket, top: Math.max(8, top), left: Math.max(8, Math.min(box.right - 172, window.innerWidth - 180)) })
  }
  function deleteTicket(ticket: Ticket) {
    setMenu(null)
    setNotice('')
    remove.mutate({ id: ticket.id }, {
      onSuccess: () => {
        if (page > 1 && list.data?.items.length === 1) setParams({ page: String(page - 1) }, { replace: true })
        setNotice(`Заявка № ${ticket.code} удалена.`)
        void client.invalidateQueries({ queryKey: getTicketsListQueryKey() })
      },
      onError: error => {
        setNotice(errorMessage(error, 'Не удалось удалить заявку. Попробуйте ещё раз.'))
        void list.refetch()
      },
    })
  }
  return <main className="tickets-page">
    <header className="home-hero">
      <div><h1><span className="mobile-only">Подать заявку</span><span className="desktop-only">Мои заявки</span></h1>
        <p>Заполните форму и отправьте её на рассмотрение</p></div>
      <Link to="/tickets/new" className="add-ticket" aria-label="Подать заявку"><Icon name="plus" /><span className="desktop-only">Подать заявку</span></Link>
    </header>
    {notice && <p className="inline-notice" role="status">{notice} <button aria-label="Закрыть сообщение" onClick={() => setNotice('')}>×</button></p>}
    {list.isPending && <Feedback text="Загрузка заявок…" />}
    {list.isError && <Feedback text="Не удалось загрузить заявки." retry={() => void list.refetch()} />}
    {list.data && !list.data.items.length && <section className="empty-panel">
      <h2>Пока нет заявок</h2><p>Здесь появятся ваши обращения в АХО.</p><Link className="action" to="/tickets/new">Подать первую заявку</Link>
    </section>}
    {list.data && <><TicketStack tickets={list.data.items} label="Мои заявки" renderMenu={ticket =>
        <button className="more-button" aria-label={`Действия заявки № ${ticket.code}`} aria-expanded={menu?.ticket.id === ticket.id}
          aria-haspopup="dialog" disabled={remove.isPending && remove.variables?.id === ticket.id}
          onClick={e => openMenu(ticket, e.currentTarget)}><Icon name="more" /></button>} />
      <Pagination page={page} hasNext={page * 20 < list.data.total} onChange={next => setParams({ page: String(next) })} /></>}
    {menu && <Dialog className="action-menu" style={{ top: menu.top, left: menu.left }} label={`Действия заявки № ${menu.ticket.code}`} onDismiss={() => setMenu(null)}>
      <button onClick={() => { setMenu(null); navigate({ pathname: `/tickets/${menu.ticket.id}`, search: params.toString() }) }}>Открыть заявку</button>
      <button onClick={() => { setMenu(null); navigate({ pathname: `/tickets/${menu.ticket.id}`, search: params.toString(), hash: '#comments' }, { state: { compose: true } }) }}>Дополнить заявку</button>
      <button className="danger" onClick={() => deleteTicket(menu.ticket)}>Удалить</button>
    </Dialog>}
    <Outlet />
  </main>
}
