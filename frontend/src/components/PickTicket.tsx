import { kickoffLabel } from '../format'
import type { PickOfTheDay, Scope } from '../types'
import { ConfidenceBadge } from './ConfidenceBadge'
import { Icon } from './Icon'
import { formatMarket, formatSelection } from './MarketLabel'
import { NowOdds, ReferenceNote } from './NowOdds'

const pct = (v: number) => `${(v * 100).toFixed(1)}%`

function statName(market: string): string {
  return formatMarket(market).replace(/^Más\/menos de [\d.]+ /, '')
}

function Badge({ pick, scope }: { pick: PickOfTheDay; scope: Scope }) {
  if (scope !== 'europa' || pick.trial) {
    return (
      <span className="rounded-full border border-warn-line px-2.5 py-1 text-[11px] font-semibold tracking-[0.08em] text-warn uppercase">
        {pick.trial ? 'A prueba' : 'Experimental'}
      </span>
    )
  }
  return <ConfidenceBadge level={pick.confidence_label} />
}

function Result({ pick }: { pick: PickOfTheDay }) {
  if (pick.is_settled && pick.is_win !== null) {
    const won = pick.is_win
    return (
      <div
        className={`flex flex-wrap items-center gap-x-4 gap-y-1 rounded-2xl border px-4 py-3 text-sm font-medium ${
          won ? 'border-win/30 bg-win/10 text-win' : 'border-loss-line bg-loss/10 text-loss'
        }`}
      >
        <span className="flex items-center gap-2">
          <Icon name={won ? 'check' : 'x'} size={16} strokeWidth={2.4} />
          {won ? 'Acertó' : 'Falló'}
        </span>
        {pick.profit_loss !== null && (
          <span className="font-mono">
            {pick.profit_loss >= 0 ? '+' : ''}
            {pick.profit_loss.toFixed(2)} u
          </span>
        )}
        {pick.final_score && <span>Final {pick.final_score}</span>}
        {pick.actual_stat !== null && (
          <span>
            {pick.actual_stat} {statName(pick.market)}
          </span>
        )}
        {pick.closing_odds !== null && <span className="font-normal opacity-80">cierre {pick.closing_odds.toFixed(2)}</span>}
      </div>
    )
  }
  if (pick.is_settled && pick.is_win === null) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-ink-600 bg-ink-800 px-4 py-3 text-sm text-fg-2">
        <Icon name="x" size={16} />
        Anulada: el jugador no jugó. Las casas devuelven la apuesta; no cuenta en el contador.
      </div>
    )
  }
  if (pick.final_score) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-ink-600 bg-ink-800 px-4 py-3 text-sm text-fg-2">
        <Icon name="clock" size={16} />
        Final {pick.final_score} · pendiente de liquidar: pulsa «Verificar resultados».
      </div>
    )
  }
  return null
}

/** Tarjetas por precio: qué significa «a prueba» y cuánto apostar. */
function TrialNote({ stake, min }: { stake: number | null; min?: number | null }) {
  return (
    <p className="m-0 rounded-xl border border-warn-line bg-warn-bg px-3 py-2 text-xs leading-relaxed text-warn-fg">
      A prueba: paga más de lo justo según las demás casas, pero aún no está demostrado que gane.
      {stake != null && <> Apuesta {(stake * 100).toFixed(1)} % de la banca</>}
      {min != null && <>, solo si paga {min.toFixed(2)} o más</>}
      {stake != null && '.'} Amarilla vale 1 y roja vale 2: mira que Betano las cuente igual. Contador aparte.
    </p>
  )
}

