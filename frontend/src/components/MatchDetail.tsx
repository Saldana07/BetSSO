import { useEffect, useId, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { isNba, kickoffLong } from '../format'
import type { PickOfTheDay, Scope } from '../types'
import { Icon } from './Icon'
import { MarketsTab } from './MarketsTab'
import { NbaInjuries } from './NbaInjuries'
import { PickTicket } from './PickTicket'
import { SimulationTab } from './SimulationTab'

export interface MatchRef {
  match_id: number
  home_team: string
  away_team: string
  league: string
  kickoff_utc: string
}

type Tab = 'markets' | 'general' | 'simulation' | 'injuries'

const TABS: { id: Tab; label: string }[] = [
  { id: 'markets', label: 'Todos los mercados' },
  { id: 'general', label: 'Pick' },
  { id: 'simulation', label: 'Simulación Montecarlo' },
  { id: 'injuries', label: 'Lesiones' },
]

export function MatchDetail({ match, pick, scope = 'europa', onClose }: { match: MatchRef; pick?: PickOfTheDay; scope?: Scope; onClose: () => void }) {
  // Si el partido tiene un pick estricto, se abre en él; si no, en el análisis de mercados.
  const [tab, setTab] = useState<Tab>(pick ? 'general' : 'markets')

  const dialog = useRef<HTMLDialogElement>(null)
  const tablist = useRef<HTMLDivElement>(null)
  const pressedOutside = useRef(false)
  const id = useId()

  // El navegador pone el foco dentro, cierra con Esc / gesto «atrás» y devuelve el foco.
  useEffect(() => {
    const d = dialog.current
    if (d && !d.open) d.showModal()
  }, [])

  // Clic fuera: presionar y soltar fuera (arrastrar una selección de texto no cierra).
  const outside = (e: PointerEvent) => {
    const b = dialog.current!.getBoundingClientRect()
    return e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom
  }

  // Las lesiones (parte de ESPN) solo en la NBA; la simulación es del modelo de goles.
  const nba = isNba(scope)
  const tabs = TABS.filter((t) => (pick || t.id !== 'general') && (nba ? t.id !== 'simulation' : t.id !== 'injuries'))

  // Flechas para moverse; Enter o espacio eligen (cada pestaña pide datos).
  const onTabKey = (e: KeyboardEvent) => {
    const items = [...(tablist.current?.querySelectorAll<HTMLElement>('[role=tab]') ?? [])]
    const at = items.indexOf(document.activeElement as HTMLElement)
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: items.length - 1 }[e.key]
    if (to === undefined || at < 0) return
    e.preventDefault()
    items[(to + items.length) % items.length].focus()
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby={`${id}-title`}
      onClose={onClose}
      onPointerDown={(e) => { pressedOutside.current = outside(e) }}
      onPointerUp={(e) => { if (pressedOutside.current && outside(e)) dialog.current?.close() }}
      className="match-dialog w-full max-w-3xl border border-ink-500 bg-ink-900 p-0 text-fg"
    >
        <div className="sticky top-0 z-10 border-b border-ink-600 bg-ink-900 px-5 pt-4 sm:px-6 sm:pt-5">
          <div className="mb-2 flex items-start justify-between gap-3">
            <div className="flex flex-col gap-1">
              <span className={`text-xs font-semibold tracking-[0.12em] uppercase ${nba ? 'text-sky' : 'text-lime'}`}>{match.league}</span>
              <h1 id={`${id}-title`} className="m-0 font-display text-xl font-extrabold tracking-tight sm:text-[28px]">
                {match.home_team} <span className="text-faint">vs</span> {match.away_team}
              </h1>
              <span className="text-[13px] text-muted">{kickoffLong(match.kickoff_utc)}</span>
            </div>
            <button
              type="button"
              onClick={() => dialog.current?.close()}
              aria-label="Cerrar"
              className="flex size-11 items-center justify-center rounded-xl text-muted transition-colors hover:bg-ink-800 hover:text-fg"
            >
              <Icon name="x" size={20} />
            </button>
          </div>
          <div ref={tablist} role="tablist" aria-label="Análisis del partido" onKeyDown={onTabKey} className="scroll-row flex gap-1">
            {tabs.map((t) => (
              <button
                key={t.id}
                type="button"
                role="tab"
                id={`${id}-${t.id}`}
                tabIndex={tab === t.id ? 0 : -1}
                aria-selected={tab === t.id}
                onClick={() => setTab(t.id)}
                className={`-mb-px min-h-11 flex-none border-b-2 px-3 text-sm font-medium whitespace-nowrap transition-colors ${
                  tab === t.id ? 'border-lime text-fg' : 'border-transparent text-muted hover:text-fg'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>

        <div role="tabpanel" aria-labelledby={`${id}-${tab}`} tabIndex={0} className="p-4 sm:p-6">
          {tab === 'markets' && <MarketsTab matchId={match.match_id} scope={scope} />}
          {tab === 'general' && pick && <PickTicket pick={pick} scope={scope} variant="detail" />}
          {tab === 'simulation' && <SimulationTab matchId={match.match_id} />}
          {tab === 'injuries' && <NbaInjuries matchId={match.match_id} />}
        </div>
    </dialog>
  )
}
