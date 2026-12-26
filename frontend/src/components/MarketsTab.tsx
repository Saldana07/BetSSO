import { useState } from 'react'
import { ApiError, getMatchMarkets } from '../api'
import { isNba } from '../format'
import type { MarketRow, Scope, Validation } from '../types'
import { useApi } from '../useApi'
import { signedPct } from './BetList'
import { Help, Status, TableScroll, td, th } from './Card'
import { betLabel } from './MarketLabel'

const pct = (v: number) => `${(v * 100).toFixed(1)}%`
/** Por debajo de esto no hay nada favorable, y hay que decirlo. */
const MIN_EV = 0.02

const VALIDATION: Record<Validation, { label: string; cls: string }> = {
  VALIDADO: { label: 'Validado', cls: 'text-win' },
  SIN_VALIDAR: { label: 'Sin validar', cls: 'text-muted' },
  SIN_VENTAJA: { label: 'La casa gana', cls: 'text-loss' },
}

function Ev({ row }: { row: MarketRow }) {
  const v = row.expected_value
  return (
    <span className={row.ev_suspicious ? 'text-warn' : v > 0 ? 'font-semibold text-lime' : 'text-muted'}>
      {signedPct(v)}
      {row.ev_suspicious && <span className="block text-xs">poco creíble</span>}
    </span>
  )
}

export function MarketsTab({ matchId, scope = 'europa' }: { matchId: number; scope?: Scope }) {
  const { data, error, loading } = useApi(`${scope}:${matchId}`, (s) => getMatchMarkets(matchId, scope, s))
  const [onlyRange, setOnlyRange] = useState(true)
  if (loading) return <Status>Cargando mercados. La primera vez del día puede tardar medio minuto.</Status>
  // 404 = todavía no hay líneas: no es un fallo.
  if (!data) return <Status error={!(error instanceof ApiError && error.status === 404)}>{error?.message ?? 'No se pudieron cargar los mercados'}</Status>

  // NBA: la probabilidad es el precio justo de las casas (sin margen), no la
  // opinión del modelo, que medido contra los cierres se equivoca más que ellas.
  const nba = isNba(scope)
  const teams = { home: data.home_team, away: data.away_team }
  const name = (r: MarketRow) => betLabel(r.market, r.selection, teams, r.player)
  const rows = onlyRange ? data.rows.filter((r) => r.in_odds_range) : data.rows
  const best = rows[0] && rows[0].expected_value >= MIN_EV && !rows[0].ev_suspicious ? rows[0] : undefined

  return (
    <div className="flex flex-col gap-5">
      {rows.length > 0 && (
        <div className="flex flex-col gap-1">
          <p className="m-0 text-lg leading-snug font-semibold">
            {best ? `${name(best)}, a ${best.odds.toFixed(2)} en ${best.bookmaker}` : 'Nada con ventaja en este partido'}
          </p>
          <p className="m-0 text-sm leading-relaxed text-muted">
            {!nba && best
              ? `Según el modelo, lo más favorable: ${signedPct(best.expected_value)}. Es su opinión; los picks salen del precio de las demás casas.`
              : !best
              ? `Lo mejor sería ${signedPct(rows[0].expected_value)}: ninguna cuota paga lo suficiente.`
              : best.validation === 'VALIDADO'
                ? `Es lo más favorable: ${signedPct(best.expected_value)} de ventaja.`
                : `Es lo más favorable (${signedPct(best.expected_value)}), pero sin validar: tómalo como información, no como recomendación.`}
          </p>
        </div>
      )}
      <label className="flex min-h-11 items-center gap-2.5 self-start text-sm text-fg-2">
        <input type="checkbox" checked={onlyRange} onChange={(e) => setOnlyRange(e.target.checked)} className="size-4.5" />
        Solo cuotas de 1.50 a 2.00
      </label>

      {rows.length === 0 ? (
        <Status>{data.rows.length ? 'Ningún mercado en ese rango de cuota' : 'Este partido no tiene cuotas todavía'}</Status>
      ) : (
        <TableScroll label="Mercados del partido">
          <table className="w-full text-sm">
            <thead>
              <tr>
                <th scope="col" className={th}>Apuesta</th>
                <th scope="col" className={th}>Cuota</th>
                <th scope="col" className={th}>{nba ? 'Precio justo' : 'Modelo'}</th>
                {nba && <th scope="col" className={th}>Modelo</th>}
                <th scope="col" className={th}>La cuota pide</th>
                <th scope="col" className={th}>
                  <span className="inline-flex items-center gap-1">
                    Ventaja
                    <Help
                      label="Ventaja"
                      text={nba
                        ? 'Cuánto paga tu casa por encima del precio justo, que es la probabilidad de las casas sin su margen. La columna Modelo es solo una opinión sin validar.'
                        : 'La diferencia entre lo que dice el modelo y lo que pide la cuota. No es la ventaja de los picks, que se mide contra el precio de las demás casas. Solo vale si el mercado está validado: donde la casa gana, una ventaja alta casi siempre es un error del modelo.'}
                    />
                  </span>
                </th>
                {!nba && <th scope="col" className={th}>Historial</th>}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={`${r.market}-${r.selection}`} className="border-t border-ink-700">
                  <th scope="row" className={`${td} min-w-40 font-medium`}>
                    {name(r)}
                    {r.is_pick && <span className="ml-2 text-lime">Pick</span>}
                  </th>
                  <td className={td}>
                    <span className="block font-semibold">{r.odds.toFixed(2)}</span>
                    <span className="text-xs text-muted">{r.bookmaker}</span>
                  </td>
                  <td className={td}>{pct(r.model_probability)}</td>
                  {nba && <td className={`${td} text-muted`}>{r.model_only_probability != null ? pct(r.model_only_probability) : '—'}</td>}
                  <td className={`${td} text-muted`}>{pct(r.implied_probability)}</td>
                  <td className={td}><Ev row={r} /></td>
                  {!nba && <td className={`${td} whitespace-nowrap ${VALIDATION[r.validation].cls}`}>{VALIDATION[r.validation].label}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </TableScroll>
      )}
    </div>
  )
}
