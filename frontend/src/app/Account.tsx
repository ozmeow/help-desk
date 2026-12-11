import { Link, useSearchParams } from 'react-router'
import { useNotificationsList } from '../shared/api/generated/client'
import type { Me } from '../shared/api/generated/client/models'
import { csrfToken, formatDate, roleNames } from '../features/tickets/model'
import { Feedback, Icon, Pagination } from '../shared/ui'

export function Notifications() {
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Number(params.get('page')) || 1)
  const list = useNotificationsList({ page }, { query: { staleTime: 0 } })
  return <main className="utility-page notifications-page"><header className="page-paper"><h1>Уведомления</h1></header>
    {list.isPending && <Feedback text="Загрузка уведомлений…" />}
    {list.isError && <Feedback text="Не удалось загрузить уведомления." retry={() => void list.refetch()} />}
    {list.data && <>
      {!list.data.items.length && <div className="empty-panel"><h2>Пока нет уведомлений</h2><p>Здесь появятся события по вашим заявкам.</p></div>}
      <div className="events">{list.data.items.map(n => {
        const chatHash = n.event_type === 'PUBLIC_COMMENT' ? '#comments' : n.event_type === 'INTERNAL_COMMENT' ? '#internal-comments' : ''
        return <article className="event-card" key={n.id}>
          <h2>{!n.is_read && <span className="unread-dot" role="img" aria-label="Непрочитано" />}{n.title}</h2><p>{n.body}</p>
          <footer><time>{formatDate(n.created_at, true)}</time>
            <Link to={{ pathname: `/tickets/${n.ticket_id}`, hash: chatHash }}>{chatHash ? 'Открыть чат →' : 'Открыть заявку →'}</Link>
          </footer>
        </article>
      })}</div>
      <Pagination page={page} hasNext={page * 20 < list.data.total} onChange={next => setParams({ page: String(next) })} />
    </>}
  </main>
}

export function Profile({ user, demo }: { user: Me; demo: boolean }) {
  const names = [user.first_name, user.last_name].filter(Boolean).join(' ')
  const initials = [user.first_name, user.last_name].map(name => name?.[0]).join('')
  return <main className="utility-page profile-page">
    <header className="profile-heading"><div className="avatar" aria-hidden="true">{initials || <Icon name="account" />}</div>
      <div><h1>{names || user.email}</h1><p>{user.roles.map(role => roleNames[role]).join(', ')}</p></div></header>
    <article className="profile-card"><h2>Личные данные</h2>
      <dl><div><dt>Почта</dt><dd>{user.email}</dd></div><div><dt>Телефон</dt><dd>{user.phone || 'Не указан'}</dd></div></dl>
      <Link to="/notifications" className="profile-link"><Icon name="bell" />Уведомления <span aria-hidden="true">→</span></Link>
    </article>
    <div className="profile-actions">
      {demo ? <p className="demo-caption">Демонстрационные данные</p> : <form method="post" action="/api/v1/logout/">
        <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken()} /><button className="action secondary">Выйти</button>
      </form>}
    </div>
  </main>
}
