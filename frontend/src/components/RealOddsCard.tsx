import { getRealOddsCheck } from '../api'
import type { FamilyCheck } from '../types'
import { useApi } from '../useApi'
import { Card, Stats, TableScroll, td, th, toneOf } from './Card'

const FAMILY: Record<string, string> = {
  SHOTS_OU: 'Tiros', SOT_OU: 'Tiros a puerta', FOULS_OU: 'Faltas', CARDS_OU: 'Tarjetas', CORNERS_OU: 'Córners',
  OU: 'Goles (más/menos)', '1X2': 'Ganador (1X2)', DOUBLE_CHANCE: 'Doble oportunidad', BTTS: 'Ambos marcan',
  AH: 'Hándicap asiático', TEAM_OU_HOME: 'Goles del local', TEAM_OU_AWAY: 'Goles del visitante',
}

const VERDICT: Record<FamilyCheck['verdict'], { label: string; cls: string }> = {
  SIN_MUESTRA: { label: 'Falta muestra', cls: 'text-muted' },
  SIN_CERTEZA: { label: 'Sin certeza', cls: 'text-fg-2' },
  A_FAVOR: { label: 'Le gana a la casa', cls: 'text-win' },
  EN_CONTRA: { label: 'La casa gana', cls: 'text-loss' },
}

const signed = (v: number | null, d = 1) => (v == null ? '—' : `${v > 0 ? '+' : ''}${(v * 100).toFixed(d)}%`)
const pct = (v: number | null) => (v == null ? '—' : `${(v * 100).toFixed(0)}%`)

/** Prueba con cuotas reales: por familia de mercado y CLV de los picks emitidos. */
export function RealOddsCard({ scope, refreshKey }: { scope: 'europa' | 'colombia'; refreshKey: number }) {
  const { data } = useApi(scope, (s) => getRealOddsCheck(scope, s), refreshKey)
  if (!data) return null
  const p = data.picks
  return (
    <Card title="Prueba con cuotas reales" note={`Qué pasó cuando el modelo veía valor, con las cuotas que daban las casas. Hay veredicto desde ${data.min_for_verdict} apuestas.`}>
      {p.n > 0 && (
        <Stats
          items={[
            { label: 'Picks jugados', value: p.n },
            { label: 'Resultado por pick', value: signed(p.roi), tone: toneOf(p.roi), note: p.roi_t != null && Math.abs(p.roi_t) < 2 ? 'todavía puede ser suerte' : undefined },
            { label: 'Contra el cierre justo', value: signed(p.clv_fair), tone: toneOf(p.clv_fair), note: `en ${p.n_fair} picks`, help: 'Compara la cuota tomada con el precio justo del cierre: las casas sin su margen, justo antes del partido. Negativo quiere decir que el mercado sabía más.' },
          ]}
        />
      )}
      <TableScroll label="Resultado por tipo de mercado">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th scope="col" className={th}>Mercado</th>
              <th scope="col" className={th}>Apuestas</th>
              <th scope="col" className={th}>Acertó</th>
              <th scope="col" className={th}>Pedía la cuota</th>
              <th scope="col" className={th}>Resultado</th>
              <th scope="col" className={th}>Cierre</th>
              <th scope="col" className={th}>Veredicto</th>
            </tr>
          </thead>
          <tbody>
            {data.families.map((f) => (
              <tr key={f.family} className="border-t border-ink-700">
                <th scope="row" className={`${td} font-normal text-fg-2`}>{FAMILY[f.family] ?? f.family}</th>
                <td className={td}>{f.n}</td>
                <td className={td}>{pct(f.accuracy)}</td>
                <td className={td}>{pct(f.implied)}</td>
                <td className={`${td} ${toneOf(f.roi)}`}>{signed(f.roi)}</td>
                <td className={`${td} ${toneOf(f.clv)}`}>{signed(f.clv)}</td>
                <td className={`${td} whitespace-nowrap ${VERDICT[f.verdict].cls}`}>{VERDICT[f.verdict].label}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableScroll>
    </Card>
  )
}