/** Barra de probabilidad: Modelo vs. lo que exige la cuota de la casa */
function ProbGauge({ model, implied, isNba, label = 'Modelo' }: { model: number; implied: number; isNba: boolean; label?: string }) {
  const modelPct = Math.min(Math.max(model * 100, 2), 98)
  const impliedPct = Math.min(Math.max(implied * 100, 2), 98)
  const diff = (model - implied) * 100
  const positive = diff > 0

  return (
    <div className="flex flex-col gap-2 pt-1">
      <div className="flex items-center justify-between text-xs">
        <span className={`flex items-center gap-1.5 font-medium ${positive ? (isNba ? 'text-sky' : 'text-lime') : 'text-fg-2'}`}>
          <span className={`inline-block size-2 rounded-full ${isNba ? 'bg-sky' : 'bg-lime'} ${positive ? 'animate-pulse' : ''}`} />
          {label}: <strong className="font-mono text-fg">{modelPct.toFixed(0)}%</strong>
        </span>
        <span className={`font-mono font-bold text-sm ${positive ? (isNba ? 'text-sky' : 'text-lime') : 'text-faint'}`}>
          {positive ? `+${diff.toFixed(1)}%` : `${diff.toFixed(1)}%`}
        </span>
        <span className="text-muted">
          Casa: <strong className="font-mono text-fg-2">{impliedPct.toFixed(0)}%</strong>
        </span>
      </div>
      <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-ink-700 border border-ink-600">
        <div
          className={`absolute left-0 top-0 h-full rounded-full transition-all duration-700 ${
            isNba
              ? 'bg-gradient-to-r from-sky-400 via-blue-400 to-sky-300'
              : 'bg-gradient-to-r from-lime via-emerald-400 to-lime'
          }`}
          style={{ width: `${modelPct}%` }}
        />
        <div
          className="absolute top-0 bottom-0 w-0.5 bg-white/80 shadow-[0_0_6px_rgba(255,255,255,0.9)] z-10"
          style={{ left: `${impliedPct}%` }}
        />
      </div>
      <div className="flex items-center gap-3 text-[10px] text-faint">
        <span className="flex items-center gap-1">
          <span className={`size-1.5 rounded-full ${isNba ? 'bg-sky' : 'bg-lime'}`} />
          Prob. estimada
        </span>
        <span className="flex items-center gap-1">
          <span className="size-1.5 rounded-full bg-white/60" />
          Exige la cuota
        </span>
      </div>
    </div>
  )
}

