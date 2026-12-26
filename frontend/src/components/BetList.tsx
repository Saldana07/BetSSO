import type { ReactNode } from 'react'
import { hour } from '../format'
import { Icon } from './Icon'
import { betLabel } from './MarketLabel'

export const signedPct = (v: number) => `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}%`
export const stakePct = (v: number) => `${(v * 100).toFixed(v < 0.01 ? 2 : 1)}%`

/** Lista de apuestas con su título; las filas van en un solo panel. */
export function BetSection({ title, note, tag, children }: { title: string; note?: string; tag?: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-col gap-0.5">
        <h2 className="m-0 flex items-center gap-2.5 text-base font-semibold">
          {title}
          {tag && <span className="text-[13px] font-medium text-warn">{tag}</span>}
        </h2>
        {note && <p className="m-0 text-sm text-muted">{note}</p>}
      </div>
      <BetPanel>{children}</BetPanel>
    </section>
  )
}

export function BetPanel({ children }: { children: ReactNode }) {
  return <ul className="@container m-0 list-none divide-y divide-ink-700 overflow-clip rounded-2xl border border-ink-700 bg-ink-900 p-0">{children}</ul>
}

/** El color nunca va solo: siempre con ícono y palabra. */
export function Outcome({ win, detail }: { win: boolean; detail?: string | null }) {
  return (
    <span className="flex flex-col items-end">
      <span className={`flex items-center gap-1 text-[15px] font-semibold ${win ? 'text-win' : 'text-loss'}`}>
        <Icon name={win ? 'check' : 'x'} size={14} strokeWidth={2.6} />
        {win ? 'Ganó' : 'Perdió'}
      </span>
      {detail && <span className="text-xs text-muted">{detail}</span>}
    </span>
  )
}

export interface Bet {
  home_team: string
  away_team: string
  league: string
  kickoff_utc: string
  market: string
  selection: string
  player?: string | null
  odds: number
  bookmaker: string | null
  is_win: boolean | null
  final_score?: string | null
  stake?: number | null
}

/** Una apuesta por fila: qué, en qué partido, a qué cuota. Lo demás, al tocarla. */
export function BetRow({ bet, stat, onOpen, children }: {
  bet: Bet
  /** El dato que la justifica: ventaja o probabilidad. */
  stat: { value: string; label: string; good?: boolean }
  onOpen: () => void
  /** Avisos (la cuota cambió, casa de referencia). */
  children?: ReactNode
}) {
  const settled = bet.is_win != null
  return (
    <li>
      <button type="button" onClick={onOpen} className="group flex w-full items-center gap-4 px-4 py-3.5 text-left transition-colors hover:bg-ink-850 focus-visible:-outline-offset-2 @xl:px-5">
        <span className="hidden w-18 shrink-0 text-[13px] text-muted @xl:block">{hour(bet.kickoff_utc)}</span>
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="text-[15px] leading-snug font-semibold">
            {betLabel(bet.market, bet.selection, { home: bet.home_team, away: bet.away_team }, bet.player)}
          </span>
          <span className="text-[13px] leading-snug text-muted">
            {bet.home_team} vs {bet.away_team}
            <span className="hidden @xl:inline"> · {bet.league}</span>
          </span>
          <span className="text-[13px] text-muted @xl:hidden">
            {hour(bet.kickoff_utc)}
            {!settled && <> · <span className={stat.good ? 'text-lime' : ''}>{stat.value}</span> {stat.label}</>}
          </span>
          {children}
        </span>
        {!settled && bet.stake != null && bet.stake > 0 && (
          <span className="hidden w-18 shrink-0 flex-col items-end @2xl:flex">
            <span className="text-[15px] tabular-nums">{stakePct(bet.stake)}</span>
            <span className="text-xs text-muted">de la banca</span>
          </span>
        )}
        <span className={`w-22 shrink-0 flex-col items-end ${settled ? 'flex' : 'hidden @xl:flex'}`}>
          {settled ? (
            <Outcome win={bet.is_win!} detail={bet.final_score && `Final ${bet.final_score}`} />
          ) : (
            <>
              <span className={`text-[15px] font-semibold tabular-nums ${stat.good ? 'text-lime' : ''}`}>{stat.value}</span>
              <span className="text-xs text-muted">{stat.label}</span>
            </>
          )}
        </span>
        <span className="flex w-14 shrink-0 flex-col items-end">
          <span className="text-lg leading-tight font-bold tabular-nums">{bet.odds.toFixed(2)}</span>
          <span className="text-xs text-muted">{bet.bookmaker}</span>
        </span>
        <Icon name="chevronRight" size={16} className="hidden text-faint transition-transform group-hover:translate-x-0.5 @xl:block" />
      </button>
    </li>
  )
}

/** Nada que mostrar: qué pasó y a dónde ir. */
export function Empty({ title, body, actions = [] }: { title: string; body?: string; actions?: { label: string; onClick: () => void }[] }) {
  return (
    <div className="flex flex-col items-start gap-4 rounded-2xl border border-ink-700 bg-ink-900 p-6 sm:p-8">
      <div className="flex max-w-xl flex-col gap-1.5">
        <h2 className="m-0 text-lg font-semibold">{title}</h2>
        {body && <p className="m-0 text-[15px] leading-relaxed text-muted">{body}</p>}
      </div>
      {actions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {actions.map((a) => (
            <button key={a.label} type="button" onClick={a.onClick} className="min-h-11 rounded-xl border border-ink-500 px-4 text-sm font-medium transition-colors hover:bg-ink-800">
              {a.label}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export function Loading({ rows = 4 }: { rows?: number }) {
  return (
    <div role="status" className="overflow-clip rounded-2xl border border-ink-700 bg-ink-900">
      <span className="sr-only">Cargando</span>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} aria-hidden="true" className="flex animate-pulse items-center gap-4 border-b border-ink-700 px-5 py-4 last:border-0">
          <div className="flex flex-1 flex-col gap-2">
            <div className="h-3.5 w-2/5 rounded bg-ink-700" />
            <div className="h-3 w-3/5 rounded bg-ink-800" />
          </div>
          <div className="h-5 w-12 rounded bg-ink-700" />
        </div>
      ))}
    </div>
  )
}
