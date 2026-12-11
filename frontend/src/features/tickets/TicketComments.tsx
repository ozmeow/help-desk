import { Fragment, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link, useLocation, useNavigate } from 'react-router'
import {
  getNotificationsListQueryKey, getTicketsCommentsListQueryKey, getTicketsRetrieveQueryKey,
  useTicketsCommentsCreate, useTicketsCommentsList,
} from '../../shared/api/generated/client'
import type { Me, PublicComment, TicketDetail, TicketsCommentsListChannel as Channel } from '../../shared/api/generated/client/models'
import { TicketsCommentsCreateBody, ticketsCommentsCreateBodyBodyMax } from '../../shared/api/generated/schemas'
import { Dialog, Feedback, Icon } from '../../shared/ui'
import { csrfOptions, errorMessage, roleNames } from './model'

const day = new Intl.DateTimeFormat('ru-RU', { timeZone: 'Europe/Moscow', day: 'numeric', month: 'long', year: 'numeric' })
const time = new Intl.DateTimeFormat('ru-RU', { timeZone: 'Europe/Moscow', hour: '2-digit', minute: '2-digit' })

export function TicketComments({ ticket, user, channel }: { ticket: TicketDetail; user: Me; channel: Channel }) {
  const { pathname, search, state } = useLocation()
  const navigate = useNavigate()
  const [drafts, setDrafts] = useState({ public: '', internal: '' })
  const internal = channel === 'internal'
  const canSwitch = ticket.available_actions.includes('INTERNAL_COMMENT')
  const close = () => navigate({ pathname, search }, { replace: true })

  return <Dialog label="Комментарии" className="detail-dialog chat-sheet" onDismiss={close}>
    <div className="sheet-handle" />
    <header className="chat-header"><h1>Комментарии</h1>
      <p>Заявка № {ticket.code} · {ticket.title}</p>
      <button className="close-button" aria-label="Закрыть комментарии" onClick={close}><Icon name="close" /></button>
    </header>
    {canSwitch && <nav className="chat-channels" aria-label="Канал переписки">
      <Link to={{ pathname, search, hash: '#comments' }} replace aria-current={!internal ? 'page' : undefined}>Общий чат</Link>
      <Link to={{ pathname, search, hash: '#internal-comments' }} replace aria-current={internal ? 'page' : undefined}>
        <Icon name="lock" />Внутренний чат</Link>
    </nav>}
    <div className={'chat-audience' + (internal ? ' private' : '')}><Icon name={internal ? 'lock' : 'comments'} />
      <div><strong>{internal ? 'Внутренний чат сотрудников' : 'Чат виден заявителю'}</strong>
        <p>{internal ? 'Переписку видят диспетчер, администратор и исполнитель' : 'Заявитель и сотрудники по заявке'}</p></div>
    </div>
    <ChatThread key={channel} ticket={ticket} user={user} channel={channel} draft={drafts[channel]}
      focus={state?.compose === true} onDraft={value => setDrafts(previous => ({ ...previous, [channel]: value }))} />
  </Dialog>
}

