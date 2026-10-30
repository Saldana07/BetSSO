import { useState, useMemo } from 'react'
import { isNba } from '../format'
import type { DailyCandidate, MatchSummary, Scope, Validation } from '../types'
import { ConfidenceBadge } from './ConfidenceBadge'
import { Icon, type IconName } from './Icon'
import { formatMarket, formatSelection } from './MarketLabel'

function time(iso: string): string {
  return new Date(iso).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit' })
}

function marketsLabel(m: MatchSummary, scope: Scope): string {
  if (m.n_evaluated === 0) return 'Sin analizar'
  const n = m.n_evaluated ?? m.n_markets
  if (scope === 'nba_players') return `${n} ${n === 1 ? 'línea' : 'líneas'}`
  return `${n} ${n === 1 ? 'mercado' : 'mercados'}`
}

const pct = (p: number, digits = 0) => `${(p * 100).toFixed(digits)}%`
const signedPct = (p: number) => `${p > 0 ? '+' : ''}${(p * 100).toFixed(1)}%`

const VALIDATION: Record<Validation, { label: string; className: string }> = {
  VALIDADO: { label: 'Validado', className: 'border-win/40 bg-win/10 text-win' },
  SIN_VALIDAR: { label: 'Experimental', className: 'border-ink-500 bg-ink-800 text-fg-2' },
  SIN_VENTAJA: { label: 'Sin ventaja', className: 'border-loss-line bg-loss/10 text-loss' },
}

type FilterOption = 'all' | 'value' | 'recommended' | 'settled'
type ViewMode = 'cards' | 'table'

/** Modelo contra lo que la casa exige: dos barras con etiqueta y valor (el
 *  color nunca va solo) y la diferencia en puntos. */
function ProbabilityMeter({ modelProb, impliedProb, nba }: { modelProb: number; impliedProb: number; nba: boolean }) {
  const diff = modelProb - impliedProb
  const positive = diff > 0
  const fill = nba ? 'from-sky to-sky/60' : 'from-lime to-lime/55'
  const rows = [
    { label: 'Modelo', value: modelProb, bar: `bg-gradient-to-r ${fill}`, text: 'text-fg' },
    { label: 'Casa exige', value: impliedProb, bar: 'bg-ink-400', text: 'text-fg-2' },
  ]
  return (
    <div className="flex flex-col gap-2.5">
      {rows.map((r) => (
        <div key={r.label} className="grid grid-cols-[5.5rem_minmax(0,1fr)_3.25rem] items-center gap-3">
          <span className="text-xs font-medium text-muted">{r.label}</span>
          <div
            className="h-2 overflow-hidden rounded-full bg-ink-900 ring-1 ring-ink-700"
            role="meter"
            aria-label={r.label}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(r.value * 100)}
          >
            <div className={`h-full rounded-full ${r.bar}`} style={{ width: `${Math.min(Math.max(r.value * 100, 2), 100)}%` }} />
          </div>
          <span className={`text-right font-mono text-sm font-semibold ${r.text}`}>{pct(r.value)}</span>
        </div>
      ))}
      <span className={`self-end font-mono text-xs font-semibold ${positive ? (nba ? 'text-sky' : 'text-lime') : 'text-faint'}`}>
        {positive ? `El modelo ve ${(diff * 100).toFixed(1)} puntos más` : `${(diff * 100).toFixed(1)} puntos`}
      </span>
    </div>
  )
}

function FilterButton({ active, onClick, icon, label, count, accent }: {
  active: boolean
  onClick: () => void
  icon?: IconName
  label: string
  count?: number
  accent?: boolean
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`flex min-h-11 cursor-pointer items-center gap-2 rounded-xl px-4 text-sm font-semibold transition-colors duration-200 ${
        active
          ? accent
            ? 'bg-lime text-ink-950'
            : 'bg-fg text-ink-950'
          : 'text-fg-2 hover:bg-ink-800 hover:text-fg'
      }`}
    >
      {icon && <Icon name={icon} size={16} strokeWidth={2.2} />}
      <span>{label}</span>
      {count !== undefined && (
        <span className={`rounded-md px-1.5 py-0.5 font-mono text-xs ${active ? 'bg-ink-950/15' : 'bg-ink-750 text-muted'}`}>{count}</span>
      )}
    </button>
  )
}

