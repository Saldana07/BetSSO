import { getSimulation } from '../api'
import { OUTCOME_LABELS, type OutcomeProbs, type Simulation } from '../types'
import { useApi } from '../useApi'
import { Status, TableScroll, td, th } from './Card'

const pct = (v: number, d = 0) => `${(v * 100).toFixed(d)}%`
const h = 'm-0 mb-4 text-base font-semibold'
const KEYS: (keyof OutcomeProbs)[] = ['HOME', 'DRAW', 'AWAY']

function OutcomeBars({ sim }: { sim: Simulation }) {
  const ci = { HOME: sim.ci_home, DRAW: sim.ci_draw, AWAY: sim.ci_away }
  return (
    <div className="flex flex-col gap-3.5">
      {KEYS.map((k) => (
        <div key={k} className="grid grid-cols-[7.5rem_1fr_6rem] items-center gap-3 text-sm">
          <span className="text-fg-2">{OUTCOME_LABELS[k]}</span>
          <div className="h-2 rounded-full bg-ink-700" aria-hidden="true">
            <div className="h-2 rounded-full bg-lime" style={{ width: pct(sim.monte_carlo[k]) }} />
          </div>
          <span className="text-right tabular-nums">
            <span className="font-semibold">{pct(sim.monte_carlo[k])}</span>
            <span className="block text-xs text-muted">{pct(ci[k][0])} a {pct(ci[k][1])}</span>
          </span>
        </div>
      ))}
    </div>
  )
}

function GoalsChart({ dist }: { dist: Record<string, number> }) {
  const entries = Object.entries(dist).map(([g, p]) => [Number(g), p] as const)
  const max = Math.max(...entries.map(([, p]) => p))
  return (
    <ul className="m-0 flex list-none gap-1 p-0">
      {entries.map(([g, p]) => (
        <li key={g} className="flex flex-1 flex-col items-center gap-1.5 text-xs text-muted">
          <span className="flex h-32 w-full flex-col items-center justify-end gap-1">
            <span className="tabular-nums">{pct(p)}</span>
            <span aria-hidden="true" className="w-full rounded-t bg-lime" style={{ height: `${(p / max) * 80}%` }} />
          </span>
          <span className="tabular-nums">{g === 7 ? '7+' : g}<span className="sr-only"> goles</span></span>
        </li>
      ))}
    </ul>
  )
}

export function SimulationTab({ matchId }: { matchId: number }) {
  const { data: sim, error, loading } = useApi(String(matchId), (s) => getSimulation(matchId, s))
  if (loading) return <Status>Simulando el partido</Status>
  if (!sim) return <Status error>{error?.message ?? 'No se pudo cargar la simulación'}</Status>

  return (
    <div className="flex flex-col gap-9">
      <p className="m-0 text-[15px] leading-relaxed text-fg-2">{sim.conclusion}</p>
      <section>
        <h3 className={h}>Resultado en {sim.n_simulations.toLocaleString('es-CO')} simulaciones</h3>
        <OutcomeBars sim={sim} />
        <p className="m-0 mt-4 text-[13px] text-muted">
          Debajo de cada porcentaje, cuánto podría moverse según el historial de los equipos ({sim.home_history} y {sim.away_history} partidos).
        </p>
      </section>
      <div className="grid gap-9 sm:grid-cols-2">
        <section>
          <h3 className={h}>Goles en el partido</h3>
          <GoalsChart dist={sim.total_goals_distribution} />
          <p className="m-0 mt-4 text-[13px] text-muted">
            Esperados {sim.expected_home_goals.toFixed(1)} a {sim.expected_away_goals.toFixed(1)}. Más de 2.5: {pct(sim.p_over_2_5)}. Ambos marcan: {pct(sim.p_btts)}.
          </p>
        </section>
        <section>
          <h3 className={h}>Marcadores más probables</h3>
          <ul className="m-0 list-none divide-y divide-ink-700 p-0 text-sm tabular-nums">
            {sim.top_scorelines.map(([score, p]) => (
              <li key={score} className="flex justify-between py-2">
                <span className="font-medium">{score}</span>
                <span className="text-muted">{pct(p, 1)}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
      <section>
        <h3 className={h}>Comparación con las casas</h3>
        <TableScroll label="Probabilidad de cada resultado">
          <table className="w-full text-sm">
            <thead>
              <tr>
                <th scope="col" className={th}>Resultado</th>
                <th scope="col" className={th}>Simulación</th>
                <th scope="col" className={th}>Clasificador</th>
                <th scope="col" className={th}>Casas</th>
              </tr>
            </thead>
            <tbody>
              {KEYS.map((k) => (
                <tr key={k} className="border-t border-ink-700">
                  <th scope="row" className={`${td} font-normal text-fg-2`}>
                    {OUTCOME_LABELS[k]}
                    {sim.value_candidates.some((c) => c.outcome === k) && <span className="ml-2 text-lime">Valor</span>}
                  </th>
                  <td className={`${td} font-semibold`}>{pct(sim.monte_carlo[k], 1)}</td>
                  <td className={td}>{pct(sim.classifier[k], 1)}</td>
                  <td className={td}>{sim.market_fair ? pct(sim.market_fair[k], 1) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableScroll>
      </section>
    </div>
  )
}
