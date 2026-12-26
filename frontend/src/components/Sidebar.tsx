import { useEffect, useRef } from 'react'
import type { Section } from '../useRoute'
import { Icon, type IconName } from './Icon'

const SECTIONS: { value: Section; label: string; short: string; icon: IconName }[] = [
  { value: 'europa', label: 'Europa', short: 'Europa', icon: 'globe' },
  { value: 'colombia', label: 'Colombia', short: 'Colombia', icon: 'flag' },
  { value: 'nba', label: 'NBA', short: 'NBA', icon: 'ball' },
  { value: 'nba_players', label: 'NBA jugadores', short: 'Jugadores', icon: 'user' },
  { value: 'combinada', label: 'Combinada', short: 'Combinada', icon: 'layers' },
  { value: 'plan', label: 'Plan del día', short: 'Plan', icon: 'ticket' },
]

function Brand() {
  return (
    <div className="flex items-center gap-2.5">
      <span className="flex size-8 items-center justify-center rounded-lg bg-lime text-ink-950">
        <Icon name="ticket" strokeWidth={2} />
      </span>
      <span className="text-base font-bold tracking-tight">Apuesta Segura</span>
    </div>
  )
}

interface NavProps {
  section: Section
  onSection: (s: Section) => void
}

/** Escritorio: solo los apartados. */
export function Sidebar({ section, onSection }: NavProps) {
  return (
    <aside className="sticky top-0 hidden h-dvh w-58 shrink-0 flex-col gap-8 border-r border-ink-700 px-4 py-7 lg:flex">
      <div className="px-2"><Brand /></div>
      <nav aria-label="Apartados" className="flex flex-col gap-1">
        {SECTIONS.map((s) => {
          const active = s.value === section
          return (
            <button
              key={s.value}
              type="button"
              onClick={() => onSection(s.value)}
              aria-current={active ? 'page' : undefined}
              className={`flex min-h-11 items-center gap-3 rounded-xl px-3 text-left text-[15px] transition-colors ${
                active ? 'bg-ink-800 font-semibold text-fg' : 'font-medium text-muted hover:bg-ink-900 hover:text-fg'
              }`}
            >
              <Icon name={s.icon} className={active ? 'text-lime' : ''} />
              {s.label}
            </button>
          )
        })}
      </nav>
    </aside>
  )
}

/** Celular y tableta: los apartados en una fila que se desplaza. */
export function MobileTopBar({ section, onSection }: NavProps) {
  const nav = useRef<HTMLElement>(null)
  // El apartado abierto siempre a la vista en la fila.
  useEffect(() => {
    const row = nav.current
    const b = row?.querySelector<HTMLElement>('[aria-current]')
    if (row && b) row.scrollLeft = b.offsetLeft - (row.clientWidth - b.offsetWidth) / 2
  }, [section])
  return (
    <div className="flex flex-col gap-3 border-b border-ink-700 pt-4 lg:hidden">
      <div className="px-4 sm:px-8"><Brand /></div>
      <nav ref={nav} aria-label="Apartados" className="scroll-row relative flex px-2 sm:px-6">
        {SECTIONS.map((s) => {
          const active = s.value === section
          return (
            <button
              key={s.value}
              type="button"
              onClick={() => onSection(s.value)}
              aria-current={active ? 'page' : undefined}
              className={`min-h-11 flex-none border-b-2 px-3 text-sm whitespace-nowrap transition-colors focus-visible:-outline-offset-2 ${
                active ? 'border-lime font-semibold text-fg' : 'border-transparent font-medium text-muted'
              }`}
            >
              {s.short}
            </button>
          )
        })}
      </nav>
    </div>
  )
}
