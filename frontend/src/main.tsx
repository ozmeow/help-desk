import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from 'react-router'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import '@fontsource/inter/cyrillic-400.css'
import '@fontsource/inter/cyrillic-600.css'
import '@fontsource/inter/cyrillic-700.css'
import '@fontsource/inter/latin-400.css'
import '@fontsource/inter/latin-600.css'
import '@fontsource/inter/latin-700.css'
import { useMeRetrieve, useNotificationsList } from './shared/api/generated/client'
import type { Me } from './shared/api/generated/client/models'
import { Feedback, Icon } from './shared/ui'
import { Tickets } from './features/tickets/Tickets'
import { WorkQueue } from './features/tickets/WorkQueue'
import { ticketWorkspace } from './features/tickets/workspace'
import type { TicketWorkspace } from './features/tickets/workspace'
import { NewTicket } from './features/tickets/NewTicket'
import { TicketDetails, TicketSent } from './features/tickets/TicketDetails'
import { Notifications, Profile } from './app/Account'
import { DemoSession } from './app/DemoSession'
import './styles.css'
import './desktop.css'

const defaultOptions = { queries: { retry: false, staleTime: 30_000 }, mutations: { retry: false } }
const sessionClient = new QueryClient({ defaultOptions })
const demo = import.meta.env.MODE === 'demo'
const tabs = [
  { path: '/tickets', label: 'Домой', icon: 'home' },
  { path: '/tickets/new', label: 'Заявки', icon: 'layers' },
  { path: '/notifications', label: 'Уведомления', icon: 'bell' },
  { path: '/profile', label: 'Профиль', icon: 'user' },
] as const

function Wordmark() {
  return <span className="wordmark">HELP <b>21</b></span>
}

function Navigation({ workspace }: { workspace: TicketWorkspace }) {
  const { pathname, search } = useLocation()
  const recent = useNotificationsList({ page: 1 })
  const hasUnread = recent.data?.items.some(event => !event.is_read)
  const params = new URLSearchParams(search)
  const isHistory = workspace === 'assignee' && params.get('view') === 'history'
  const allTickets = workspace !== 'requester' && pathname.startsWith('/tickets') && (isHistory || (workspace !== 'assignee' && params.get('status') === 'all'))
  const ticketsTab = workspace === 'assignee' ? '/tickets?view=history' : workspace === 'requester' ? '/tickets/new' : '/tickets?status=all'
  const active = pathname === '/tickets/new' || pathname.endsWith('/sent') || allTickets ? '/tickets/new' : pathname.startsWith('/tickets') ? '/tickets' : pathname
  return <header className="app-navigation"><div className="navigation-inner">
    <Link className="brand" to="/tickets" aria-label="HELP 21 — на главную"><img src="/art/login-mascot.svg" alt="" /><Wordmark /></Link>
    <nav className="bottom-tabs" aria-label="Основная навигация">{tabs.map(t =>
    <Link key={t.path} to={t.path === '/tickets/new' ? ticketsTab : t.path} aria-label={t.label} aria-description={t.icon === 'bell' && hasUnread ? 'Есть новые уведомления' : undefined} aria-current={active === t.path ? 'page' : undefined}>
      <span className="nav-icon"><Icon name={t.icon} />{t.icon === 'bell' && hasUnread &&
        <span className="nav-dot" role="img" aria-label="Есть новые уведомления" />}</span><span>{t.label}</span>
    </Link>)}</nav>
  </div></header>
}

function App() {
  const me = useMeRetrieve({ query: { staleTime: 0 } })
  const { pathname, search, hash } = useLocation()
  useEffect(() => { window.scrollTo(0, 0) }, [pathname, search])
  if (me.isPending) return <main className="viewport gate"><Feedback text="Открываем Help Desk…" /></main>
  if (me.isError) return <main className="gate">
    <div className="gate-identity"><h1><Wordmark /></h1><img src="/art/login-mascot.svg" width="135" height="146" alt="" />
      <p>Заявки хозяйственной службы School 21</p></div>
    {me.error.status === 401 ? <section className="gate-card"><h2>Вход в Help Desk</h2><p>Войдите, чтобы подать заявку в АХО и следить за её статусом.</p>
      <a className="action yellow" href={`/api/v1/login/?next=${encodeURIComponent(pathname + search + hash)}`}>Войти через Keycloak</a></section>
      : <Feedback text="Не удалось подключиться к Help Desk." retry={() => void me.refetch()} />}
  </main>
  return <Workspace key={`${me.data.id}:${me.data.roles.join(',')}`} user={me.data} />
}

function Workspace({ user }: { user: Me }) {
  const [dataClient] = useState(() => new QueryClient({ defaultOptions }))
  const workspace = ticketWorkspace(user)
  return <QueryClientProvider client={dataClient}><div className="viewport">
    {demo && <DemoSession userId={user.id} />}
    <Navigation workspace={workspace} />
    <Routes>
      <Route path="/" element={<Navigate to={workspace === 'dispatcher' && user.roles.includes('DISPATCHER') ? '/notifications' : '/tickets'} replace />} />
      <Route path="/tickets" element={workspace === 'requester' ? <Tickets /> : <WorkQueue workspace={workspace} admin={user.roles.includes('ADMIN')} />}>
        <Route path=":id" element={<TicketDetails user={user} workspace={workspace} />} />
      </Route>
      <Route path="/tickets/new" element={<NewTicket />} />
      <Route path="/tickets/:id/sent" element={<TicketSent />} />
      <Route path="/notifications" element={<Notifications />} />
      <Route path="/profile" element={<Profile user={user} demo={demo} />} />
      <Route path="*" element={<main className="empty-panel"><h1>Страница не найдена</h1><Link to="/tickets">К заявкам</Link></main>} />
    </Routes>
  </div></QueryClientProvider>
}

createRoot(document.getElementById('root')!).render(
  <StrictMode><QueryClientProvider client={sessionClient}><BrowserRouter><App /></BrowserRouter></QueryClientProvider></StrictMode>,
)
