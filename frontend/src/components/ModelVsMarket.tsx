import type { ModelVsMarket as ModelVsMarketData, ModelWeight } from '../types'
import { Card, TableScroll, td, th } from './Card'

const FAMILY_LABELS: Record<string, string> = {
  SHOTS: 'Tiros',
  SOT: 'Tiros a puerta',
  FOULS: 'Faltas',
  CARDS: 'Tarjetas',
  CORNERS: 'Córners',
  '1X2': 'Ganador (1X2)',
  GOALS_OU: 'Goles más/menos',
  BTTS: 'Ambos marcan',
  AH: 'Hándicap asiático',
  ML: 'Ganador (NBA)',
  SPREAD: 'Hándicap de puntos',
  TOTAL: 'Total de puntos',
  PROP_PTS: 'Puntos (jugador)',
  PROP_REB: 'Rebotes (jugador)',
  PROP_AST: 'Asistencias (jugador)',
  PROP_FG3M: 'Triples (jugador)',
  PROP_PR: 'Puntos + rebotes',
  PROP_PA: 'Puntos + asistencias',
  PROP_RA: 'Rebotes + asistencias',
  PROP_PRA: 'Puntos + rebotes + asistencias',
}

const VERDICTS: Record<string, { label: string; cls: string }> = {
  MODELO: { label: 'El modelo acierta más', cls: 'text-win' },
  CASA: { label: 'La casa acierta más', cls: 'text-loss' },
  EMPATE: { label: 'Sin diferencia clara', cls: 'text-fg-2' },
  POCA_MUESTRA: { label: 'Poca muestra', cls: 'text-muted' },
}

// Primero lo que ya tiene veredicto: es lo que decide qué mercados siguen.
const ORDER: Record<string, number> = { CASA: 0, MODELO: 1, EMPATE: 2, POCA_MUESTRA: 3 }

const dec = (v: number, d = 2) => v.toFixed(d).replace('.', ',')

/** Con qué peso entra el modelo en los picks: p = casa + peso · (modelo − casa). */
function weightText(w: ModelWeight): string {
  if (w.model_only) return 'Los picks de Colombia son el modelo tal cual, sin mezclar con la casa: es la sección de prueba.'
  return `Peso del modelo: ${dec(w.value)} (0 es solo la casa, 1 es solo el modelo)${w.borrowed ? ', tomado de Europa por falta de partidos propios.' : `, medido con ${w.n_matches} partidos.`}`
}

/** ¿El modelo sabe algo que la casa no sabe? Se mide sobre TODOS los mercados
 *  evaluados y liquidados, no solo los picks. Solo hay veredicto con 30+
 *  partidos y una diferencia de al menos 2 errores estándar. */
export function ModelVsMarket({ data }: { data: ModelVsMarketData }) {
  if (data.settled === 0) return null
  const families = data.families.toSorted((a, b) => (ORDER[a.verdict] ?? 9) - (ORDER[b.verdict] ?? 9) || b.n_matches - a.n_matches)
  return (
    <Card
      title="Modelo contra la casa"
      aside={`${data.settled.toLocaleString('es-CO')} mercados medidos`}
      note={`Quién se equivoca menos al dar probabilidades. Hay veredicto con 30 partidos y una diferencia clara. ${data.model_weight ? weightText(data.model_weight) : ''}`}
    >
      <TableScroll label="Error del modelo y de la casa por mercado">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th scope="col" className={th}>Mercado</th>
              <th scope="col" className={th}>Partidos</th>
              <th scope="col" className={th}>Error modelo</th>
              <th scope="col" className={th}>Error casa</th>
              <th scope="col" className={th}>Veredicto</th>
            </tr>
          </thead>
          <tbody>
            {families.map((f) => {
              const v = VERDICTS[f.verdict] ?? VERDICTS.POCA_MUESTRA
              return (
                <tr key={f.family} className="border-t border-ink-700">
                  <th scope="row" className={`${td} font-normal text-fg-2`}>{FAMILY_LABELS[f.family] ?? f.family}</th>
                  <td className={td}>{f.n_matches}</td>
                  <td className={td}>{dec(f.brier_model, 3)}</td>
                  <td className={td}>{dec(f.brier_market, 3)}</td>
                  <td className={`${td} whitespace-nowrap ${v.cls}`}>{v.label}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </TableScroll>
    </Card>
  )
}
