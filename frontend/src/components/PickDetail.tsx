import { isNba } from '../format'
import type { PickOfTheDay, Scope } from '../types'
import { signedPct, stakePct } from './BetList'
import { Stats, toneOf, type Stat } from './Card'
import { Icon } from './Icon'
import { betLabel, formatMarket } from './MarketLabel'
import { NowOdds, ReferenceNote } from './NowOdds'

const pct = (v: number) => `${(v * 100).toFixed(1)}%`

function why(pick: PickOfTheDay, scope: Scope): string {
  if (pick.probable) return 'Es de lo más probable del partido según las demás casas y se paga a un precio justo. No tiene ventaja: acertar seguido no es lo mismo que ganar dinero.'
  if (scope === 'nba_players') return 'La casa paga más de lo que las demás consideran justo en esta misma línea. Está a prueba, con su contador aparte.'
  if (isNba(scope)) return 'La casa paga más que la cuota justa de Pinnacle en esta misma línea. Está a prueba, con su contador aparte.'
  if (scope === 'colombia') return 'Es la opinión del modelo propio del fútbol colombiano, que todavía no está validado. Tiene su contador aparte.'
  return 'La casa paga más de lo justo según las demás. Está a prueba: el contador dirá si la regla sirve.'
}

function Result({ pick }: { pick: PickOfTheDay }) {
  const line = 'm-0 flex flex-wrap items-center gap-x-3 gap-y-1 text-[15px]'
  if (pick.is_settled && pick.is_win !== null)
    return (
      <p className={line}>
        <span className={`flex items-center gap-1.5 font-semibold ${pick.is_win ? 'text-win' : 'text-loss'}`}>
          <Icon name={pick.is_win ? 'check' : 'x'} size={16} strokeWidth={2.4} />
          {pick.is_win ? 'Ganó' : 'Perdió'}
          {pick.profit_loss !== null && ` ${pick.profit_loss >= 0 ? '+' : '−'}${Math.abs(pick.profit_loss).toFixed(2)} u`}
        </span>
        <span className="text-muted">
          {pick.final_score && `Final ${pick.final_score}`}
          {pick.actual_stat !== null && ` · ${pick.actual_stat} ${formatMarket(pick.market).replace(/^Más\/menos de [\d.]+ |^Línea de jugador · /, '')}`}
        </span>
      </p>
    )
  if (pick.is_settled) return <p className={`${line} text-muted`}>Anulada: el jugador no jugó. La casa devuelve la apuesta y no cuenta.</p>
  if (pick.final_score) return <p className={`${line} text-muted`}>Final {pick.final_score}. Falta liquidarla: usa «Verificar resultados».</p>
  return null
}

/** El pick por dentro: qué apostar, a cuánto y por qué. */
export function PickDetail({ pick, scope }: { pick: PickOfTheDay; scope: Scope }) {
  const settled = pick.is_settled
  const stats: Stat[] = [
    { label: 'Ventaja', value: signedPct(pick.expected_value), tone: pick.expected_value > 0 ? 'text-lime' : toneOf(pick.expected_value), help: 'Lo que se ganaría en promedio por cada peso apostado si la probabilidad estimada es correcta.' },
    { label: 'Probabilidad', value: pct(pick.model_probability), note: `la cuota pide ${pct(pick.implied_probability)}` },
  ]
  if (pick.kelly_fraction) stats.push({ label: 'Apostar', value: stakePct(pick.kelly_fraction), note: 'de la banca' })
  if (settled && pick.closing_odds !== null) stats.push({ label: 'Cuota de cierre', value: pick.closing_odds.toFixed(2) })
  else if (pick.min_odds !== null) stats.push({ label: 'Vale desde', value: pick.min_odds.toFixed(2), note: 'por menos, no' })

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-start justify-between gap-5">
        <div className="flex min-w-0 flex-col gap-1">
          {pick.player && <span className="text-[15px] text-fg-2">{pick.player}</span>}
          <p className="m-0 text-2xl leading-tight font-bold tracking-tight">
            {betLabel(pick.market, pick.selection, { home: pick.home_team, away: pick.away_team })}
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-end">
          <span className="text-3xl leading-tight font-bold tabular-nums">{pick.bookmaker_odds.toFixed(2)}</span>
          {pick.bookmaker && <span className="text-sm text-muted">{pick.bookmaker}</span>}
        </div>
      </div>
      <Result pick={pick} />
      {!settled && (
        <NowOdds issued={pick.bookmaker_odds} current={pick.current_odds} at={pick.current_odds_at} gone={pick.line_gone} min={pick.min_odds} bookmaker={pick.bookmaker} />
      )}
      {pick.reference_only && !settled && <ReferenceNote bookmaker={pick.bookmaker} min={pick.min_odds} />}
      <div className="border-t border-ink-700 pt-6"><Stats items={stats} /></div>
      <p className="m-0 text-[15px] leading-relaxed text-muted">{why(pick, scope)}</p>
    </div>
  )
}
