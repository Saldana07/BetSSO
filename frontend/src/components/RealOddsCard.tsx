import { useEffect, useState } from 'react'
import { getRealOddsCheck } from '../api'
import type { FamilyCheck, RealOddsCheck } from '../types'

const FAMILY: Record<string, string> = {
  SHOTS_OU: 'Tiros', SOT_OU: 'Tiros a puerta', FOULS_OU: 'Faltas', CARDS_OU: 'Tarjetas', CORNERS_OU: 'Córners',
  OU: 'Goles (más/menos)', '1X2': 'Ganador (1X2)', DOUBLE_CHANCE: 'Doble oportunidad', BTTS: 'Ambos marcan',
  AH: 'Hándicap asiático', TEAM_OU_HOME: 'Goles del local', TEAM_OU_AWAY: 'Goles del visitante',
}

const VERDICT: Record<FamilyCheck['verdict'], { label: string; cls: string }> = {
  SIN_MUESTRA: { label: 'Falta muestra', cls: 'border-ink-500 text-muted' },
  SIN_CERTEZA: { label: 'Sin certeza', cls: 'border-ink-500 text-fg-2' },
  A_FAVOR: { label: 'Le gana a la casa', cls: 'border-win/40 text-win' },
  EN_CONTRA: { label: 'La casa gana', cls: 'border-loss-line text-loss' },
}

const signed = (v: number | null, d = 1) => (v == null ? '—' : `${v > 0 ? '+' : ''}${(v * 100).toFixed(d)}%`)
const pct = (v: number | null) => (v == null ? '—' : `${(v * 100).toFixed(0)}%`)
const tone = (v: number | null) => (v == null ? 'text-faint' : v > 0 ? 'text-win' : 'text-loss')

/** Prueba con cuotas reales: por familia de mercado y CLV de los picks emitidos. */
export function RealOddsCard({ scope, refreshKey }: { scope: 'europa' | 'colombia'; refreshKey: number }) {
  const [data, setData] = useState<RealOddsCheck | null>(null)

  useEffect(() => {
    let alive = true
    getRealOddsCheck(scope)
      .then((d) => alive && setData(d))
      .catch(() => alive && setData(null))
    return () => {
      alive = false
    }
  }, [scope, refreshKey])

  if (!data) return null
  const p = data.picks
  return (
    <section aria-label="Prueba con cuotas reales" className="flex flex-col gap-4 rounded-3xl border border-ink-600 bg-ink-850 p-5">
      <div className="flex flex-col gap-1">
        <h3 className="m-0 text-xs font-semibold tracking-[0.12em] text-faint uppercase">Prueba con cuotas reales y CLV</h3>
        <p className="m-0 text-sm leading-relaxed text-muted">
          Lo que de verdad pasó cuando el modelo veía valor, con las cuotas que ofrecían las casas. El <strong className="text-fg-2">CLV</strong>{' '}
          compara el precio tomado con el precio justo del cierre (las casas sin margen justo antes del partido): positivo de forma
          sostenida es la mejor señal de que se le gana a la casa; negativo, de que el mercado sabía más. Una familia valida con cuotas
          reales desde {data.min_for_validation} apuestas, y se bloquea si con {data.min_for_verdict} o más sale claramente en contra.
        </p>
      </div>

      {p.n > 0 && (
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded-xl border border-ink-600 bg-ink-900 px-4 py-3">
            <span className="text-xs text-muted">Picks emitidos y jugados</span>
            <span className="block font-mono text-xl font-bold text-fg">{p.n}</span>
          </div>
          <div className="rounded-xl border border-ink-600 bg-ink-900 px-4 py-3">
            <span className="text-xs text-muted">Resultado por pick</span>
            <span className={`block font-mono text-xl font-bold ${tone(p.roi)}`}>{signed(p.roi)}</span>
            <span className="text-xs text-faint">{p.roi_t != null && Math.abs(p.roi_t) < 2 ? 'todavía puede ser suerte' : ''}</span>
          </div>
          <div className="rounded-xl border border-ink-600 bg-ink-900 px-4 py-3">
            <span className="text-xs text-muted">CLV contra el cierre justo ({p.n_fair})</span>
            <span className={`block font-mono text-xl font-bold ${tone(p.clv_fair)}`}>{signed(p.clv_fair)}</span>
            <span className="text-xs text-faint">misma casa: {signed(p.clv_same)} ({p.n_same})</span>
          </div>
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-faint uppercase">
              <th className="pb-2 font-medium">Familia</th>
              <th className="pb-2 pl-3 text-right font-medium">Apuestas</th>
              <th className="pb-2 pl-3 text-right font-medium">Acertó / exigía</th>
              <th className="pb-2 pl-3 text-right font-medium">Resultado</th>
              <th className="pb-2 pl-3 text-right font-medium">CLV</th>
              <th className="pb-2 pl-3 font-medium">Veredicto</th>
            </tr>
          </thead>
          <tbody>
            {data.families.map((f) => (
              <tr key={f.family} className="border-t border-ink-700">
                <td className="py-2.5 pr-3 text-fg-2">{FAMILY[f.family] ?? f.family}</td>
                <td className="py-2.5 pl-3 text-right font-mono">{f.n}</td>
                <td className="py-2.5 pl-3 text-right font-mono">
                  {pct(f.accuracy)} / {pct(f.implied)}
                </td>
                <td className={`py-2.5 pl-3 text-right font-mono ${tone(f.roi)}`}>{signed(f.roi)}</td>
                <td className={`py-2.5 pl-3 text-right font-mono ${tone(f.clv)}`}>
                  {signed(f.clv)} <span className="text-xs text-faint">({f.n_clv})</span>
                </td>
                <td className="py-2.5 pl-3">
                  <span className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-semibold ${VERDICT[f.verdict].cls}`}>
                    {VERDICT[f.verdict].label}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
