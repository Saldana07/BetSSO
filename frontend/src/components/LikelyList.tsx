import { useEffect, useState } from 'react'
import { getLikely } from '../api'
import type { LikelyResponse } from '../types'
import { Icon } from './Icon'
import { formatMarket, formatSelection } from './MarketLabel'

const pct = (p: number) => `${(p * 100).toFixed(0)}%`

function time(iso: string): string {
  return new Date(iso).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit' })
}

/** "Las más probables": lo que tiene más probabilidad de darse según las
 *  casas, aunque no pague de más. Con su historial real al lado. */
export function LikelyList({ day, scope, when, refreshKey }: {
  day: string
  scope: 'europa' | 'colombia'
  when: string
  refreshKey: number
}) {
  const [data, setData] = useState<LikelyResponse | null>(null)

  useEffect(() => {
    let alive = true
    getLikely(day, scope)
      .then((d) => alive && setData(d))
      .catch(() => alive && setData(null))
    return () => {
      alive = false
    }
  }, [day, scope, refreshKey])

  if (!data || data.bets.length === 0) return null
  const r = data.record
  const now = Date.now()

  return (
    <details className="group rounded-3xl border border-ink-600 bg-ink-900">
      <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-3 px-6 py-4 [&::-webkit-details-marker]:hidden">
        <span className="flex items-center gap-2.5 text-sm font-semibold text-fg-2">
          <Icon name="chevronRight" size={18} className="text-faint transition-transform group-open:rotate-90" />
          Las más probables de {when}
        </span>
        <span className="text-xs text-faint">{data.bets.length} {data.bets.length === 1 ? 'línea' : 'líneas'}</span>
      </summary>
      <section aria-label={`Las más probables de ${when}`} className="flex flex-col gap-3 px-4 pb-6 sm:px-6">
      <div className="flex flex-col gap-1">
        <p className="m-0 text-sm text-muted">
          Lo que más probablemente se va a dar según las casas ({pct(data.min_probability)} o más, cuota de{' '}
          {data.min_odds.toFixed(2)} a {data.max_odds.toFixed(2)}, en tus casas). No pagan de más: aciertan seguido, pero apostarlas todas deja el margen de la casa en contra.
        </p>
        {r && r.n > 0 && (
          <p className="m-0 text-sm text-fg-2">
            En lo ya jugado: <strong className="font-mono text-win">{r.won} de {r.n}</strong> acertadas ({pct(r.won / r.n)}; las casas
            decían {pct(r.expected)}), resultado{' '}
            <strong className={`font-mono ${r.roi < 0 ? 'text-loss' : 'text-win'}`}>
              {r.roi > 0 ? '+' : ''}
              {(r.roi * 100).toFixed(1)}%
            </strong>{' '}
            por apuesta.
          </p>
        )}
      </div>
      <ul className="m-0 grid list-none gap-2 p-0 md:grid-cols-2 xl:grid-cols-3">
        {data.bets.map((b) => {
          const started = new Date(b.kickoff_utc).getTime() <= now
          return (
            <li key={b.match_id} className="cyber-card flex min-w-0 items-center justify-between gap-3 rounded-xl px-4 py-3">
              <div className="flex min-w-0 flex-col gap-0.5">
                <span className="truncate text-xs text-muted">
                  <span className="font-mono">{time(b.kickoff_utc)}</span> · {b.league}
                </span>
                <span className="truncate text-sm font-semibold text-fg-2">
                  {b.home_team} <span className="text-xs text-faint">vs</span> {b.away_team}
                </span>
                <span className="text-base font-bold text-fg">
                  {formatSelection(b.market, b.selection, { home: b.home_team, away: b.away_team })}
                </span>
                <span className="text-xs text-muted">
                  {formatMarket(b.market)} · rentable desde <span className="font-mono text-fg-2">{(1 / b.probability).toFixed(2)}</span>
                </span>
              </div>
              <div className="flex shrink-0 flex-col items-end gap-0.5">
                <span className="font-mono text-lg font-bold text-fg">{b.odds.toFixed(2)}</span>
                <span className="text-xs text-muted">{b.bookmaker}</span>
                {b.is_win != null ? (
                  <span className={`flex items-center gap-1 text-xs font-bold ${b.is_win ? 'text-win' : 'text-loss'}`}>
                    <Icon name={b.is_win ? 'check' : 'x'} size={12} strokeWidth={2.4} />
                    {b.is_win ? 'Se dio' : 'No se dio'}
                  </span>
                ) : (
                  <span className="font-mono text-xs font-semibold text-win">{started ? 'ya empezó' : pct(b.probability)}</span>
                )}
              </div>
            </li>
          )
        })}
      </ul>
      </section>
    </details>
  )
}
