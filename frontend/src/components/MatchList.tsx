import { useState, useMemo } from 'react'
import { isNba } from '../format'
import type { DailyCandidate, MatchSummary, Scope, Validation } from '../types'
import { ConfidenceBadge } from './ConfidenceBadge'
import { Icon } from './Icon'
import { formatMarket, formatSelection } from './MarketLabel'



function time(iso: string): string {
  return new Date(iso).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit' })
}

function marketsLabel(m: MatchSummary, scope: Scope): string {
  if (m.n_evaluated === 0) return m.status === 'SCHEDULED' ? 'Sin analizar' : 'Sin analizar'
  const n = m.n_evaluated ?? m.n_markets
  if (scope === 'nba_players') return `${n} ${n === 1 ? 'línea' : 'líneas'}`
  return `${n} ${n === 1 ? 'mercado' : 'mercados'}`
}

const VALIDATION_STYLE: Record<Validation, string> = {
  VALIDADO: 'border-win/40 text-win bg-win/10 shadow-[0_0_12px_rgba(110,231,168,0.1)]',
  SIN_VALIDAR: 'border-ink-500 text-fg-2 bg-ink-800',
  SIN_VENTAJA: 'border-loss-line text-loss bg-loss/10',
}

type FilterOption = 'all' | 'value' | 'recommended' | 'settled'
type ViewMode = 'cards' | 'table'

