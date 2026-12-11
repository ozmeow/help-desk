import { useEffect, useRef } from 'react'
import type { CSSProperties, ReactNode } from 'react'

type IconName = 'plus' | 'home' | 'layers' | 'bell' | 'user' | 'date' | 'more' | 'close' | 'comments' | 'account' | 'send' | 'lock'

export function Icon({ name }: { name: IconName }) {
  return <span aria-hidden="true" className="icon" style={{ maskImage: `url(/art/${name}.svg)` }} />
}

export function Dialog({ label, onDismiss, children, className = '', style }: {
  label: string
  onDismiss: () => void
  children: ReactNode
  className?: string
  style?: CSSProperties
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return <dialog ref={ref} aria-label={label} className={className} style={style}
    onCancel={event => { event.preventDefault(); onDismiss() }}
    onClick={event => {
      if (event.target !== event.currentTarget) return
      const bounds = event.currentTarget.getBoundingClientRect()
      if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) onDismiss()
    }}>{children}</dialog>
}

export function Feedback({ text, retry }: { text: string; retry?: () => void }) {
  return <div className="feedback" role={retry ? 'alert' : 'status'}>
    <p>{text}</p>{retry && <button type="button" className="text-button" onClick={retry}>Повторить</button>}
  </div>
}

export function Pagination({ page, hasNext, onChange }: { page: number; hasNext: boolean; onChange: (page: number) => void }) {
  if (page === 1 && !hasNext) return null
  return <nav className="pagination" aria-label="Страницы">
    <button disabled={page === 1} onClick={() => onChange(page - 1)}>Назад</button>
    <span>Страница {page}</span>
    <button disabled={!hasNext} onClick={() => onChange(page + 1)}>Дальше</button>
  </nav>
}
