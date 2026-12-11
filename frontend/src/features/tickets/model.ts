import type { PriorityEnum, TicketStatusEnum } from '../../shared/api/generated/client/models'

export const statusNames: Record<TicketStatusEnum, string> = {
  NEW: 'Новая', ASSIGNED: 'Назначена', IN_PROGRESS: 'В работе',
  DONE: 'Выполнена', CLOSED: 'Закрыта', POSTPONED: 'Отложена',
}
export const priorityNames: Record<PriorityEnum, string> = { LOW: 'Низкий', NORMAL: 'Средний', HIGH: 'Высокий' }
export const roleNames = { REQUESTER: 'Заявитель', ASSIGNEE: 'Исполнитель', DISPATCHER: 'Диспетчер', AHO_HEAD: 'Руководитель АХО', ADMIN: 'Администратор' }
export const primaryCategories = [
  { code: 'ELECTRO', label: 'Электро' }, { code: 'WATER', label: 'Вода' }, { code: 'HEATING', label: 'Отопление' },
  { code: 'AC', label: 'Кондиционер' }, { code: 'PREMISES', label: 'Помещения' }, { code: 'OTHER', label: 'Другое' },
]

const dateFormat = new Intl.DateTimeFormat('ru-RU', { timeZone: 'Europe/Moscow' })
const timeFormat = new Intl.DateTimeFormat('ru-RU', { timeZone: 'Europe/Moscow', hour: '2-digit', minute: '2-digit' })
export function formatDate(value: string, withTime = false) {
  const date = new Date(value)
  return withTime ? `${dateFormat.format(date)}, ${timeFormat.format(date)}` : dateFormat.format(date)
}

export function csrfToken() {
  return document.cookie.split('; ').find(part => part.startsWith('csrftoken='))?.slice('csrftoken='.length) ?? ''
}
export function csrfOptions(): RequestInit {
  return { headers: { 'X-CSRFToken': csrfToken() } }
}

export function errorMessage(error: unknown, fallback: string) {
  if (!error || typeof error !== 'object' || !('info' in error)) return fallback
  const info = error.info
  if (!info || typeof info !== 'object') return fallback
  if ('message' in info && typeof info.message === 'string') return info.message
  if ('detail' in info && typeof info.detail === 'string') return info.detail
  return fallback
}