function ChatThread({ ticket, user, channel, draft, onDraft, focus }: {
  ticket: TicketDetail; user: Me; channel: Channel; draft: string; onDraft: (value: string) => void; focus: boolean
}) {
  const client = useQueryClient()
  const list = useTicketsCommentsList(ticket.id, { channel }, { query: { staleTime: 0, gcTime: 0, refetchInterval: 5000 } })
  const post = useTicketsCommentsCreate({ fetch: csrfOptions() })
  const sending = useRef(false)
  const scroll = useRef<HTMLDivElement>(null)
  const followLatest = useRef(true)
  const field = useRef<HTMLTextAreaElement>(null)
  const internal = channel === 'internal'
  const denied = [401, 403, 404].includes(list.error?.status ?? 0)
  const canWrite = ticket.available_actions.includes(internal ? 'INTERNAL_COMMENT' : 'COMMENT') && !denied
  const lastId = list.data?.at(-1)?.id
  useEffect(() => {
    if (followLatest.current && scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight
  }, [lastId])
  useEffect(() => {
    if (denied) void client.invalidateQueries({ queryKey: getTicketsRetrieveQueryKey(ticket.id) })
  }, [denied, client, ticket.id])
  useEffect(() => { if (focus) field.current?.focus() }, [focus])

  async function send(event: FormEvent) {
    event.preventDefault()
    const parsed = TicketsCommentsCreateBody.safeParse({ body: draft.trim() })
    if (!parsed.success || sending.current || !canWrite) return
    sending.current = true
    try {
      const comment = await post.mutateAsync({ id: ticket.id, params: { channel }, data: parsed.data })
      const key = getTicketsCommentsListQueryKey(ticket.id, { channel })
      await client.cancelQueries({ queryKey: key, exact: true })
      client.setQueryData<PublicComment[]>(key, existing => existing && !existing.some(c => c.id === comment.id) ? [...existing, comment] : existing)
      followLatest.current = true
      onDraft('')
      void client.invalidateQueries({ queryKey: key, exact: true })
      if (!internal) void client.invalidateQueries({ queryKey: getTicketsRetrieveQueryKey(ticket.id) })
      void client.invalidateQueries({ queryKey: getNotificationsListQueryKey() })
    } catch {
      void list.refetch()
    } finally {
      sending.current = false
    }
  }

  return <>
    <div className="chat-history" ref={scroll} role="log" aria-label={internal ? 'Сообщения внутреннего чата' : 'Сообщения общего чата'} onScroll={event => {
      const el = event.currentTarget
      followLatest.current = el.scrollHeight - el.scrollTop - el.clientHeight < 60
    }}>
      {list.isPending && <Feedback text="Загрузка переписки…" />}
      {list.isError && <Feedback text={denied ? 'Переписка недоступна.' : 'Не удалось загрузить сообщения.'} retry={denied ? undefined : () => void list.refetch()} />}
      {list.isSuccess && (!list.data.length ? <p className="chat-empty">Пока нет сообщений</p> : list.data.map((comment, index, messages) => {
        const date = new Date(comment.created_at)
        const dateLabel = day.format(date)
        const own = comment.author_user_id === user.id
        const owner = comment.author_user_id === ticket.requester_id ? ticket.requester ?? (own ? user : null) : null
        const name = owner && [owner.first_name, owner.last_name].filter(Boolean).join(' ')
        const role = roleNames[comment.author_role] ?? 'Участник'
        return <Fragment key={comment.id}>
          {(!index || day.format(new Date(messages[index - 1].created_at)) !== dateLabel) && <p className="chat-date">{dateLabel}</p>}
          <article className={'chat-bubble' + (own ? ' own' : '')} data-role={comment.author_role}>
            <header><strong>{name ? name + ' · ' + role.toLowerCase() : role}{own && ' · Вы'}</strong><time dateTime={comment.created_at}>{time.format(date)}</time></header>
            <p className="multiline">{comment.body}</p>
          </article>
        </Fragment>
      }))}
    </div>
    {canWrite && <form className="chat-composer" onSubmit={send}>
      {post.isError && <p role="alert" className="field-error">{errorMessage(post.error, 'Не удалось отправить сообщение. Попробуйте ещё раз.')}</p>}
      <textarea ref={field} rows={1} aria-label={internal ? 'Внутренний комментарий' : 'Публичный комментарий'}
        placeholder={internal ? 'Написать во внутренний чат…' : 'Написать комментарий…'}
        value={draft} maxLength={ticketsCommentsCreateBodyBodyMax} disabled={post.isPending}
        onChange={event => onDraft(event.target.value)} />
      <button aria-label="Отправить комментарий" disabled={post.isPending || !draft.trim()}><Icon name="send" /></button>
    </form>}
  </>
}
