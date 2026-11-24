import { useEffect, useState } from 'react'
import { getPriceTrial } from '../api'
import type { PriceTrialLine, PriceTrialResponse } from '../types'
import { Icon } from './Icon'
import { formatMarket, formatSelection } from './MarketLabel'

const signedPct = (v: number) => `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}%`
const tone = (v: number | null) => (v == null ? 'text-faint' : v > 0 ? 'text-win' : 'text-loss')

function time(iso: string): string {
  return new Date(iso).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit' })
}

function Line({ l }: { l: PriceTrialLine }) {
  return (
    <li className="cyber-card flex min-w-0 items-center justify-between gap-3 rounded-xl border border-warn/40 px-4 py-3">
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className="truncate text-xs text-muted">
          <span className="font-mono">{time(l.kickoff_utc)}</span> · {l.league}
        </span>
        <span className="text-sm font-semibold text-fg-2">
          {l.home_team} <span className="text-faint">vs</span> {l.away_team}
        </span>
        <span className="text-base font-bold text-fg">
          {formatSelection(l.market, l.selection, { home: l.home_team, away: l.away_team })}
        </span>
        <span className="text-xs text-muted">
          {formatMarket(l.market)} · apuesta <span className="font-mono font-semibold text-fg-2">{(l.stake * 100).toFixed(1)} %</span> de la
          banca · solo si paga <span className="font-mono font-semibold text-fg-2">{l.min_odds.toFixed(2)}</span> o más
        </span>
      </div>
      <div className="flex shrink-0 flex-col items-end gap-0.5 text-right">
        <span className="font-mono text-lg font-bold text-fg">{l.odds.toFixed(2)}</span>
        <span className="text-xs text-muted">{l.bookmaker}</span>
        {l.is_win != null ? (
          <span className={`flex items-center gap-1 text-xs font-bold ${l.is_win ? 'text-win' : 'text-loss'}`}>
            <Icon name={l.is_win ? 'check' : 'x'} size={12} strokeWidth={2.4} />
            {l.is_win ? 'Se dio' : 'No se dio'}
          </span>
        ) : new Date(l.kickoff_utc).getTime() <= Date.now() ? (
          <span className="text-xs text-faint">ya empezó</span>
        ) : (
          <span className="font-mono text-xs font-semibold text-warn">Precio {signedPct(l.expected_value)}</span>
        )}
      </div>
    </li>
  )
}

const STATUS: Record<PriceTrialResponse['status'], string> = {
  A_PRUEBA: 'a prueba',
  DETENIDA: 'detenida: la casa va ganando',
  COMPLETA: 'prueba completa',
}

/** Europa: tarjetas donde Betano/Bwin pagan más de lo justo según las demás
 *  casas. A prueba: apuesta chica y contador aparte del de los picks. */
export function PriceTrial({ day, when, refreshKey }: { day: string; when: string; refreshKey: number }) {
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
  const c = data.counter
  return (
    <section aria-label="Tarjetas a prueba" className="flex flex-col gap-3 rounded-3xl border border-warn/40 bg-ink-900 p-5 sm:p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="m-0 text-base font-bold text-fg">
          Tarjetas por precio <span className="text-sm font-semibold text-warn">· {STATUS[data.status]}</span>
        </h2>
        <span className="font-mono text-xs text-muted">
          {data.measured}/{data.goal} medidas
        </span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-ink-700" aria-hidden="true">
        <div className="h-full bg-warn" style={{ width: `${Math.min(100, (data.measured / data.goal) * 100)}%` }} />
      </div>

      {data.lines.length > 0 ? (
        <ul className="m-0 grid list-none gap-2 p-0 md:grid-cols-2">
          {data.lines.map((l) => (
            <Line key={`${l.match_id}-${l.market}-${l.selection}`} l={l} />
          ))}
        </ul>
      ) : (
        <p className="m-0 text-sm text-fg-2">
          Ninguna línea de tarjetas paga más de lo justo para {when}. Es lo normal: salen unas pocas por semana.
        </p>
      )}

      <p className="m-0 text-sm text-muted">
        {c.n > 0 ? (
          <>
            Jugadas: <span className="font-mono text-fg-2">{c.n}</span> · ganadas <span className="font-mono text-fg-2">{c.won}</span> ·
            resultado <span className={`font-mono ${tone(c.roi)}`}>{c.roi == null ? '—' : signedPct(c.roi)}</span> · contra el cierre{' '}
            <span className={`font-mono ${tone(c.clv)}`}>{c.clv == null ? '—' : signedPct(c.clv)}</span>
          </>
        ) : (
          'Contador propio: todavía sin jugar ninguna.'
        )}
        {(data.following_today > 0 || data.followed_settled > 0) && (
          <>
            {' '}
            En seguimiento sin apostar (córners y otros): {data.following_today} para {when}, {data.followed_settled} ya medidas.
          </>
        )}
      </p>
      <p className="m-0 text-xs text-muted">
        No está demostrado que gane: apuesta como mucho el {(data.max_stake * 100).toFixed(1)} % de la banca en cada una. No suman al contador
        de picks. Antes de apostar, mira en Betano cómo cuenta las tarjetas: aquí una amarilla vale 1 y una roja vale 2; si Betano las cuenta
        distinto, el resultado puede no coincidir.
      </p>
    </section>
  )
}
