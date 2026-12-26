import type { ColombiaStatus, NbaPropsValidation, NbaStatus, NbaValidation } from '../types'
import { Card, Stats, toneOf } from './Card'

const n = (x: number) => x.toLocaleString('es-CO')

function pct(x: number | null | undefined): string {
  return x === null || x === undefined ? '—' : `${x >= 0 ? '+' : '−'}${Math.abs(x * 100).toFixed(1)}%`
}

/** Apartado colombiano: qué historial tiene su modelo propio. */
export function ColombiaCard({ status }: { status: ColombiaStatus | null }) {
  if (!status) return null
  return (
    <Card title="Datos de Colombia" note="Primera A y B. El modelo se entrena solo con partidos colombianos y todavía no está validado.">
      <Stats
        items={[
          { label: 'Partidos', value: n(status.matches) },
          { label: 'Con estadísticas', value: n(status.matches_with_stats) },
          { label: 'Equipos listos', value: `${status.teams_ready} de ${status.teams_total}`, note: 'con 10 partidos o más' },
        ]}
      />
      {status.import_requests_left > 0 && (
        <p className="m-0 text-sm text-muted">Faltan unas {status.import_requests_left} consultas para completar 2022-2026, con «Completar datos».</p>
      )}
    </Card>
  )
}

/** La prueba del modelo de equipos contra las líneas de cierre reales. */
export function NbaValidationCard({ v }: { v: NbaValidation | null }) {
  if (!v) return <Card title="Prueba contra la casa" note="Falta entrenar el modelo: «Actualizar NBA» lo hace la primera vez.">{null}</Card>
  const adds = v.weights_live.margin > 0 || v.weights_live.total > 0
  const { modelo_solo: close } = v.betting.close
  const { modelo_solo: open } = v.betting.open
  return (
    <Card
      title="Prueba contra la casa"
      aside={adds ? 'El modelo aporta algo' : 'El modelo no le gana a la casa'}
      note={`${n(v.n_fit + v.n_test)} partidos de ${v.fit_seasons[0]} a ${v.test_seasons[v.test_seasons.length - 1]} contra las líneas de cierre. ${adds ? 'Los picks combinan la línea con lo que el modelo sabe de más.' : 'Por eso un pick solo sale cuando Betano o Bwin pagan más que la cuota justa de Pinnacle.'}`}
    >
      <Stats
        items={[
          { label: 'Error en el margen', value: v.margin.mae_model.toFixed(2), note: `la casa, ${v.margin.mae_market.toFixed(2)}` },
          { label: 'Error en el total', value: v.total.mae_model.toFixed(2), note: `la casa, ${v.total.mae_market.toFixed(2)}` },
          { label: 'Apostando al cierre', value: pct(close?.roi), tone: toneOf(close?.roi), note: `${n(close?.bets ?? 0)} apuestas` },
          { label: 'Apostando a la apertura', value: pct(open?.roi), tone: toneOf(open?.roi), note: 'misma prueba' },
        ]}
      />
    </Card>
  )
}

/** De dónde salen los datos de la NBA. */
export function NbaDataCard({ status, players = false }: { status: NbaStatus | null; players?: boolean }) {
  if (!status) return null
  return (
    <Card title="Datos de la NBA" note="Partidos y jugadores de nba.com, líneas de cierre y lesiones de ESPN, y cuotas de Betano, Bwin y Pinnacle.">
      <Stats
        items={
          players
            ? [
                { label: 'Líneas de jugadores', value: n(status.props_coverage?.lines ?? 0) },
                { label: 'Partidos con líneas', value: n(status.props_coverage?.games ?? 0) },
              ]
            : [
                { label: 'Partidos', value: n(status.games) },
                { label: 'Con línea de cierre', value: n(status.games_with_closing_odds) },
              ]
        }
      />
    </Card>
  )
}

const PROP_STAT_LABELS: Record<string, string> = { PTS: 'Puntos', REB: 'Rebotes', AST: 'Asistencias', FG3M: 'Triples', PRA: 'Pts + reb + ast' }

/** Validación del modelo de jugadores: contra resultados y contra las líneas
 *  reales de cierre de DraftKings. */
export function NbaPropsValidationCard({ v }: { v: NbaPropsValidation | null }) {
  if (!v) return <Card title="Prueba del modelo de jugadores" note="Falta entrenarlo: «Actualizar NBA» lo hace la primera vez.">{null}</Card>
  const close = v.market?.CLOSE
  const all = close?.by_stat?.TODAS
  const bet = close?.betting_model
  const beats = v.w_live > 0
  const outcomes = Object.entries(v.outcomes ?? {}).filter(([k]) => k in PROP_STAT_LABELS)
  return (
    <Card
      title="Prueba del modelo de jugadores"
      aside={all ? (beats ? 'El modelo aporta algo' : 'El modelo no le gana a la casa') : undefined}
      note={`${close?.n ? `${n(close.n)} líneas de cierre de DraftKings en ${close.games} partidos. ` : ''}${beats ? 'Los picks combinan la línea con lo que el modelo sabe de más.' : 'Por eso un pick solo sale cuando Betano o Bwin pagan más de lo que las demás casas consideran justo.'}`}
    >
      {all && (
        <Stats
          items={[
            { label: 'Error del modelo', value: all.brier_model.toFixed(4) },
            { label: 'Error de la casa', value: all.brier_market.toFixed(4), note: 'menos es mejor' },
            { label: 'Apostando con el modelo', value: pct(bet?.roi), tone: toneOf(bet?.roi), note: `${n(bet?.bets ?? 0)} apuestas` },
          ]}
        />
      )}
      {outcomes.length > 0 && (
        <div className="flex flex-col gap-4 border-t border-ink-700 pt-5">
          <h3 className="m-0 text-sm font-medium text-fg-2">Error medio de la proyección</h3>
          <Stats
            items={outcomes.map(([stat, r]) => ({ label: PROP_STAT_LABELS[stat], value: r.mae_model.toFixed(2), note: `promedio de 10: ${r.mae_last10.toFixed(2)}` }))}
          />
        </div>
      )}
    </Card>
  )
}
