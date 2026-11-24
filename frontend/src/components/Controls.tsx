import { DAYS, type DayOffset } from '../format'
import type { CardSize, ConfidenceLevel } from '../types'

function Segmented<T extends string | number | null>({ label, options, value, onChange, size = 'md' }: {
  label: string
  options: { value: T; label: string }[]
  value: T
  onChange: (v: T) => void
  size?: 'md' | 'sm'
}) {
  return (
    <div role="group" aria-label={label} className="scroll-row inline-flex max-w-full gap-1 rounded-2xl border border-ink-600 bg-ink-850 p-1">
      {options.map((o) => {
        const active = o.value === value
        return (
          <button
            key={String(o.value)}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(o.value)}
            className={`flex-none rounded-xl text-sm whitespace-nowrap transition-colors ${size === 'md' ? 'min-h-11 min-w-20 px-4' : 'min-h-11 px-3.5'} ${
              active ? 'bg-fg font-semibold text-ink-950' : 'font-medium text-muted hover:text-fg'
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

const CONFIDENCE: { value: ConfidenceLevel | null; label: string }[] = [
  { value: null, label: 'Toda confianza' },
  { value: 'ALTA', label: 'Alta' },
  { value: 'MEDIA', label: 'Media o más' },
  { value: 'BAJA', label: 'Baja o más' },
]

export function ConfidenceFilter({ value, onChange }: { value: ConfidenceLevel | null; onChange: (v: ConfidenceLevel | null) => void }) {
  return <Segmented label="Confianza" options={CONFIDENCE} value={value} onChange={onChange} size="sm" />
}

const CARD_SIZES: { value: CardSize; label: string }[] = [
  { value: 'compacto', label: 'Compacto' },
  { value: 'normal', label: 'Normal' },
]

export function CardSizeToggle({ value, onChange }: { value: CardSize; onChange: (v: CardSize) => void }) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs font-medium text-faint">Tarjetas</span>
      <Segmented label="Tamaño de las tarjetas" options={CARD_SIZES} value={value} onChange={onChange} size="sm" />
    </div>
  )
}
