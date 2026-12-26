import { useId, useRef, useState, type KeyboardEvent } from 'react'
import { isNba, kickoffLong } from '../format'
import type { PickOfTheDay, Scope } from '../types'
import { Icon } from './Icon'
import { MarketsTab } from './MarketsTab'
import { Modal } from './Modal'
import { NbaInjuries } from './NbaInjuries'
import { PickDetail } from './PickDetail'
import { SimulationTab } from './SimulationTab'

export interface MatchRef {
  match_id: number
  home_team: string
  away_team: string
  league: string
  kickoff_utc: string
}

type Tab = 'pick' | 'markets' | 'simulation' | 'injuries'

const TABS: { id: Tab; label: string }[] = [
  { id: 'pick', label: 'Pick' },
  { id: 'markets', label: 'Mercados' },
  { id: 'simulation', label: 'Simulación' },
  { id: 'injuries', label: 'Lesiones' },
]

export function MatchDetail({ match, pick, scope = 'europa', onClose }: { match: MatchRef; pick?: PickOfTheDay; scope?: Scope; onClose: () => void }) {
  const [tab, setTab] = useState<Tab>(pick ? 'pick' : 'markets')
  const dialog = useRef<HTMLDialogElement>(null)
  const tablist = useRef<HTMLDivElement>(null)
  const id = useId()

  // Las lesiones (parte de ESPN) solo en la NBA; la simulación es del modelo de goles.
  const nba = isNba(scope)
  const tabs = TABS.filter((t) => (pick || t.id !== 'pick') && (nba ? t.id !== 'simulation' : t.id !== 'injuries'))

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
    <Modal ref={dialog} labelledBy={`${id}-title`} onClose={onClose} className="modal-full w-full max-w-3xl rounded-2xl">
      <div className="sticky top-0 z-10 border-b border-ink-700 bg-ink-900 px-5 pt-5 sm:px-6">
        <div className="mb-2 flex items-start justify-between gap-3">
          <div className="flex flex-col gap-1">
            <h2 id={`${id}-title`} className="m-0 text-xl leading-tight font-bold tracking-tight">{match.home_team} vs {match.away_team}</h2>
            <span className="text-sm text-muted">{match.league} · {kickoffLong(match.kickoff_utc)}</span>
          </div>
          <button
            type="button"
            onClick={() => dialog.current?.close()}
            aria-label="Cerrar"
            className="-mt-2 -mr-2 flex size-11 shrink-0 items-center justify-center rounded-xl text-muted transition-colors hover:bg-ink-800 hover:text-fg"
          >
            <Icon name="x" size={20} />
          </button>
        </div>
        <div ref={tablist} role="tablist" aria-label="Análisis del partido" onKeyDown={onTabKey} className="scroll-row flex gap-5">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              id={`${id}-${t.id}`}
              tabIndex={tab === t.id ? 0 : -1}
              aria-selected={tab === t.id}
              aria-controls={`${id}-panel`}
              onClick={() => setTab(t.id)}
              className={`min-h-11 flex-none border-b-2 text-sm whitespace-nowrap transition-colors focus-visible:-outline-offset-2 ${
                tab === t.id ? 'border-lime font-semibold text-fg' : 'border-transparent font-medium text-muted hover:text-fg'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>
      <div role="tabpanel" id={`${id}-panel`} aria-labelledby={`${id}-${tab}`} tabIndex={0} className="p-5 focus-visible:-outline-offset-2 sm:p-6">
        {tab === 'pick' && pick && <PickDetail pick={pick} scope={scope} />}
        {tab === 'markets' && <MarketsTab matchId={match.match_id} scope={scope} />}
        {tab === 'simulation' && <SimulationTab matchId={match.match_id} />}
        {tab === 'injuries' && <NbaInjuries matchId={match.match_id} />}
      </div>
    </Modal>
  )
}
