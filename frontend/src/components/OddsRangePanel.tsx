import { useEffect, useState } from 'react'
import { getNbaByOdds } from '../api'
import type { OddsRangeLine, OddsRangeResponse } from '../types'
import { Icon } from './Icon'
import { formatMarket, formatSelection } from './MarketLabel'
import { ago } from './NowOdds'

const pct = (p: number) => `${(p * 100).toFixed(0)}%`
const signedPct = (v: number) => `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}%`
const STORE = 'nba-odds-range'
const PRESETS: [number, number][] = [
  [1.2, 1.3],
  [1.3, 1.5],
  [1.5, 2.0],
]

// Medido en lo ya jugado (20/11/2026): cuántas se dieron y qué pedía la cuota.
const HISTORY = {
  team: 'En lo ya jugado, las líneas de equipo de Betano/Bwin entre 1.30 y 1.50 se dieron el 67 % de las veces (3.590 líneas; el precio justo decía 67 %), pero la cuota pedía 72 %: apostarlas todas daba −6 %.',
  player:
    'En lo ya jugado, las líneas alternativas de jugador de Betano/Bwin entre 1.25 y 1.60 se dieron el 61 % de las veces (2.934 líneas) y la cuota pedía 68 %: apostarlas todas daba −10 %. La probabilidad "estimada" se ancla a la línea principal del jugador (acierta en promedio), pero las que con ella parecían tener ventaja perdieron igual (−5.7 % en 426): por eso nunca cuentan como elegibles.',
}

function readRange(): [number, number] {
  try {
    const v = JSON.parse(localStorage.getItem(STORE) ?? '')
    if (Array.isArray(v) && v.length === 2 && v.every((n) => typeof n === 'number' && n > 1)) return [v[0], v[1]]
  } catch {
    /* sin almacenamiento: el rango de siempre */
  }
  return [1.3, 1.5]
}

function time(iso: string): string {
  return new Date(iso).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit' })
}

function Line({ l }: { l: OddsRangeLine }) {
  const edge = l.eligible
  const started = l.status !== 'SCHEDULED' || new Date(l.kickoff_utc).getTime() <= Date.now()
  return (
    <li className={`cyber-card flex min-w-0 items-center justify-between gap-3 rounded-xl px-4 py-3 ${edge ? 'border border-sky/50' : ''}`}>
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className="truncate text-xs text-muted">
          <span className="font-mono">{time(l.kickoff_utc)}</span> · {l.home_team} <span className="text-faint">vs</span> {l.away_team}
        </span>
        {l.player && <span className="truncate text-sm font-semibold text-fg-2">{l.player}</span>}
        <span className="text-base font-bold text-fg">
          {formatSelection(l.market, l.selection, { home: l.home_team, away: l.away_team })}
        </span>
        <span className="text-xs text-muted">
          {!l.player && <>{formatMarket(l.market)} · </>}
          {l.estimated ? 'probabilidad estimada' : 'probabilidad'} <span className="font-mono font-semibold text-fg-2">{pct(l.probability)}</span> · rentable desde{' '}
          <span className="font-mono text-fg-2">{l.break_even_odds.toFixed(2)}</span>
        </span>
      </div>
      <div className="flex shrink-0 flex-col items-end gap-0.5 text-right">
        <span className="font-mono text-lg font-bold text-fg">{l.odds.toFixed(2)}</span>
        <span className="text-xs text-muted">
          {l.bookmaker}
          {l.odds_at && !started ? ` · ${ago(l.odds_at)}` : ''}
        </span>
        {l.is_win != null ? (
          <span className={`flex items-center gap-1 text-xs font-bold ${l.is_win ? 'text-win' : 'text-loss'}`}>
            <Icon name={l.is_win ? 'check' : 'x'} size={12} strokeWidth={2.4} />
            {l.is_win ? 'Se dio' : 'No se dio'}
          </span>
        ) : started ? (
          <span className="text-xs text-faint">ya empezó</span>
        ) : (
          <span className={`font-mono text-xs font-semibold ${edge ? 'text-win' : 'text-faint'}`}>
            {edge ? 'Elegible · ' : ''}Ventaja {signedPct(l.expected_value)}
            {l.estimated && l.expected_value > 0 ? ' (estimada)' : ''}
          </span>
        )}
      </div>
    </li>
  )
}

/** Picks NBA por rango de cuota: apartado aparte de los picks de siempre (que
 *  siguen saliendo igual, arriba). Lo más probable de cada partido con la
 *  cuota que el usuario quiere, con su probabilidad y la ventaja real. */
