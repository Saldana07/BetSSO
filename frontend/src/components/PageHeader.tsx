import { cap, dayDate, type DayOffset } from '../format'
import type { Scope } from '../types'
import type { Actions } from '../useActions'
import type { View } from '../useRoute'
import { ActionMenu } from './ActionMenu'
import { DayTabs } from './Controls'

/** Cabecera de todas las pantallas: dónde estoy, qué día y actualizar. */
export function PageHeader({ title, dayOffset, onDay, scope, actions, onReload }: {
  title: string
  dayOffset: DayOffset
  onDay: (d: DayOffset) => void
  scope: Scope
  actions: Actions
  onReload: () => void
}) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-x-6 gap-y-4">
      <div className="flex flex-col gap-1">
        <h1 className="m-0 text-2xl leading-tight font-bold tracking-tight sm:text-[28px]">{title}</h1>
        <span className="text-sm text-muted">{cap(dayDate(dayOffset))}</span>
      </div>
      <div className="flex w-full flex-wrap items-center justify-between gap-2.5 sm:w-auto">
        <DayTabs value={dayOffset} onChange={onDay} />
        <ActionMenu scope={scope} actions={actions} onReload={onReload} />
      </div>
      {actions.error && <p role="alert" className="m-0 w-full text-sm text-loss">{actions.error}</p>}
    </header>
  )
}

export function ViewNav({ value, counts, onChange }: { value: View; counts: Partial<Record<View, number>>; onChange: (v: View) => void }) {
  return (
    <nav aria-label="Vista" className="flex gap-6 border-b border-ink-700">
      {([['picks', 'Picks'], ['partidos', 'Partidos'], ['resultados', 'Resultados']] as const).map(([v, label]) => (
        <button
          key={v}
          type="button"
          aria-current={v === value ? 'page' : undefined}
          onClick={() => onChange(v)}
          className={`-mb-px flex min-h-11 items-center gap-2 border-b-2 text-[15px] transition-colors ${
            v === value ? 'border-lime font-semibold text-fg' : 'border-transparent font-medium text-muted hover:text-fg'
          }`}
        >
          {label}
          {!!counts[v] && <span className="text-[13px] font-normal text-muted tabular-nums">{counts[v]}</span>}
        </button>
      ))}
    </nav>
  )
}
