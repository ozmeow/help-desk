import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { getTicketsListQueryKey, useReferenceCategoriesList, useReferenceTicketTypesList, useTicketsCreate } from '../../shared/api/generated/client'
import { Feedback } from '../../shared/ui'
import { csrfOptions, errorMessage, primaryCategories } from './model'
import { requesterTicketBody, ticketTitle } from './form'
import { RoomPicker } from './RoomPicker'
import type { SelectedRoom } from './RoomPicker'

type Fields = Partial<Record<'category_id' | 'ticket_type_id' | 'room_id' | 'description' | 'form', string>>

export function NewTicket() {
  const categories = useReferenceCategoriesList()
  const types = useReferenceTicketTypesList()
  const create = useTicketsCreate({ fetch: csrfOptions() })
  const client = useQueryClient()
  const navigate = useNavigate()
  const sending = useRef(false)
  const [categoryId, setCategory] = useState('')
  const [typeId, setType] = useState('')
  const [description, setDescription] = useState('')
  const [location, setLocation] = useState<SelectedRoom | null>(null)
  const [pickingRoom, setPickingRoom] = useState(false)
  const [errors, setErrors] = useState<Fields>({})
  const other = categories.data?.filter(c => !primaryCategories.some(p => p.code === c.code)) ?? []
  const currentType = types.data?.find(t => t.id === Number(typeId))
  const failed = categories.isError ? categories : types.isError ? types : undefined
  function clear(field: keyof Fields) { setErrors(previous => ({ ...previous, [field]: undefined, form: undefined })) }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (sending.current) return
    const body = { description: description.trim(), title: ticketTitle(description), category_id: categoryId, ticket_type_id: Number(typeId), room_id: location?.roomId ?? '' }
    const next: Fields = {}
    if (!categories.data?.some(c => c.id === categoryId)) next.category_id = 'Выберите категорию проблемы.'
    if (!currentType) next.ticket_type_id = 'Выберите тип заявки.'
    if (!location) next.room_id = 'Выберите помещение.'
    const parsed = requesterTicketBody.safeParse(body)
    if (!parsed.success) {
      const descriptionError = parsed.error.issues.find(issue => issue.path[0] === 'description')
      if (descriptionError) next.description = descriptionError.message
      if (!Object.keys(next).length) next.form = 'Проверьте заполненные поля.'
    }
    setErrors(next)
    if (!parsed.success || Object.keys(next).length) return
    sending.current = true
    try {
      const ticket = await create.mutateAsync({ data: parsed.data })
      void client.invalidateQueries({ queryKey: getTicketsListQueryKey() })
      navigate(`/tickets/${ticket.id}/sent`, { replace: true, state: { created: ticket } })
    } catch (error) {
      const fields: Fields = {}
      if (error && typeof error === 'object' && 'info' in error && error.info && typeof error.info === 'object') {
        const info = error.info as Record<string, unknown>
        for (const key of ['category_id', 'ticket_type_id', 'room_id', 'description', 'title'] as const) {
          const value = info[key]
          if (Array.isArray(value) && typeof value[0] === 'string') fields[key === 'title' ? 'description' : key] = value[0]
        }
      }
      if (!Object.keys(fields).length) fields.form = errorMessage(error, 'Не удалось отправить заявку. Проверьте подключение и повторите.')
      setErrors(fields)
    } finally { sending.current = false }
  }

  return <main className="form-page">
    <header className="page-paper"><h1>Новая заявка</h1></header>
    <form onSubmit={submit} noValidate>
      <div className="category-paper">
        <fieldset aria-labelledby="category-title"><div className="category-heading"><span className="field" id="category-title">Категория проблемы</span>
          {other.length > 0 && <select aria-label="Другие категории" className="other-categories" value={other.some(c => c.id === categoryId) ? categoryId : ''} onChange={e => { setCategory(e.target.value); clear('category_id') }}>
            <option value="">Ещё</option>{other.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>}
          </div>
          <div className="category-grid">{primaryCategories.map(p => {
            const category = categories.data?.find(c => c.code === p.code)
            if (!category) return null
            return <button type="button" className={`category category-${p.code.toLowerCase()}`} key={p.code}
              aria-pressed={categoryId === category.id} onClick={() => { setCategory(category.id); clear('category_id') }}>
              <img src={`/art/category-${p.code.toLowerCase()}.svg`} alt="" />{p.label}
            </button>
          })}</div>
          {errors.category_id && <span className="field-error" role="alert">{errors.category_id}</span>}
        </fieldset>
        <label className="field"><span id="ticket-type-label">Тип заявки</span><select required aria-labelledby="ticket-type-label" aria-invalid={!!errors.ticket_type_id} aria-describedby={errors.ticket_type_id ? 'ticket-type-error' : undefined} value={typeId} onChange={e => { setType(e.target.value); clear('ticket_type_id') }}>
          <option value="">Выберите тип</option>{types.data?.map(t => <option value={t.id} key={t.id}>{t.name}</option>)}
        </select></label>
        {errors.ticket_type_id && <span id="ticket-type-error" className="field-error" role="alert">{errors.ticket_type_id}</span>}
        {(categories.isPending || types.isPending) && <p role="status">Загрузка справочников…</p>}
        {failed && <Feedback text="Не удалось загрузить справочник." retry={() => void failed.refetch()} />}
      </div>
      <div className="form-card">
        <label className="field">Описание<textarea required rows={1} aria-invalid={!!errors.description} aria-describedby={errors.description ? 'description-error' : undefined} placeholder="Что произошло?" value={description}
          onChange={e => { setDescription(e.target.value); clear('description') }} /></label>
        {errors.description && <span id="description-error" className="field-error" role="alert">{errors.description}</span>}
        <div className="field"><span id="location-label">Локация</span>
          <button type="button" className="location-field" aria-labelledby="location-label location-value" onClick={() => setPickingRoom(true)}>
            <span id="location-value">{location?.label ?? 'Выберите помещение'}</span><span aria-hidden="true">⌄</span>
          </button>
        </div>
        {errors.room_id && <span className="field-error" role="alert">{errors.room_id}</span>}
        {currentType && <div className="initial-priority"><span>Начальный приоритет</span><strong>{currentType.code === 'EMERGENCY' ? 'Высокий' : 'Средний'}</strong></div>}
        {errors.form && <p className="field-error" role="alert">{errors.form}</p>}
        <button className="action" type="submit" disabled={create.isPending || categories.isPending || types.isPending}>{create.isPending ? 'Отправляем…' : 'Отправить заявку'}</button>
      </div>
    </form>
    {pickingRoom && <RoomPicker value={location} onDismiss={() => setPickingRoom(false)} onSelect={room => { setLocation(room); setPickingRoom(false); clear('room_id') }} />}
  </main>
}