/** Barra de probabilidad visual: Modelo vs Cuota Implícita de la Casa */
function ProbabilityMeter({
  modelProb,
  impliedProb,
  accentColor = 'lime',
}: {
  modelProb: number
  impliedProb: number
  accentColor?: 'lime' | 'sky'
}) {
  const modelPct = Math.min(Math.max(modelProb * 100, 5), 95)
  const impliedPct = Math.min(Math.max(impliedProb * 100, 5), 95)
  const diffPct = (modelProb - impliedProb) * 100
  const isPositive = diffPct > 0

  const barColor = accentColor === 'sky'
    ? 'from-sky-400 to-blue-500'
    : 'from-lime to-emerald-400'

  return (
    <div className="flex flex-col gap-1.5 w-full pt-1">
      <div className="flex items-center justify-between text-xs">
        <span className="flex items-center gap-1.5 text-fg-2">
          <span className={`inline-block size-2 rounded-full ${accentColor === 'sky' ? 'bg-sky' : 'bg-lime'}`} />
          Modelo: <strong className="font-mono text-fg font-bold">{(modelProb * 100).toFixed(0)}%</strong>
        </span>
        <span className="text-muted text-[11px]">
          Casa exige: <strong className="font-mono text-fg-2 font-medium">{(impliedProb * 100).toFixed(0)}%</strong>
        </span>
        <span className={`font-mono text-xs font-bold ${isPositive ? 'text-lime' : 'text-faint'}`}>
          {isPositive ? `+${diffPct.toFixed(1)}% ventaja` : `${diffPct.toFixed(1)}%`}
        </span>
      </div>

      {/* Track visual */}
      <div className="relative h-2 w-full rounded-full bg-ink-900 border border-ink-700/80 overflow-hidden">
        {/* Barra del modelo */}
        <div
          className={`h-full rounded-full bg-gradient-to-r ${barColor} transition-all duration-500`}
          style={{ width: `${modelPct}%` }}
        />
        {/* Marcador de la casa */}
        <div
          className="absolute top-0 bottom-0 w-1 bg-white shadow-[0_0_6px_rgba(255,255,255,0.8)] z-10"
          style={{ left: `${impliedPct}%` }}
          title={`Cuota exige ${(impliedProb * 100).toFixed(1)}%`}
        />
      </div>
    </div>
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
      {/* KPI Strip Superior: Resumen del Día */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="flex flex-col gap-0.5 rounded-2xl border border-ink-700/80 bg-ink-850/90 p-3 sm:p-4 shadow-sm">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-muted">Partidos Analizados</span>
          <span className="font-mono text-xl sm:text-2xl font-bold text-fg">{stats.total}</span>
        </div>
        <div className="flex flex-col gap-0.5 rounded-2xl border border-lime/30 bg-lime/[0.04] p-3 sm:p-4 shadow-sm">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-lime">Con Ventaja (+EV)</span>
          <span className="font-mono text-xl sm:text-2xl font-bold text-lime">{stats.value}</span>
        </div>
        <div className="flex flex-col gap-0.5 rounded-2xl border border-ink-700/80 bg-ink-850/90 p-3 sm:p-4 shadow-sm">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-muted">Cuota Promedio</span>
          <span className="font-mono text-xl sm:text-2xl font-bold text-fg-2">{stats.avgOdds}</span>
        </div>
        <div className="flex flex-col gap-0.5 rounded-2xl border border-ink-700/80 bg-ink-850/90 p-3 sm:p-4 shadow-sm">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-muted">Mayor Ventaja</span>
          <span className="font-mono text-xl sm:text-2xl font-bold text-lime">+{stats.maxEv}%</span>
        </div>
      </div>

      {/* Barra de Control: Filtros y Modos de Vista */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-ink-700/80 pb-4">
        {/* Tabs de Filtro */}
        <div className="flex flex-wrap items-center gap-1.5 p-1 rounded-2xl bg-ink-900 border border-ink-700/60">
          <button
            type="button"
            onClick={() => setFilter('value')}
            className={`flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-semibold transition-all ${
              filter === 'value'
                ? 'bg-lime text-ink-950 shadow-sm font-bold'
                : 'text-fg-2 hover:text-fg hover:bg-ink-800'
            }`}
          >
            <span>⚡ Con Ventaja (+EV)</span>
            <span className={`px-1.5 py-0.2 rounded-full text-[10px] font-mono ${filter === 'value' ? 'bg-ink-950/20 text-ink-950' : 'bg-ink-750 text-muted'}`}>
              {stats.value}
            </span>
          </button>

          <button
            type="button"
            onClick={() => setFilter('recommended')}
            className={`flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-semibold transition-all ${
              filter === 'recommended'
                ? 'bg-lime text-ink-950 shadow-sm font-bold'
                : 'text-fg-2 hover:text-fg hover:bg-ink-800'
            }`}
          >
            <span>★ Recomendados</span>
            <span className={`px-1.5 py-0.2 rounded-full text-[10px] font-mono ${filter === 'recommended' ? 'bg-ink-950/20 text-ink-950' : 'bg-ink-750 text-muted'}`}>
              {stats.recommended}
            </span>
          </button>

          <button
            type="button"
            onClick={() => setFilter('all')}
            className={`flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-semibold transition-all ${
              filter === 'all'
                ? 'bg-ink-700 text-fg shadow-sm font-bold'
                : 'text-fg-2 hover:text-fg hover:bg-ink-800'
            }`}
          >
            <span>Todos</span>
            <span className={`px-1.5 py-0.2 rounded-full text-[10px] font-mono ${filter === 'all' ? 'bg-ink-600 text-fg' : 'bg-ink-750 text-muted'}`}>
              {stats.total}
            </span>
          </button>

          <button
            type="button"
            onClick={() => setFilter('settled')}
            className={`flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-semibold transition-all ${
              filter === 'settled'
                ? 'bg-ink-700 text-fg shadow-sm font-bold'
                : 'text-fg-2 hover:text-fg hover:bg-ink-800'
            }`}
          >
            <span>Finalizados</span>
          </button>
        </div>

        {/* Buscador y Toggle de Vista (Cards / Table) */}
        <div className="flex items-center gap-2.5">
          <div className="relative flex-1 md:w-56">
            <input
              type="text"
              placeholder={scope === 'nba_players' ? 'Buscar jugador o equipo...' : 'Buscar equipo o liga...'}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-xl border border-ink-600 bg-ink-900/90 px-3.5 py-1.5 text-xs text-fg placeholder:text-muted focus:border-lime focus:outline-none focus:ring-1 focus:ring-lime"
            />
            {search && (
              <button
                type="button"
                onClick={() => setSearch('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted hover:text-fg text-xs"
              >
                ✕
              </button>
            )}
          </div>

          <div className="flex items-center rounded-xl bg-ink-900 border border-ink-700/60 p-0.5">
            <button
              type="button"
              onClick={() => setViewMode('cards')}
              title="Vista de Tarjetas Visuales"
              className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-all ${
                viewMode === 'cards' ? 'bg-ink-700 text-fg shadow-sm' : 'text-muted hover:text-fg-2'
              }`}
            >
              Tarjetas
            </button>
            <button
              type="button"
              onClick={() => setViewMode('table')}
              title="Vista de Tabla Condensada"
              className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-all ${
                viewMode === 'table' ? 'bg-ink-700 text-fg shadow-sm' : 'text-muted hover:text-fg-2'
              }`}
            >
              Tabla
            </button>
          </div>
        </div>
      </div>

      {/* Lista Vacía con este filtro */}
      {activeCount === 0 && (
        <div className="flex flex-col items-center justify-center rounded-3xl border border-dashed border-ink-600 bg-ink-850/60 p-10 text-center">
          <div className="flex size-12 items-center justify-center rounded-2xl bg-ink-800 text-faint mb-3">
            <Icon name="trend" size={24} />
          </div>
          <h4 className="m-0 font-display text-base font-bold text-fg">No hay partidos con el filtro seleccionado</h4>
          <p className="mt-1 mb-4 text-xs text-muted max-w-md">
            {filter === 'value'
              ? 'Actualmente ningún mercado de este día supera el umbral de valor (+EV). Puedes cambiar a "Todos" para ver el calendario completo de análisis.'
              : 'Prueba buscando con otro término o limpiando los filtros.'}
          </p>
          <button
            type="button"
            onClick={() => { setFilter('all'); setSearch('') }}
            className="rounded-xl bg-ink-700 px-4 py-2 text-xs font-semibold text-fg hover:bg-ink-600 transition-colors"
          >
            Ver todos los partidos ({matches.length})
          </button>
        </div>
      )}

      {/* MODO 1: TARJETAS VISUALES MODERNAS */}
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
            const bookmaker = ana?.bookmaker ?? null
            const market = ana?.market ?? ''
            const selection = ana?.selection ?? ''
            const validation = ana?.validation ?? 'SIN_VALIDAR'
            const hasAdvantage = ev > 0

            return (
              <div
                key={m.match_id}
                className={`relative flex flex-col justify-between rounded-3xl border p-5 transition-all duration-200 group ${
                  isRec
                    ? 'border-lime/50 bg-gradient-to-br from-lime/[0.07] via-ink-850 to-ink-900 shadow-[0_6px_28px_-8px_rgba(200,241,105,0.18)] hover:border-lime/70'
                    : hasAdvantage
                    ? 'border-ink-600 bg-ink-850 hover:border-ink-500 hover:shadow-md'
                    : 'border-ink-700/60 bg-ink-900/80 opacity-80 hover:opacity-100 hover:border-ink-600'
                }`}
              >
                <div className="flex flex-col gap-3.5">
                  {/* Encabezado: Hora, Liga, Estado y Badge */}
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ink-700/60 pb-3">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-fg-2 flex items-center gap-1.5 bg-ink-800 px-2.5 py-0.5 rounded-lg border border-ink-700/60">
                        <Icon name="clock" size={13} className="text-muted" />
                        {time(m.kickoff_utc)}
                      </span>
                      <span className="text-xs font-medium text-muted truncate max-w-[150px] sm:max-w-xs">{m.league}</span>
                    </div>

                    <div className="flex items-center gap-2">
                      {isRec ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-lime px-2.5 py-0.5 text-[10px] font-black text-ink-950 tracking-wider uppercase shadow-sm">
                          ★ PICK DEL DÍA
                        </span>
                      ) : hasAdvantage ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-lime/10 border border-lime/30 px-2.5 py-0.5 text-[10px] font-bold text-lime tracking-wide uppercase">
                          ⚡ VENTAJA +EV
                        </span>
                      ) : null}

                      {m.final_score && (
                        <span className="rounded-lg bg-ink-800 px-2 py-0.5 font-mono text-xs font-bold text-fg border border-ink-600">
                          FT: {m.final_score}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Nombre de Equipos */}
                  <div>
                    <h4 className="m-0 text-base sm:text-lg font-bold font-display text-fg leading-snug">
                      {m.home_team} <span className="text-faint font-normal text-xs sm:text-sm">vs</span> {m.away_team}
                    </h4>
                  </div>

                  {/* BLOQUE DESTACADO: EL PRONÓSTICO */}
                  {ana ? (
                    <div className={`flex flex-col gap-3 rounded-2xl p-4 transition-all ${
                      isRec
                        ? 'bg-lime/[0.08] border border-lime/30'
                        : hasAdvantage
                        ? 'bg-ink-800/90 border border-ink-600'
                        : 'bg-ink-800/50 border border-ink-700/60'
                    }`}>
                      {/* Cabecera del Pronóstico */}
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[11px] font-bold tracking-wider uppercase flex items-center gap-1.5 text-fg-2">
                          <span className={`size-2 rounded-full ${hasAdvantage ? (isNbaScope ? 'bg-sky' : 'bg-lime animate-pulse') : 'bg-faint'}`} />
                          {ana.player ? 'Línea de Jugador' : 'Pronóstico Principal'}
                        </span>

                        {isSettled && (
                          <div>
                            {won === true && (
                              <span className="inline-flex items-center gap-1 rounded-full bg-win/20 border border-win/40 px-2.5 py-0.5 text-xs font-bold text-win">
                                <Icon name="check" size={13} /> Acertado (+{(odds - 1).toFixed(2)}u)
                              </span>
                            )}
                            {won === false && (
                              <span className="inline-flex items-center gap-1 rounded-full bg-loss/20 border border-loss/40 px-2.5 py-0.5 text-xs font-bold text-loss">
                                <Icon name="x" size={13} /> Fallado (-1.00u)
                              </span>
                            )}
                            {won === null && (
                              <span className="text-xs text-muted">Liquidando...</span>
                            )}
                          </div>
                        )}
                      </div>

                      {/* Texto del Pronóstico en GRANDE y NÍTIDO */}
                      <div className="flex flex-col gap-0.5">
                        {ana.player && (
                          <span className="text-xs font-bold uppercase tracking-wider text-muted">
                            {ana.player}
                          </span>
                        )}
                        <p className="m-0 font-display text-lg sm:text-xl font-black text-fg leading-snug">
                          <span className={hasAdvantage ? (isNbaScope ? 'text-sky' : 'text-lime') : 'text-fg'}>
                            {formatSelection(market, selection, teams)}
                          </span>
                        </p>
                        {!ana.player && (
                          <span className="text-xs text-muted">
                            {formatMarket(market)}
                          </span>
                        )}
                      </div>

                      {/* Pills de Métricas Clave: Cuota, Casa y EV */}
                      <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-ink-700/60">
                        {/* Pill Cuota */}
                        <div className="flex items-baseline gap-1.5 rounded-xl bg-ink-900 border border-ink-700 px-3 py-1.5">
                          <span className="text-[11px] text-muted font-medium">Cuota</span>
                          <span className="font-mono text-base font-black text-fg">{odds.toFixed(2)}</span>
                          {bookmaker && (
                            <span className="text-[10px] text-faint ml-0.5 truncate max-w-[80px]">
                              {bookmaker}
                            </span>
                          )}
                        </div>

                        {/* Pill EV */}
                        <div className={`flex items-baseline gap-1.5 rounded-xl px-3 py-1.5 border font-mono ${
                          ev > 0
                            ? 'bg-lime/10 border-lime/30 text-lime font-bold'
                            : 'bg-ink-900 border-ink-700 text-faint'
                        }`}>
                          <span className="text-[11px] font-sans font-medium opacity-80">Ventaja</span>
                          <span className="text-sm font-black">
                            {ev > 0 ? `+${(ev * 100).toFixed(1)}%` : `${(ev * 100).toFixed(1)}%`}
                          </span>
                        </div>

                        {/* Badge Validación */}
                        <span className={`inline-block rounded-lg border px-2 py-1 text-[10px] font-semibold ${VALIDATION_STYLE[validation] ?? VALIDATION_STYLE.SIN_VALIDAR}`}>
                          {validation === 'VALIDADO' ? 'Validado' : validation === 'SIN_VENTAJA' ? 'Sin ventaja' : 'Experimental'}
                        </span>
                      </div>

                      {/* Barra de Probabilidad Visual (Solo si cuota > 1) */}
                      {odds > 1 && (
                        <ProbabilityMeter
                          modelProb={modelProb}
                          impliedProb={impliedProb}
                          accentColor={isNbaScope ? 'sky' : 'lime'}
                        />
                      )}
                    </div>
                  ) : (
                    <div className="rounded-2xl border border-dashed border-ink-600 bg-ink-800/40 p-4 text-xs text-muted">
                      <span>No hay pronóstico favorable destacado para este partido en este momento.</span>
                    </div>
                  )}
                </div>

                {/* Botón inferior para abrir modal */}
                <div className="flex items-center justify-between pt-3 mt-3 border-t border-ink-700/60 text-xs text-muted">
                  <span className="text-[11px]">
                    {marketsLabel(m, scope)}
                  </span>
                  <button
                    type="button"
                    onClick={() => onOpen(m)}
                    className="flex items-center gap-1.5 font-semibold text-fg hover:text-lime transition-colors group-hover:translate-x-0.5"
                  >
                    <span>Ver todos los mercados</span>
                    <Icon name="chevronRight" size={14} />
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      )}

      {/* MODO 2: TABLA CONDENSADA ULTRA RÁPIDA */}
      {activeCount > 0 && viewMode === 'table' && (
        <div className="overflow-x-auto rounded-3xl border border-ink-600 bg-ink-850 shadow-sm">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-ink-700 bg-ink-900/80 text-[11px] font-semibold uppercase tracking-wider text-muted">
                <th className="py-3.5 pl-5 pr-3">Hora / Partido</th>
                <th className="py-3.5 px-3">Pronóstico</th>
                <th className="py-3.5 px-3 text-right">Cuota</th>
                <th className="py-3.5 px-3 text-right">Ventaja EV</th>
                <th className="py-3.5 px-3 text-center">Probabilidad</th>
                <th className="py-3.5 pr-5 text-right">Acción</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-700/60">
              {filteredMatches.map((m) => {
                const ana = getFavorable(m)
                const teams = { home: m.home_team, away: m.away_team }
                const isRec = Boolean(ana?.is_recommended || m.has_pick)
                const ev = ana?.expected_value ?? 0
                const odds = ana?.odds ?? 0
                const modelProb = ana?.model_probability ?? 0

                return (
                  <tr
                    key={m.match_id}
                    onClick={() => onOpen(m)}
                    className="cursor-pointer hover:bg-ink-800/80 transition-colors"
                  >
                    <td className="py-3.5 pl-5 pr-3">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs text-muted font-medium">{time(m.kickoff_utc)}</span>
                        {isRec && (
                          <span className="rounded bg-lime px-1.5 py-0.2 text-[9px] font-black text-ink-950 uppercase">
                            Pick
                          </span>
                        )}
                      </div>
                      <span className="font-bold text-fg block text-sm mt-0.5">
                        {m.home_team} vs {m.away_team}
                      </span>
                      <span className="text-xs text-muted">{m.league}</span>
                    </td>

                    <td className="py-3.5 px-3">
                      {ana ? (
                        <div>
                          {ana.player && (
                            <span className="text-[11px] font-bold text-muted block uppercase">
                              {ana.player}
                            </span>
                          )}
                          <span className={`font-bold ${ev > 0 ? (isNbaScope ? 'text-sky' : 'text-lime') : 'text-fg'}`}>
                            {formatSelection(ana.market, ana.selection, teams)}
                          </span>
                          <span className="text-xs text-muted block">
                            {formatMarket(ana.market)}
                          </span>
                        </div>
                      ) : (
                        <span className="text-xs text-muted italic">Sin ventaja</span>
                      )}
                    </td>

                    <td className="py-3.5 px-3 text-right">
                      {odds > 0 ? (
                        <div>
                          <span className="font-mono font-black text-base text-fg block">{odds.toFixed(2)}</span>
                          {ana?.bookmaker && <span className="text-[11px] text-muted">{ana.bookmaker}</span>}
                        </div>
                      ) : (
                        <span className="text-muted text-xs">—</span>
                      )}
                    </td>

                    <td className="py-3.5 px-3 text-right">
                      {ana ? (
                        <span className={`font-mono font-bold text-sm ${ev > 0 ? 'text-lime' : 'text-faint'}`}>
                          {ev > 0 ? `+${(ev * 100).toFixed(1)}%` : `${(ev * 100).toFixed(1)}%`}
                        </span>
                      ) : (
                        <span className="text-muted text-xs">—</span>
                      )}
                    </td>

                    <td className="py-3.5 px-3 text-center">
                      {modelProb > 0 ? (
                        <div className="flex flex-col items-center">
                          <span className="font-mono text-xs font-bold text-fg">{(modelProb * 100).toFixed(0)}%</span>
                          <div className="w-16 h-1.5 rounded-full bg-ink-700 overflow-hidden mt-1">
                            <div
                              className={`h-full ${isNbaScope ? 'bg-sky' : 'bg-lime'}`}
                              style={{ width: `${Math.min(modelProb * 100, 100)}%` }}
                            />
                          </div>
                        </div>
                      ) : (
                        <span className="text-muted text-xs">—</span>
                      )}
                    </td>

                    <td className="py-3.5 pr-5 text-right">
                      <button
                        type="button"
                        onClick={(e) => { e.stopPropagation(); onOpen(m) }}
                        className="rounded-xl border border-ink-600 bg-ink-800 px-3 py-1 text-xs font-semibold text-fg hover:border-lime hover:text-lime transition-all"
                      >
                        Ver más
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