export function OddsRangePanel({ day, kind, when, refreshKey }: {
  day: string
  kind: 'team' | 'player'
  when: string
  refreshKey: number
}) {
  const [range, setRange] = useState<[number, number]>(readRange)
  const [draft, setDraft] = useState(() => range.map((n) => n.toFixed(2)))
  const [data, setData] = useState<OddsRangeResponse | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    try {
      localStorage.setItem(STORE, JSON.stringify(range))
    } catch {
      /* no se guarda: no pasa nada */
    }
    let alive = true
    getNbaByOdds(day, kind, range[0], range[1])
      .then((d) => {
        if (!alive) return
        setData(d)
        setError(false)
      })
      .catch(() => alive && setError(true))
    return () => {
      alive = false
    }
  }, [day, kind, range, refreshKey])

  const apply = (a: number, b: number) => {
    const lo = Math.min(a, b)
    const hi = Math.max(a, b)
    setRange([lo, hi])
    setDraft([lo.toFixed(2), hi.toFixed(2)])
  }
  const applyDraft = () => {
    const [a, b] = draft.map((s) => Number(s.replace(',', '.')))
    if (a > 1 && b > 1) apply(a, b)
    else setDraft(range.map((n) => n.toFixed(2)))
  }

  const lines = data?.lines ?? []
  const eligible = lines.filter((l) => l.eligible)
  const likely = lines.filter((l) => !l.eligible)
  const title = kind === 'player' ? 'Jugadores por cuota' : 'Partidos por cuota'

  return (
    <details open className="group rounded-3xl border border-ink-600 bg-ink-900">
      <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-3 px-6 py-4 [&::-webkit-details-marker]:hidden">
        <span className="flex items-center gap-2.5 text-sm font-semibold text-fg-2">
          <Icon name="chevronRight" size={18} className="text-faint transition-transform group-open:rotate-90" />
          {title} de {when}
          <span className="font-mono text-xs text-sky">
            {range[0].toFixed(2)}–{range[1].toFixed(2)}
          </span>
        </span>
        <span className={`text-xs ${eligible.length ? 'font-semibold text-sky' : 'text-faint'}`}>
          {eligible.length ? `${eligible.length} ${eligible.length === 1 ? 'elegible' : 'elegibles'}` : 'ninguna elegible'}
        </span>
      </summary>
      <section aria-label={`${title} de ${when}`} className="flex flex-col gap-3 px-4 pb-6 sm:px-6">
        <div className="flex flex-wrap items-end gap-3">
          <form
            className="flex items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              applyDraft()
            }}
          >
            {(['Desde', 'Hasta'] as const).map((label, i) => (
              <label key={label} className="flex flex-col gap-1 text-xs text-muted">
                {label}
                <input
                  type="number"
                  inputMode="decimal"
                  min={1.01}
                  max={10}
                  step={0.05}
                  value={draft[i]}
                  onChange={(e) => setDraft((d) => (i === 0 ? [e.target.value, d[1]] : [d[0], e.target.value]))}
                  onBlur={applyDraft}
                  className="h-11 w-24 rounded-xl border border-ink-600 bg-ink-850 px-3 font-mono text-base text-fg focus:border-sky focus:outline-none"
                />
              </label>
            ))}
            <button type="submit" className="h-11 rounded-xl bg-ink-700 px-4 text-sm font-semibold text-fg hover:bg-ink-600">
              Buscar
            </button>
          </form>
          <div className="flex flex-wrap gap-2" role="group" aria-label="Rangos rápidos">
            {PRESETS.map(([a, b]) => {
              const on = range[0] === a && range[1] === b
              return (
                <button
                  key={`${a}-${b}`}
                  type="button"
                  aria-pressed={on}
                  onClick={() => apply(a, b)}
                  className={`h-11 rounded-xl border px-3 font-mono text-sm ${
                    on ? 'border-sky bg-sky/10 text-sky' : 'border-ink-600 text-muted hover:text-fg'
                  }`}
                >
                  {a.toFixed(2)}–{b.toFixed(2)}
                </button>
              )
            })}
          </div>
        </div>
        {error && <p className="m-0 text-sm text-loss">No se pudo leer la lista (¿backend apagado o sin reiniciar?).</p>}
        {data && data.total === 0 && (
          <p className="m-0 text-sm text-faint">Ninguna línea de Betano/Bwin con cuota en ese rango para {when}.</p>
        )}
        {data && data.total > 0 && (
          <>
            <h3 className="m-0 text-xs font-semibold tracking-[0.12em] text-sky uppercase">Elegibles · ventaja real</h3>
            {eligible.length > 0 ? (
              <ul className="m-0 grid list-none gap-2 p-0 md:grid-cols-2 xl:grid-cols-3">
                {eligible.map((l) => (
                  <Line key={`${l.match_id}-${l.market}-${l.selection}`} l={l} />
                ))}
              </ul>
            ) : (
              <p className="m-0 rounded-xl border border-dashed border-ink-500 px-4 py-3 text-sm text-fg-2">
                Ninguna de las {data.total} líneas en {range[0].toFixed(2)}–{range[1].toFixed(2)} pasa la regla de los picks (Betano pagando
                más que el precio justo de las demás casas). Con este rango es lo normal: no apuestes estas pensando que tienen ventaja.
              </p>
            )}
            {likely.length > 0 && (
              <>
                <h3 className="m-0 mt-2 text-xs font-semibold tracking-[0.12em] text-faint uppercase">
                  Las {likely.length} más probables · sin ventaja, solo para revisar
                </h3>
                <ul className="m-0 grid list-none gap-2 p-0 md:grid-cols-2 xl:grid-cols-3">
                  {likely.map((l) => (
                    <Line key={`${l.match_id}-${l.market}-${l.selection}`} l={l} />
                  ))}
                </ul>
              </>
            )}
          </>
        )}
        <p className="m-0 text-xs text-muted">
          Elegible = misma regla de los picks: Betano/Bwin pagan más que el precio justo de las demás casas, con precio justo directo (no
          estimado). {HISTORY[kind]}
        </p>
      </section>
    </details>
  )
}
