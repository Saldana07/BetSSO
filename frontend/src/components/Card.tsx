import { useId, type ReactNode } from 'react'
import { Icon } from './Icon'

/** Panel con título. Un solo estilo para toda la página. */
export function Card({ title, note, aside, children }: { title: string; note?: ReactNode; aside?: ReactNode; children: ReactNode }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="flex min-w-0 flex-col gap-5 rounded-2xl border border-ink-700 bg-ink-900 p-5 sm:p-6">
      <div className="flex flex-col gap-1">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 id={id} className="m-0 text-base font-semibold">{title}</h2>
          {aside && <span className="text-sm text-muted">{aside}</span>}
        </div>
        {note && <p className="m-0 max-w-3xl text-sm leading-relaxed text-muted">{note}</p>}
      </div>
      {children}
    </section>
  )
}

export interface Stat {
  label: string
  value: ReactNode
  note?: ReactNode
  tone?: string
  help?: string
}

export const toneOf = (v: number | null | undefined) => (v == null ? 'text-faint' : v > 0 ? 'text-win' : v < 0 ? 'text-loss' : 'text-fg')

/** Cifras en fila, sin cajas alrededor de cada una. */
export function Stats({ items }: { items: Stat[] }) {
  return (
    <dl className="m-0 grid grid-cols-[repeat(auto-fit,minmax(8.5rem,1fr))] gap-x-6 gap-y-5">
      {items.map((s) => (
        <div key={s.label} className="flex flex-col gap-1">
          <dt className="flex items-center gap-1 text-[13px] text-muted">
            {s.label}
            {s.help && <Help label={s.label} text={s.help} />}
          </dt>
          <dd className={`m-0 text-2xl leading-tight font-semibold tabular-nums ${s.tone ?? ''}`}>{s.value}</dd>
          {s.note && <dd className="m-0 text-[13px] text-muted">{s.note}</dd>}
        </div>
      ))}
    </dl>
  )
}

/** Explicación que se abre al tocar (un `title` no existe en el celular). */
export function Help({ label, text }: { label: string; text: string }) {
  const id = useId()
  return (
    <>
      <button type="button" popoverTarget={id} aria-label={`Qué es: ${label}`} className="relative -my-1 flex size-6 items-center justify-center rounded-full text-faint after:absolute after:-inset-2 hover:text-fg">
        <Icon name="info" size={14} />
      </button>
      <span id={id} popover="auto" className="menu w-72 max-w-[calc(100vw-2rem)] rounded-xl border border-ink-600 bg-ink-850 p-4 text-left text-sm leading-relaxed font-normal text-fg-2 shadow-xl shadow-black/60">
        {text}
      </span>
    </>
  )
}

/** Tabla que en pantallas angostas se desplaza de lado (también con el teclado). */
export function TableScroll({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="region" aria-label={label} tabIndex={0} className="overflow-x-auto overscroll-x-contain">
      {children}
    </div>
  )
}

export const th = 'pb-2 pl-3 text-right text-[13px] font-medium text-muted first:pl-0 first:text-left'
export const td = 'py-2.5 pl-3 text-right tabular-nums first:pl-0 first:text-left'

export function Note({ children }: { children: ReactNode }) {
  return (
    <p className="m-0 flex items-start gap-2.5 text-sm leading-relaxed text-warn">
      <Icon name="alert" size={16} className="mt-1" />
      <span className="min-w-0">{children}</span>
    </p>
  )
}

export function Status({ children, error = false }: { children: ReactNode; error?: boolean }) {
  return <p role={error ? 'alert' : 'status'} className={`m-0 py-12 text-center text-sm ${error ? 'text-loss' : 'text-muted'}`}>{children}</p>
}