/** Partidos del día con su análisis principal y recomendaciones señaladas. */
export function MatchList({
  matches,
  scope,
  when,
  onOpen,
}: {
  matches: MatchSummary[]
  scope: Scope
  when: string
  onOpen: (m: MatchSummary) => void
}) {
  const [filter, setFilter] = useState<FilterOption>('value')
  const [viewMode, setViewMode] = useState<ViewMode>('cards')
  const [search, setSearch] = useState('')

  const getFavorable = (m: MatchSummary) => m.mercadoFavorable ?? m.top_analysis ?? m.mercado_favorable

  const isNbaScope = isNba(scope)

  // Métricas agregadas
  const stats = useMemo(() => {
    let valueMatches = 0
    let recommendedMatches = 0
    let totalOdds = 0
    let maxEv = 0

    matches.forEach((m) => {
      const fav = getFavorable(m)
      if (fav && fav.expected_value > 0) {
        valueMatches++
        totalOdds += fav.odds || 0
        if (fav.expected_value > maxEv) maxEv = fav.expected_value
      }
      if (m.has_pick || fav?.is_recommended) {
        recommendedMatches++
      }
    })

    return {
      total: matches.length,
      value: valueMatches,
      recommended: recommendedMatches,
      avgOdds: valueMatches > 0 ? (totalOdds / valueMatches).toFixed(2) : '1.85',
      maxEv: (maxEv * 100).toFixed(1),
    }
  }, [matches])

  // Filtrado y ordenamiento de partidos
  const filteredMatches = useMemo(() => {
    const list = matches.filter((m) => {
      if (search.trim()) {
        const q = search.toLowerCase()
        const fav = getFavorable(m)
        const player = fav?.player?.toLowerCase() || ''
        const market = fav?.market?.toLowerCase() || ''
        const matchText = `${m.home_team} ${m.away_team} ${m.league} ${player} ${market}`.toLowerCase()
        if (!matchText.includes(q)) return false
      }

      const fav = getFavorable(m)

      if (filter === 'recommended') {
        return Boolean(m.has_pick || fav?.is_recommended)
      }
      if (filter === 'value') {
        return (fav?.expected_value ?? 0) > 0
      }
      if (filter === 'settled') {
        return Boolean(fav?.is_settled || m.status === 'FINISHED')
      }
      return true
    })

    return [...list].sort((a, b) => {
      const favA = getFavorable(a)
      const favB = getFavorable(b)
      const recA = Boolean(a.has_pick || favA?.is_recommended)
      const recB = Boolean(b.has_pick || favB?.is_recommended)
      if (recA !== recB) return recA ? -1 : 1
      const evA = favA?.expected_value ?? -1
      const evB = favB?.expected_value ?? -1
      if (Math.abs(evA - evB) > 0.001) return evB - evA
      return new Date(a.kickoff_utc).getTime() - new Date(b.kickoff_utc).getTime()
    })
  }, [matches, filter, search])

  // Si no hay partidos con valor pero sí partidos en total, cae al filtro general
  const activeCount = filteredMatches.length

  return (
    <section aria-label={`Partidos de ${when}`} className="flex flex-col gap-5">
      {/* Resumen del día */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: 'Analizados', value: String(stats.total), tone: 'text-fg' },
          { label: 'Con ventaja (+EV)', value: String(stats.value), tone: 'text-lime' },
          { label: 'Cuota promedio', value: stats.avgOdds, tone: 'text-fg' },
          { label: 'Mayor ventaja', value: `+${stats.maxEv}%`, tone: 'text-lime neon-text' },
        ].map((k) => (
          <div key={k.label} className="cyber-card flex flex-col gap-1 rounded-2xl p-4">
            <span className="text-xs font-semibold tracking-wider text-muted uppercase">{k.label}</span>
            <span className={`font-mono text-2xl font-bold ${k.tone}`}>{k.value}</span>
          </div>
        ))}
      </div>

      {/* Filtros, búsqueda y vista */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div role="group" aria-label="Filtrar partidos" className="flex flex-wrap gap-2 rounded-2xl border border-ink-600 bg-ink-900 p-1.5">
          <FilterButton active={filter === 'value'} onClick={() => setFilter('value')} icon="bolt" label="Con ventaja" count={stats.value} accent />
          <FilterButton active={filter === 'recommended'} onClick={() => setFilter('recommended')} icon="star" label="Recomendados" count={stats.recommended} accent />
          <FilterButton active={filter === 'all'} onClick={() => setFilter('all')} label="Todos" count={stats.total} />
          <FilterButton active={filter === 'settled'} onClick={() => setFilter('settled')} label="Finalizados" />
        </div>

        <div className="flex items-center gap-2">
          <label className="relative flex-1 lg:w-64">
            <span className="sr-only">{scope === 'nba_players' ? 'Buscar jugador o equipo' : 'Buscar equipo o liga'}</span>
            <Icon name="search" size={16} className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-faint" />
            <input
              type="search"
              placeholder={scope === 'nba_players' ? 'Buscar jugador o equipo' : 'Buscar equipo o liga'}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="min-h-11 w-full rounded-xl border border-ink-600 bg-ink-900 pr-10 pl-10 text-sm text-fg placeholder:text-faint focus:border-lime focus:outline-none"
            />
            {search && (
              <button
                type="button"
                onClick={() => setSearch('')}
                aria-label="Borrar búsqueda"
                className="absolute top-1/2 right-1.5 flex size-8 -translate-y-1/2 cursor-pointer items-center justify-center rounded-lg text-muted hover:bg-ink-800 hover:text-fg"
              >
                <Icon name="x" size={14} strokeWidth={2.2} />
              </button>
            )}
          </label>
          <div role="group" aria-label="Vista" className="flex gap-1 rounded-xl border border-ink-600 bg-ink-900 p-1">
            {([['cards', 'grid', 'Tarjetas'], ['table', 'rows', 'Tabla']] as const).map(([mode, icon, label]) => (
              <button
                key={mode}
                type="button"
                onClick={() => setViewMode(mode)}
                aria-pressed={viewMode === mode}
                aria-label={label}
                title={label}
                className={`flex size-11 cursor-pointer items-center justify-center rounded-lg transition-colors duration-200 ${
                  viewMode === mode ? 'bg-ink-700 text-fg' : 'text-muted hover:text-fg'
                }`}
              >
                <Icon name={icon} size={18} />
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Sin resultados con este filtro */}
      {activeCount === 0 && (
        <div className="flex flex-col items-center justify-center gap-3 rounded-3xl border border-dashed border-ink-500 bg-ink-850 p-10 text-center">
          <div className="flex size-12 items-center justify-center rounded-2xl bg-ink-800 text-faint">
            <Icon name="trend" size={24} />
          </div>
          <h4 className="m-0 text-base font-bold text-fg">Ningún partido con este filtro</h4>
          <p className="m-0 max-w-md text-sm text-muted">
            {filter === 'value'
              ? 'Hoy ningún mercado supera el umbral de ventaja (+EV). En "Todos" está el calendario completo de análisis.'
              : 'Prueba con otro término o limpia los filtros.'}
          </p>
          <button
            type="button"
            onClick={() => { setFilter('all'); setSearch('') }}
            className="min-h-11 cursor-pointer rounded-xl border border-ink-500 px-5 text-sm font-semibold text-fg transition-colors duration-200 hover:border-lime hover:text-lime"
          >
            Ver todos los partidos ({matches.length})
          </button>
        </div>
      )}

      {/* Tarjetas */}
      {activeCount > 0 && viewMode === 'cards' && (
        <div className="grid gap-4 md:grid-cols-2">
          {filteredMatches.map((m) => {
            const ana = getFavorable(m)
            const isRec = Boolean(ana?.is_recommended || m.has_pick)
            const teams = { home: m.home_team, away: m.away_team }
            const isSettled = Boolean(ana?.is_settled || (m.status === 'FINISHED' && m.final_score !== null))
            const won = ana?.is_win
            const odds = ana?.odds ?? 1.0
            const ev = ana?.expected_value ?? 0
            const modelProb = ana?.model_probability ?? 0
            const impliedProb = ana?.implied_probability ?? (odds > 0 ? 1 / odds : 0)
            const validation = VALIDATION[ana?.validation ?? 'SIN_VALIDAR'] ?? VALIDATION.SIN_VALIDAR
            const hasAdvantage = ev > 0
            const accentText = isNbaScope ? 'text-sky' : 'text-lime'

            return (
              <article
                key={m.match_id}
                aria-label={`${m.home_team} contra ${m.away_team}`}
                className={`flex flex-col gap-4 rounded-3xl p-5 transition-shadow duration-200 hover:shadow-[0_12px_40px_-12px_rgba(0,0,0,0.8)] sm:p-6 ${
                  isRec ? 'cyber-card-pick' : hasAdvantage ? 'cyber-card-value' : 'cyber-card'
                }`}
              >
                {/* Hora, liga y etiqueta */}
                <div className="flex flex-wrap items-center gap-2">
                  <span className="flex items-center gap-1.5 rounded-lg border border-ink-600 bg-ink-900 px-2.5 py-1 font-mono text-xs font-semibold text-fg-2">
                    <Icon name="clock" size={13} className="text-muted" />
                    {time(m.kickoff_utc)}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-sm text-muted">{m.league}</span>
                  {isRec ? (
                    <span className="flex items-center gap-1.5 rounded-full bg-gold px-3 py-1 text-xs font-extrabold tracking-wider text-ink-950 uppercase">
                      <Icon name="star" size={13} strokeWidth={2.4} />
                      Pick del día
                    </span>
                  ) : hasAdvantage ? (
                    <span className={`flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold tracking-wider uppercase ${
                      isNbaScope ? 'border-sky/40 bg-sky/10 text-sky' : 'border-lime/45 bg-lime/10 text-lime'
                    }`}>
                      <Icon name="bolt" size={13} strokeWidth={2.4} />
                      Ventaja +EV
                    </span>
                  ) : null}
                  {m.final_score && (
                    <span className="rounded-lg border border-ink-500 bg-ink-800 px-2 py-1 font-mono text-xs font-bold text-fg">
                      Final {m.final_score}
                    </span>
                  )}
                </div>

                {/* Equipos en grande */}
                <h4 className="m-0 flex flex-col gap-0.5 text-xl leading-tight font-extrabold tracking-tight text-fg sm:text-2xl">
                  <span>{m.home_team}</span>
                  <span className="flex items-center gap-2">
                    <span className="text-xs font-semibold tracking-widest text-faint uppercase">vs</span>
                    {m.away_team}
                  </span>
                </h4>

                {ana ? (
                  <div className="flex flex-col gap-4 rounded-2xl border border-ink-600 bg-ink-900/70 p-4">
                    {/* Pronóstico principal */}
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="flex min-w-0 flex-col gap-1">
                        <span className="flex items-center gap-2 text-xs font-bold tracking-[0.14em] text-gold uppercase">
                          <span aria-hidden="true" className="size-1.5 rotate-45 bg-gold" />
                          {ana.player ? 'Línea de jugador' : 'Pronóstico principal'}
                        </span>
                        {ana.player && <span className="text-sm font-semibold text-fg-2">{ana.player}</span>}
                        <p className="m-0 text-2xl leading-tight font-extrabold tracking-tight text-fg">
                          {formatSelection(ana.market, ana.selection, teams)}
                        </p>
                        {!ana.player && <span className="text-sm text-muted">{formatMarket(ana.market)}</span>}
                      </div>
                      {isSettled && won != null && (
                        <span className={`flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold ${
                          won ? 'border-win/40 bg-win/10 text-win' : 'border-loss/40 bg-loss/10 text-loss'
                        }`}>
                          <Icon name={won ? 'check' : 'x'} size={13} strokeWidth={2.4} />
                          {won ? `Acertado +${(odds - 1).toFixed(2)} u` : 'Fallado −1 u'}
                        </span>
                      )}
                    </div>

                    {/* Cuota, ventaja y validación */}
                    <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-3 border-t border-ink-700 pt-4">
                      <div className="flex flex-col gap-0.5">
                        <span className="text-xs font-medium text-muted">Cuota{ana.bookmaker ? ` · ${ana.bookmaker}` : ''}</span>
                        <span className="font-mono text-3xl font-bold text-fg">{odds.toFixed(2)}</span>
                      </div>
                      <div className="flex flex-col items-end gap-0.5 text-right">
                        <span className="text-xs font-medium text-muted">Ventaja</span>
                        <span className={`font-mono text-3xl font-bold ${hasAdvantage ? `${accentText} neon-text` : 'text-faint'}`}>
                          {signedPct(ev)}
                        </span>
                      </div>
                    </div>

                    {odds > 1 && <ProbabilityMeter modelProb={modelProb} impliedProb={impliedProb} nba={isNbaScope} />}

                    <span className={`self-start rounded-lg border px-2.5 py-1 text-xs font-semibold ${validation.className}`}>
                      {validation.label}
                    </span>
                  </div>
                ) : (
                  <div className="rounded-2xl border border-dashed border-ink-500 bg-ink-900/60 p-4 text-sm text-muted">
                    Sin pronóstico con ventaja para este partido por ahora.
                  </div>
                )}

                {/* Ver todos los mercados */}
                <div className="mt-auto flex items-center justify-between gap-3 border-t border-ink-700 pt-4">
                  <span className="text-sm text-muted">{marketsLabel(m, scope)}</span>
                  <button
                    type="button"
                    onClick={() => onOpen(m)}
                    className="group flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border border-ink-500 bg-ink-850 px-4 text-sm font-semibold text-fg transition-colors duration-200 hover:border-lime hover:text-lime"
                  >
                    Ver todos los mercados
                    <Icon name="arrowRight" size={16} className="transition-transform duration-200 group-hover:translate-x-0.5" />
                  </button>
                </div>
              </article>
            )
          })}
        </div>
      )}

      {/* Tabla condensada */}
      {activeCount > 0 && viewMode === 'table' && (
        <div className="cyber-card overflow-x-auto rounded-3xl">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-ink-700 text-xs font-semibold tracking-wider text-muted uppercase">
                <th className="py-3.5 pr-3 pl-5">Hora / partido</th>
                <th className="px-3 py-3.5">Pronóstico</th>
                <th className="px-3 py-3.5 text-right">Cuota</th>
                <th className="px-3 py-3.5 text-right">Ventaja</th>
                <th className="px-3 py-3.5 text-center">Modelo</th>
                <th className="py-3.5 pr-5 text-right"><span className="sr-only">Acción</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-700">
              {filteredMatches.map((m) => {
                const ana = getFavorable(m)
                const teams = { home: m.home_team, away: m.away_team }
                const isRec = Boolean(ana?.is_recommended || m.has_pick)
                const ev = ana?.expected_value ?? 0
                const odds = ana?.odds ?? 0
                const modelProb = ana?.model_probability ?? 0
                return (
                  <tr key={m.match_id} className="transition-colors duration-200 hover:bg-ink-800/70">
                    <td className="py-3.5 pr-3 pl-5">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-muted">{time(m.kickoff_utc)}</span>
                        {isRec && <span className="rounded bg-gold px-1.5 py-0.5 text-[11px] font-extrabold text-ink-950 uppercase">Pick</span>}
                      </div>
                      <span className="mt-0.5 block text-sm font-bold text-fg">{m.home_team} vs {m.away_team}</span>
                      <span className="text-xs text-muted">{m.league}</span>
                    </td>
                    <td className="px-3 py-3.5">
                      {ana ? (
                        <div>
                          {ana.player && <span className="block text-xs font-bold text-muted uppercase">{ana.player}</span>}
                          <span className="font-bold text-fg">{formatSelection(ana.market, ana.selection, teams)}</span>
                          <span className="block text-xs text-muted">{formatMarket(ana.market)}</span>
                        </div>
                      ) : (
                        <span className="text-xs text-muted">Sin ventaja</span>
                      )}
                    </td>
                    <td className="px-3 py-3.5 text-right">
                      {odds > 0 ? (
                        <div>
                          <span className="block font-mono text-base font-bold text-fg">{odds.toFixed(2)}</span>
                          {ana?.bookmaker && <span className="text-xs text-muted">{ana.bookmaker}</span>}
                        </div>
                      ) : <span className="text-xs text-muted">—</span>}
                    </td>
                    <td className="px-3 py-3.5 text-right">
                      {ana ? (
                        <span className={`font-mono text-sm font-bold ${ev > 0 ? (isNbaScope ? 'text-sky' : 'text-lime') : 'text-faint'}`}>{signedPct(ev)}</span>
                      ) : <span className="text-xs text-muted">—</span>}
                    </td>
                    <td className="px-3 py-3.5 text-center">
                      {modelProb > 0 ? <span className="font-mono text-sm font-semibold text-fg">{pct(modelProb)}</span> : <span className="text-xs text-muted">—</span>}
                    </td>
                    <td className="py-3.5 pr-5 text-right">
                      <button
                        type="button"
                        onClick={() => onOpen(m)}
                        className="min-h-11 cursor-pointer rounded-xl border border-ink-500 px-4 text-sm font-semibold text-fg transition-colors duration-200 hover:border-lime hover:text-lime"
                      >
                        Ver mercados
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

/** El resto de candidatos que pasaron el filtro de cuota y EV. */
export function CandidatesTable({ candidates, when }: { candidates: DailyCandidate[]; when: string }) {
  if (candidates.length === 0) return null
  return (
    <details className="group rounded-3xl border border-ink-600 bg-ink-850">
      <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-3 px-6 py-4 [&::-webkit-details-marker]:hidden">
        <span className="flex items-center gap-2.5 text-xs font-semibold tracking-[0.12em] text-faint uppercase">
          <Icon name="chevronRight" size={16} className="text-faint transition-transform group-open:rotate-90" />
          Tabla de candidatos evaluados de {when} ({candidates.length})
        </span>
      </summary>
      <div className="overflow-x-auto px-6 pb-4">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="text-xs text-faint uppercase border-b border-ink-700">
              <th className="py-2.5 pr-4 font-medium">Partido</th>
              <th className="py-2.5 pr-4 font-medium">Apuesta</th>
              <th className="py-2.5 pr-4 text-right font-medium">Cuota</th>
              <th className="py-2.5 pr-4 text-right font-medium">EV</th>
              <th className="py-2.5 font-medium">Confianza</th>
            </tr>
          </thead>
          <tbody>
            {candidates.map((c) => (
              <tr key={`${c.match_id}-${c.market}-${c.selection}`} className="border-t border-ink-700">
                <td className="py-3 pr-4">
                  <span className="block font-medium">
                    {c.home_team} vs {c.away_team}
                  </span>
                  <span className="text-xs text-muted">{c.league}</span>
                </td>
                <td className="py-3 pr-4 text-fg-2">
                  <span className="block font-medium">
                    {c.player && `${c.player} · `}
                    {formatSelection(c.market, c.selection, { home: c.home_team, away: c.away_team })}
                  </span>
                  <span className="text-xs text-muted">{formatMarket(c.market)}</span>
                </td>
                <td className="py-3 pr-4 text-right">
                  <span className="block font-mono font-semibold">{c.bookmaker_odds.toFixed(2)}</span>
                  {c.bookmaker && <span className="text-xs text-muted">{c.bookmaker}</span>}
                </td>
                <td className="py-3 pr-4 text-right font-mono font-semibold text-lime">+{(c.expected_value * 100).toFixed(1)}%</td>
                <td className="py-3">
                  <ConfidenceBadge level={c.confidence_label} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}
