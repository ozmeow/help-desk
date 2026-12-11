import { Link, Navigate, useLocation, useNavigate, useParams } from 'react-router'
import {
  useReferenceCategoriesList, useTicketsRetrieve,
} from '../../shared/api/generated/client'
import type { Me, Ticket } from '../../shared/api/generated/client/models'
import { Dialog, Feedback, Icon } from '../../shared/ui'
import { Badges } from './Badges'
import { Assignment } from './Assignment'
import { TicketComments } from './TicketComments'
import { TicketWorkflow } from './TicketWorkflow'
import type { TicketWorkspace } from './workspace'
import { ticketTitle } from './form'
import { formatDate, statusNames } from './model'

export function TicketDetails({ user, workspace }: { user: Me; workspace: TicketWorkspace }) {
  const { id = '' } = useParams()
  const { search, hash } = useLocation()
  const navigate = useNavigate()
  const ticket = useTicketsRetrieve(id, { query: { staleTime: 0 } })
  const categories = useReferenceCategoriesList()
  const data = ticket.isSuccess ? ticket.data : undefined
  const category = categories.data?.find(c => c.id === data?.category_id)
  const close = () => navigate({ pathname: '/tickets', search }, { replace: true })
  const author = data?.requester ?? (data?.requester_id === user.id ? user : null)
  const description = data?.description?.trim() ?? ''
  const [firstLine, ...lines] = description.split(/\r?\n/)
  const derivedTitle = data && data.title === ticketTitle(description)
  const useFirstLine = derivedTitle && firstLine.length <= 140
  const heading = useFirstLine ? firstLine : derivedTitle ? 'Описание заявки' : data?.title
  const body = useFirstLine ? lines.join('\n').trim() : description
  const latest = data?.public_comments.at(-1)
  const dispatch = workspace === 'dispatcher'
  const chat = { pathname: `/tickets/${id}`, search, hash: '#comments' }
  if (data && (hash === '#comments' || hash === '#internal-comments')) {
    if (hash === '#internal-comments' && !data.available_actions.includes('INTERNAL_COMMENT')) return <Navigate to={chat} replace />
    return <TicketComments key={id} user={user} ticket={data} channel={hash === '#comments' ? 'public' : 'internal'} />
  }
  return <Dialog label="Карточка заявки" className={`detail-dialog ${workspace === 'requester' ? 'requester-sheet' : 'staff-sheet'} ${dispatch ? 'dispatch-sheet' : ''}`} onDismiss={close}>
    <div className="sheet-handle" />
    <button className="close-button" aria-label="Закрыть карточку" onClick={close}><Icon name="close" /></button>
    {ticket.isPending && <Feedback text="Загрузка заявки…" />}
    {ticket.isError && <Feedback text={ticket.error.status === 404 ? 'Заявка недоступна.' : 'Не удалось открыть заявку.'} retry={() => void ticket.refetch()} />}
    {data && <>
      <header className="detail-header"><div className="detail-topline"><h1>Заявка № <span className="detail-code">{data.code}</span></h1>
      {!dispatch && <Link to={chat} className="detail-chat" aria-label="Открыть чат заявки"><Icon name="comments" /><span>Комментарии</span></Link>}</div>
      <p className="detail-meta">АХО{category && ` / ${category.name}`} · {formatDate(data.created_at)}</p>
      <div className="detail-badges"><Badges ticket={data} /><span>{data.location_label}</span></div></header>
      <div className="detail-content"><div className="detail-reading">
      <article className="detail-note">
        <h2>{heading}</h2>
        {body && <p className="multiline">{body}</p>}
        <footer>{author && <span>Автор · {[author.first_name, author.last_name].filter(Boolean).join(' ') || author.email}</span>}<time>{formatDate(data.created_at)}</time></footer>
      </article>
      {!dispatch && latest && <Link className="comments comment-preview" to={chat}>
        <h2><Icon name="comments" />{latest.author_role === 'DISPATCHER' ? 'Ответ диспетчера' : latest.author_role === 'ASSIGNEE' ? 'Ответ исполнителя' : 'Последний комментарий'}</h2>
        <p className="multiline">{latest.body}</p>
      </Link>}
      </div>
      <div className="detail-work">{dispatch && <>
        <Assignment key={data.id} ticket={data} />
        <Link to={chat} aria-label="Открыть чат заявки" className="action dispatch-chat"><Icon name="comments" />Открыть комментарии</Link>
        <p className="dispatch-chat-caption">{data.available_actions.includes('INTERNAL_COMMENT') ? 'Общий чат и закрытая переписка с исполнителем' : 'Общий чат с заявителем'}</p>
      </>}
      <TicketWorkflow key={'workflow-' + data.id} ticket={data} assignedToMe={workspace === 'assignee'} />
      </div></div>
    </>}
  </Dialog>
}

export function TicketSent() {
  const { id = '' } = useParams()
  const state = useLocation().state as { created?: Ticket } | null
  const created = state?.created?.id === id ? state.created : undefined
  const ticket = useTicketsRetrieve(id, { query: { enabled: !created } })
  const categories = useReferenceCategoriesList()
  const data = created ?? ticket.data
  if (!data && ticket.isError) return <Feedback text="Не удалось загрузить созданную заявку." retry={() => void ticket.refetch()} />
  if (!data) return <Feedback text="Загрузка подтверждения…" />
  return <main className="success-page">
    <div className="success-message"><img className="success-art" src="/art/success-art.svg" alt="" />
    <h1>Заявка успешно<br />отправлена!</h1></div>
    <section className="receipt">
      <h2>№ {data.code}</h2>
      <dl><div><dt>Категория</dt><dd>{categories.data?.find(c => c.id === data.category_id)?.name ?? (categories.isPending ? 'Загрузка…' : 'Недоступна')}</dd></div>
        <div><dt>Статус</dt><dd>{statusNames[data.status]}</dd></div>
        <div><dt>Отправлена</dt><dd>{formatDate(data.created_at, true)}</dd></div></dl>
      <Link to="/tickets" replace className="action yellow">Отследить заявку</Link>
    </section>
  </main>
}