/** Panel EV con relleno de fondo proporcional a la ventaja */
function EvPanel({
  ev,
  odds,
  bookmaker,
  isNba,
}: {
  ev: number
  odds: number
  bookmaker: string | null
  isNba: boolean
}) {
  const evPct = ev * 100
  const positive = evPct > 0
  const barWidth = Math.min(Math.abs(evPct) * 4, 100)

  return (
    <div
      className={`relative flex flex-col gap-2 overflow-hidden rounded-2xl border p-4 ${
        positive
          ? isNba
            ? 'border-sky/30 bg-sky/[0.06]'
            : 'border-lime/30 bg-lime/[0.06]'
          : 'border-ink-600 bg-ink-800/60'
      }`}
    >
      {positive && (
        <div
          className={`absolute bottom-0 left-0 top-0 rounded-l-2xl opacity-[0.07] transition-all duration-700 ${
            isNba ? 'bg-sky' : 'bg-lime'
          }`}
          style={{ width: `${barWidth}%` }}
        />
      )}
      <div className="relative flex items-center justify-between">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-muted">
          Ventaja esperada (EV)
        </span>
        {positive && (
          <span
            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
              isNba ? 'bg-sky/15 text-sky' : 'bg-lime/15 text-lime'
            }`}
          >
            +EV
          </span>
        )}
      </div>
      <div className="relative flex items-end justify-between gap-2">
        <span
          className={`font-mono text-3xl font-black leading-none tracking-tight ${
            positive ? (isNba ? 'text-sky' : 'text-lime') : 'text-faint'
          }`}
        >
          {positive ? '+' : ''}
          {evPct.toFixed(1)}%
        </span>
        <div className="flex flex-col items-end gap-0.5 pb-0.5">
          <span className="font-mono text-2xl font-black text-fg leading-none">{odds.toFixed(2)}</span>
          {bookmaker && <span className="text-xs text-muted">{bookmaker}</span>}
        </div>
      </div>
    </div>
  )
}

function MetricGrid({ items }: { items: { label: string; value: string }[] }) {
  const cols =
    items.length <= 2
      ? 'grid-cols-2'
      : items.length === 3
        ? 'grid-cols-3'
        : 'grid-cols-2 sm:grid-cols-4'
  return (
    <div className={`grid gap-2.5 ${cols}`}>
      {items.map(({ label, value }) => (
        <div
          key={label}
          className="flex flex-col gap-1 rounded-xl border border-ink-700/60 bg-ink-800/80 px-3 py-3"
        >
          <span className="text-[10px] font-semibold uppercase leading-none tracking-wide text-muted">
            {label}
          </span>
          <span className="mt-1 font-mono text-base font-bold leading-none text-fg">{value}</span>
        </div>
      ))}
    </div>
  )
}

/** Un pick como boleto: partido arriba, apuesta abajo. `hero` para el primero
 *  del día; `compact` para los demás; `detail` dentro del detalle del partido. */
export function PickTicket({
  pick,
  scope,
  rank,
  variant = 'hero',
  onOpen,
}: {
  pick: PickOfTheDay
  scope: Scope
  rank?: number
  variant?: 'hero' | 'compact' | 'detail'
  onOpen?: () => void
}) {
  const big = variant === 'hero'
  const isNba = scope === 'nba' || scope === 'nba_players'
  const ev = pick.expected_value
  const evPct = ev * 100
  const positive = evPct > 0

  const lastMetric =
    pick.is_settled && pick.closing_odds !== null
      ? { label: 'Cuota de cierre', value: pick.closing_odds.toFixed(2) }
      : pick.min_odds !== null
        ? { label: 'Vale desde', value: pick.min_odds.toFixed(2) }
        : null

  const accentGradient = isNba
    ? 'from-sky/20 via-blue-900/10 to-transparent'
    : 'from-lime/15 via-emerald-900/10 to-transparent'

  const borderGlow = isNba
    ? 'border-sky/40 shadow-[0_0_40px_-10px_rgba(56,189,248,0.25)]'
    : 'border-lime/40 shadow-[0_0_40px_-10px_rgba(200,241,105,0.25)]'

  // ── HERO ──────────────────────────────────────────────────────────────
  if (big) {
    return (
      <article
        aria-label={`Pick: ${pick.home_team} vs ${pick.away_team}`}
        className={`relative overflow-hidden rounded-3xl border bg-ink-850 ${borderGlow}`}
      >
        {/* Gradiente de fondo */}
        <div
          className={`pointer-events-none absolute inset-0 bg-gradient-to-br ${accentGradient}`}
        />

        {/* Cabecera */}
        <div className="relative flex flex-wrap items-center justify-between gap-3 border-b border-ink-700/60 px-6 py-4 sm:px-9">
          <div className="flex flex-wrap items-center gap-2.5 text-sm text-fg-2">
            {rank !== undefined && (
              <span
                className={`rounded-lg px-2.5 py-1 font-mono text-[13px] font-black text-ink-950 ${isNba ? 'bg-sky' : 'bg-lime'}`}
              >
                #{rank}
              </span>
            )}
            <span className="font-semibold">{pick.league}</span>
            <span className="text-faint">·</span>
            <span className="flex items-center gap-1.5">
              <Icon name="clock" size={13} className="text-faint" />
              {kickoffLabel(pick.kickoff_utc)}
            </span>
          </div>
          <Badge pick={pick} scope={scope} />
        </div>

        {/* Cuerpo */}
        <div className="relative flex flex-col gap-6 px-6 py-6 sm:px-9">
          {/* Equipos */}
          <div className="flex flex-col gap-0.5">
            <span className="font-display text-3xl font-extrabold leading-[1.0] tracking-tight sm:text-[42px]">
              {pick.home_team}
            </span>
            <span className="flex items-baseline gap-3">
              <span className="text-sm font-semibold text-faint">vs</span>
              <span className="font-display text-3xl font-extrabold leading-[1.0] tracking-tight text-fg-2 sm:text-[42px]">
                {pick.away_team}
              </span>
            </span>
          </div>

          {/* Separador tipo boleto */}
          <div className="relative flex items-center">
            <div className="absolute -left-[28px] size-7 rounded-full border-r border-ink-600 bg-ink-950" />
            <div className="flex-1 border-t-2 border-dashed border-ink-600/60" />
            <div className="absolute -right-[28px] size-7 rounded-full border-l border-ink-600 bg-ink-950" />
          </div>

          {/* La apuesta */}
          <div className="flex min-w-0 flex-col gap-1.5">
            <span className="text-xs font-bold uppercase tracking-widest text-muted">
              {formatMarket(pick.market)}
            </span>
            {pick.player && (
              <span className="font-display text-xl font-extrabold tracking-tight text-fg-2">
                {pick.player}
              </span>
            )}
            <span
              className={`font-display text-2xl font-black leading-tight tracking-tight sm:text-3xl ${
                positive ? (isNba ? 'text-sky' : 'text-lime') : 'text-fg'
              }`}
            >
              {formatSelection(pick.market, pick.selection, {
                home: pick.home_team,
                away: pick.away_team,
              })}
            </span>
          </div>

          {/* EV Panel + Gauge */}
          <div className="flex flex-col gap-4">
            <EvPanel
              ev={ev}
              odds={pick.bookmaker_odds}
              bookmaker={pick.bookmaker}
              isNba={isNba}
            />
            {!pick.is_settled && (
              <NowOdds issued={pick.bookmaker_odds} current={pick.current_odds} at={pick.current_odds_at}
                       gone={pick.line_gone} min={pick.min_odds} bookmaker={pick.bookmaker} />
            )}
            {pick.reference_only && !pick.is_settled && <ReferenceNote bookmaker={pick.bookmaker} min={pick.min_odds} />}
            <ProbGauge
              model={pick.model_probability}
              implied={pick.implied_probability}
              isNba={isNba}
              label={pick.trial ? 'Otras casas' : undefined}
            />
          </div>

          {/* Métricas secundarias */}
          {(() => {
            const items: { label: string; value: string }[] = [
              { label: 'Prob. estimada', value: pct(pick.model_probability) },
              { label: 'Exige la cuota', value: pct(pick.implied_probability) },
            ]
            if (pick.kelly_fraction && pick.kelly_fraction > 0) {
              items.push({
                label: 'Apuesta sugerida (banca)',
                value: `${(pick.kelly_fraction * 100).toFixed(1)}%`,
              })
            }
            if (lastMetric) items.push(lastMetric)
            return <MetricGrid items={items} />
          })()}

          {/* Nota backtest */}
          {scope === 'europa' && !pick.trial && (
            <p className="m-0 text-xs leading-relaxed text-faint">
              {pick.historical_skill === null
                ? 'Mercado sin backtest: el modelo no tiene habilidad demostrada aquí.'
                : `Habilidad en este mercado: ${pick.historical_skill >= 0 ? '+' : ''}${(pick.historical_skill * 100).toFixed(1)} pts sobre la tasa base (${pick.backtest_n_bets} apuestas de backtest) · Estimada = cuota justa de otras casas + modelo ponderado.`}
            </p>
          )}

          {pick.trial && <TrialNote stake={pick.kelly_fraction} />}

          <Result pick={pick} />

          {/* Disclaimer experimental */}
          {scope !== 'europa' && (
            <div className="flex items-start gap-3 rounded-2xl border border-warn-line bg-warn-bg px-4 py-3.5 text-sm leading-relaxed text-warn-fg">
              <Icon name="alert" className="mt-0.5 shrink-0" />
              <span className="text-pretty">
                {scope === 'nba_players'
                  ? 'Línea de jugador, a prueba: se mide contra lo que las demás casas consideran justo en esa misma línea. Su contador aparte dirá si sirve.'
                  : scope === 'nba'
                    ? 'Pick de la NBA: nace de que esta casa pague más que la cuota justa de Pinnacle, no de la opinión del modelo. Su contador aparte dirá si sirve.'
                    : 'Modelo propio del fútbol colombiano, aún sin validar: este pick es su opinión, sin mezclar con la casa, y es una prueba. Su contador aparte dirá si sirve.'}
              </span>
            </div>
          )}

          {onOpen && (
            <div className="flex justify-end pt-1">
              <button
                type="button"
                onClick={onOpen}
                className={`flex items-center gap-2 rounded-xl border px-4 py-2 text-sm font-semibold transition-all hover:shadow-md ${
                  isNba
                    ? 'border-sky/40 text-sky hover:bg-sky/10'
                    : 'border-lime/40 text-lime hover:bg-lime/10'
                }`}
              >
                Ver todos los mercados
                <Icon name="arrowRight" size={15} />
              </button>
            </div>
          )}
        </div>
      </article>
    )
  }

  // ── COMPACT ───────────────────────────────────────────────────────────
  return (
    <article
      aria-label={`Pick: ${pick.home_team} vs ${pick.away_team}`}
      className={`relative overflow-hidden rounded-2xl border bg-ink-850 transition-all hover:shadow-lg ${
        positive
          ? isNba
            ? 'border-sky/30 hover:border-sky/50'
            : 'border-lime/30 hover:border-lime/50'
          : 'border-ink-600 hover:border-ink-500'
      }`}
    >
      <div
        className={`pointer-events-none absolute inset-0 opacity-40 bg-gradient-to-br ${accentGradient}`}
      />

      {/* Cabecera */}
      <div className="relative flex flex-wrap items-center justify-between gap-2 border-b border-ink-700/60 px-4 py-3 sm:px-5">
        <div className="flex flex-wrap items-center gap-2 text-xs text-fg-2">
          {rank !== undefined && (
            <span
              className={`rounded px-2 py-0.5 font-mono text-xs font-black text-ink-950 ${isNba ? 'bg-sky' : 'bg-lime'}`}
            >
              #{rank}
            </span>
          )}
          <span className="font-medium">{pick.league}</span>
          <span className="text-faint">·</span>
          <span>{kickoffLabel(pick.kickoff_utc)}</span>
        </div>
        <Badge pick={pick} scope={scope} />
      </div>

      <div className="relative flex flex-col gap-3 p-4 sm:px-5">
        {/* Equipos + cuota */}
        <div className="flex items-start justify-between gap-4">
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="truncate font-display text-lg font-extrabold leading-tight tracking-tight">
              {pick.home_team}
            </span>
            <span className="text-xs font-medium text-faint">vs {pick.away_team}</span>
          </div>
          <div className="flex shrink-0 flex-col items-end gap-0.5">
            <span
              className={`font-mono text-2xl font-black leading-none ${
                positive ? (isNba ? 'text-sky' : 'text-lime') : 'text-fg'
              }`}
            >
              {pick.bookmaker_odds.toFixed(2)}
            </span>
            {pick.bookmaker && (
              <span className="text-[10px] text-muted">{pick.bookmaker}</span>
            )}
          </div>
        </div>

        {!pick.is_settled && (
          <NowOdds issued={pick.bookmaker_odds} current={pick.current_odds} at={pick.current_odds_at}
                   gone={pick.line_gone} min={pick.min_odds} bookmaker={pick.bookmaker} />
        )}
        {pick.reference_only && !pick.is_settled && <ReferenceNote bookmaker={pick.bookmaker} min={pick.min_odds} />}

        {/* El pronóstico */}
        <div className="flex flex-col gap-1 rounded-2xl border border-ink-700/60 bg-ink-800/60 px-4 py-3">
          <span className="text-[10px] font-bold uppercase tracking-widest text-muted">
            {formatMarket(pick.market)}
          </span>
          {pick.player && (
            <span className="text-sm font-bold text-fg-2">{pick.player}</span>
          )}
          <span
            className={`font-display text-lg font-bold leading-snug ${
              positive ? (isNba ? 'text-sky' : 'text-lime') : 'text-fg'
            }`}
          >
            {formatSelection(pick.market, pick.selection, {
              home: pick.home_team,
              away: pick.away_team,
            })}
          </span>
        </div>

        {/* EV · Modelo · Casa */}
        <div className="grid grid-cols-3 gap-2">
          <div
            className={`flex flex-col gap-0.5 rounded-xl border p-2.5 ${
              positive
                ? isNba
                  ? 'border-sky/25 bg-sky/[0.05]'
                  : 'border-lime/25 bg-lime/[0.05]'
                : 'border-ink-700 bg-ink-800/50'
            }`}
          >
            <span className="text-[9px] font-bold uppercase tracking-wider text-muted">Ventaja EV</span>
            <span
              className={`font-mono text-sm font-black ${
                positive ? (isNba ? 'text-sky' : 'text-lime') : 'text-faint'
              }`}
            >
              {positive ? '+' : ''}
              {evPct.toFixed(1)}%
            </span>
          </div>
          <div className="flex flex-col gap-0.5 rounded-xl border border-ink-700 bg-ink-800/50 p-2.5">
            <span className="text-[9px] font-bold uppercase tracking-wider text-muted">{pick.trial ? 'Otras casas' : 'Modelo'}</span>
            <span className="font-mono text-sm font-bold text-fg">{pct(pick.model_probability)}</span>
          </div>
          <div className="flex flex-col gap-0.5 rounded-xl border border-ink-700 bg-ink-800/50 p-2.5">
            <span className="text-[9px] font-bold uppercase tracking-wider text-muted">La casa</span>
            <span className="font-mono text-sm font-medium text-fg-2">
              {pct(pick.implied_probability)}
            </span>
          </div>
        </div>

        {/* Mini barra de prob */}
        <div className="relative h-1.5 w-full overflow-hidden rounded-full bg-ink-700">
          <div
            className={`absolute left-0 top-0 h-full rounded-full ${isNba ? 'bg-sky' : 'bg-lime'}`}
            style={{ width: `${Math.min(pick.model_probability * 100, 100)}%` }}
          />
          <div
            className="absolute bottom-0 top-0 z-10 w-px bg-white/70"
            style={{ left: `${Math.min(pick.implied_probability * 100, 100)}%` }}
          />
        </div>

        {pick.trial && <TrialNote stake={pick.kelly_fraction} min={pick.min_odds} />}

        <Result pick={pick} />

        {onOpen && (
          <button
            type="button"
            onClick={onOpen}
            className="flex min-h-11 w-full cursor-pointer items-center justify-center gap-2 rounded-xl border border-ink-600 bg-ink-800/40 text-sm font-semibold text-fg-2 transition-colors hover:border-ink-500 hover:text-fg"
          >
            Ver todos los mercados
            <Icon name="arrowRight" size={14} />
          </button>
        )}
      </div>
    </article>
  )
}
