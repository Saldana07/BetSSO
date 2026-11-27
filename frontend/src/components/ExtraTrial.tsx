import { useEffect, useState } from 'react'
import { getPriceTrial } from '../api'
import { kickoffLabel } from '../format'
import type { ExtraLine, PriceTrialResponse } from '../types'
import { formatMarket, formatSelection } from './MarketLabel'

const signedPct = (v: number) => `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}%`
const GROUPS = ['Goles', 'Córners', 'Faltas'] as const

function Result({ win }: { win: boolean | null }) {
  if (win == null) return null
  return (
    <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${win ? 'bg-win/15 text-win' : 'bg-loss/15 text-loss'}`}>
      {win ? 'Ganó' : 'Perdió'}
    </span>
  )
}

function Line({ l, onOpen }: { l: ExtraLine; onOpen: (l: ExtraLine) => void }) {
  return (
    <button
      type="button"
      onClick={() => onOpen(l)}
      className="flex min-w-0 flex-col gap-1.5 rounded-2xl border border-ink-600 bg-ink-800 p-4 text-left transition-colors hover:border-ink-500 focus-visible:outline-2 focus-visible:outline-sky"
    >
      <span className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
        <span className="truncate">
          {kickoffLabel(l.kickoff_utc)} · {l.league}
        </span>
        <Result win={l.is_win} />
      </span>
      <span className="truncate text-sm font-semibold text-fg">
        {l.home_team} vs {l.away_team}
      </span>
      <span className="text-sm text-fg-2">
        {formatMarket(l.market)} · <span className="font-semibold text-fg">{formatSelection(l.market, l.selection)}</span>
      </span>
      <span className="flex flex-wrap items-baseline gap-x-3 font-mono text-xs text-muted">
        <span>
          cuota <span className="text-base font-bold text-fg">{l.odds.toFixed(2)}</span> {l.bookmaker}
        </span>
        <span>prob. {(l.probability * 100).toFixed(0)} %</span>
        <span>apuesta {(l.stake * 100).toFixed(2)} %</span>
      </span>
    </button>
  )
}

/** Goles, córners y faltas a prueba: se muestran, no son picks (sin ventaja comprobada). */
export function ExtraTrial({ day, when, refreshKey, onOpen }: { day: string; when: string; refreshKey: number; onOpen: (l: ExtraLine) => void }) {
  const [data, setData] = useState<PriceTrialResponse | null>(null)

  useEffect(() => {
    let alive = true
    getPriceTrial(day)
      .then((d) => alive && setData(d))
      .catch(() => alive && setData(null))
    return () => {
      alive = false
    }
  }, [day, refreshKey])

  if (!data) return null
  return (
    <section aria-label="Goles, córners y faltas a prueba" className="flex flex-col gap-4 rounded-3xl border border-warn/40 bg-ink-900 p-5 sm:p-6">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 className="m-0 text-base font-bold text-fg">Goles, córners y faltas</h2>
        <span className="rounded-full border border-warn-line px-2.5 py-0.5 text-[11px] font-semibold tracking-[0.08em] text-warn uppercase">
          A prueba · sin ventaja comprobada
        </span>
      </div>
      {data.extra_lines.length === 0 && <p className="m-0 text-sm text-muted">Ninguna para {when} entre cuota 1.50 y 2.00.</p>}
      {GROUPS.map((g) => {
        const lines = data.extra_lines.filter((l) => l.group === g)
        const k = data.extra.find((c) => c.label === g)
        if (!lines.length && !k?.n) return null
        return (
          <div key={g} className="flex flex-col gap-2">
            <div className="flex flex-wrap items-baseline gap-x-3 text-sm">
              <h3 className="m-0 text-sm font-bold text-fg-2">{g}</h3>
              <span className="text-muted">
                {k && k.n > 0 ? (
                  <>
                    contador: {k.won}/{k.n} ganadas · resultado{' '}
                    <span className={`font-mono ${k.roi == null ? '' : k.roi > 0 ? 'text-win' : 'text-loss'}`}>{k.roi == null ? '—' : signedPct(k.roi)}</span>
                  </>
                ) : (
                  'contador: todavía sin jugar ninguna'
                )}
              </span>
            </div>
            {lines.length > 0 && (
              <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
                {lines.map((l) => (
                  <Line key={`${l.match_id}-${l.market}-${l.selection}`} l={l} onOpen={onOpen} />
                ))}
              </div>
            )}
          </div>
        )
      })}
      <p className="m-0 text-xs text-muted">
        La más probable de cada partido según modelo y casa, entre 1.50 y 2.00. Medido desde septiembre, ni goles ni córners le ganaron a la
        casa; por eso no van con los picks y la apuesta es la mínima. Las faltas casi no salen: la API dejó de traerlas en la mayoría de partidos.
      </p>
    </section>
  )
}
