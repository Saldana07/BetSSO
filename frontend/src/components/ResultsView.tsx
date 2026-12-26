import { useState } from 'react'
import { getColombiaStatus, getModelVsMarket, getNbaStatus, getPerformance } from '../api'
import { isNba } from '../format'
import { MIN_PICKS_FOR_SIGNIFICANCE, type Performance, type PriceTrialResponse, type Scope } from '../types'
import { useApi } from '../useApi'
import { Empty, Loading } from './BetList'
import { Card, Note, Stats, toneOf } from './Card'
import { ModelLinesCard } from './ModelLinesCard'
import { ModelVsMarket } from './ModelVsMarket'
import { PriceTrial } from './PriceTrial'
import { RealOddsCard } from './RealOddsCard'
import { ColombiaCard, NbaDataCard, NbaPropsValidationCard, NbaValidationCard } from './Sections'

const signed = (v: number, digits: number, unit = '') => `${v >= 0 ? '+' : '−'}${Math.abs(v).toFixed(digits)}${unit}`

/** Cómo van de verdad los picks ya jugados (no el backtest). */
function Record({ p }: { p: Performance }) {
  const rec = (p.recommended_settled ?? 0) > 0
  const n = rec ? p.recommended_settled! : p.settled_picks
  const won = rec ? p.recommended_wins! : p.wins
  const rate = rec ? p.recommended_hit_rate : p.hit_rate
  const units = rec ? (p.recommended_profit_loss ?? 0) : p.profit_loss_units
  const yieldPct = rec ? p.recommended_yield_pct : p.yield_pct
  return (
    <Card title="Picks ya jugados" aside={p.pending_picks > 0 ? `${p.pending_picks} por jugar` : undefined}>
      <Stats
        items={[
          { label: 'Acierto', value: rate != null ? `${(rate * 100).toFixed(0)}%` : '—', note: `${won} de ${n}` },
          { label: 'Ganancia', value: signed(units, 2, ' u'), tone: toneOf(units), note: yieldPct != null ? `${signed(yieldPct, 1, '%')} de lo apostado` : undefined, help: 'En unidades: 1 u es una apuesta. Se cuenta como si todas fueran del mismo tamaño.' },
          {
            label: 'Contra el cierre',
            value: p.avg_clv_pct === null ? '—' : signed(p.avg_clv_pct, 1, '%'),
            tone: toneOf(p.avg_clv_pct),
            note: p.clv_picks > 0 ? `en ${p.clv_picks} ${p.clv_picks === 1 ? 'pick' : 'picks'}` : 'sin cuotas de cierre aún',
            help: 'Cuánto mejor fue la cuota tomada que la última antes del partido, en la misma casa. Si se mantiene positivo, es la mejor señal de que hay ventaja real.',
          },
        ]}
      />
      {n < MIN_PICKS_FOR_SIGNIFICANCE && <Note>Son pocos picks: hasta {MIN_PICKS_FOR_SIGNIFICANCE}, estos porcentajes pueden ser suerte.</Note>}
    </Card>
  )
}

function ModelTests({ scope, refreshKey }: { scope: Scope; refreshKey: number }) {
  const versus = useApi(scope, (s) => getModelVsMarket(scope, s), refreshKey)
  const colombia = useApi(scope, (s) => (scope === 'colombia' ? getColombiaStatus(s) : Promise.resolve(null)), refreshKey)
  const nba = useApi(scope, (s) => (isNba(scope) ? getNbaStatus(s) : Promise.resolve(null)), refreshKey)
  if (versus.loading) return <Loading rows={2} />
  return (
    <div className="flex flex-col gap-5">
      {versus.data && <ModelVsMarket data={versus.data} />}
      <ModelLinesCard scope={scope} refreshKey={refreshKey} />
      {(scope === 'europa' || scope === 'colombia') && <RealOddsCard scope={scope} refreshKey={refreshKey} />}
      {scope === 'colombia' && <ColombiaCard status={colombia.data} />}
      {scope === 'nba' && nba.data && <NbaValidationCard v={nba.data.validation} />}
      {scope === 'nba_players' && nba.data && <NbaPropsValidationCard v={nba.data.props_validation} />}
      {isNba(scope) && <NbaDataCard status={nba.data} players={scope === 'nba_players'} />}
    </div>
  )
}

export function ResultsView({ scope, trial, refreshKey }: { scope: Scope; trial: PriceTrialResponse | null; refreshKey: number }) {
  const perf = useApi(scope, (s) => getPerformance(scope, s), refreshKey)
  const [tests, setTests] = useState(false)
  const p = perf.data
  return (
    <div className="flex flex-col gap-5">
      {perf.loading ? <Loading rows={2} /> : p && p.settled_picks > 0 ? (
        <Record p={p} />
      ) : (
        <Empty title="Todavía no hay picks jugados" body={p?.pending_picks ? `Hay ${p.pending_picks} pendientes de resultado.` : undefined} />
      )}
      {trial && <PriceTrial data={trial} />}
      <details onToggle={(e) => { if (e.currentTarget.open) setTests(true) }}>
        <summary className="disclosure">Pruebas del modelo</summary>
        <div className="pt-3">{tests && <ModelTests scope={scope} refreshKey={refreshKey} />}</div>
      </details>
    </div>
  )
}
