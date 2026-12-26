import { DAYS, type DayOffset } from '../format'

export function Segmented<T extends string | number>({ label, options, value, onChange }: {
  label: string
  options: { value: T; label: string }[]
  value: T
  onChange: (v: T) => void
}) {
  return (
    <div role="group" aria-label={label} className="scroll-row inline-flex max-w-full rounded-xl border border-ink-600">
      {options.map((o) => {
        const active = o.value === value
        return (
          <button
            key={String(o.value)}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(o.value)}
            className={`min-h-11 flex-none rounded-[11px] px-3 text-sm sm:px-4 whitespace-nowrap transition-colors focus-visible:-outline-offset-2 ${
              active ? 'bg-ink-750 font-semibold text-fg' : 'font-medium text-muted hover:text-fg'
            }`}
          >
            {o.label}
          </button>
        )
      })}
    </div>
  )
}

export function DayTabs({ value, onChange }: { value: DayOffset; onChange: (v: DayOffset) => void }) {
  return <Segmented label="Día" options={DAYS} value={value} onChange={onChange} />
}
