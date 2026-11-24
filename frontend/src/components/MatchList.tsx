import { useState, useMemo } from 'react'
import { isNba } from '../format'
import type { CardSize, DailyCandidate, MatchAnalysisSummary, MatchSummary, Scope, Validation } from '../types'
import { ConfidenceBadge } from './ConfidenceBadge'
import { Icon, type IconName } from './Icon'
import { formatMarket, formatSelection } from './MarketLabel'
import { NowOdds, ReferenceNote } from './NowOdds'

function time(iso: string): string {
  return new Date(iso).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit' })
}

/** "cuotas de hace 5 h": a partir de 3 h conviene refrescarlas antes de apostar. */
function OddsAge({ m }: { m: MatchSummary }) {
  if (!m.odds_at || new Date(m.kickoff_utc).getTime() <= Date.now()) return null
  const hours = (Date.now() - new Date(m.odds_at).getTime()) / 3_600_000
  const label = hours < 1 ? `${Math.max(1, Math.round(hours * 60))} min` : `${Math.round(hours)} h`
  return (
    <span className={`text-xs ${hours > 3 ? 'text-warn' : 'text-faint'}`} title="Las cuotas cambian: más de 3 h y conviene «Refrescar cuotas»">
      cuotas de hace {label}
    </span>
  )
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

/** Tarjetas a la vista antes de «Ver todos». */
const FIRST_CARDS = 6

/** Ventaja real: positiva y además pasa los filtros de pick. La "mejor opción"
 *  de un partido sin ventaja suficiente trae eligible=false y su motivo. */
const hasEdge = (a: MatchAnalysisSummary | null | undefined) => Boolean(a && a.eligible !== false && a.expected_value > 0)

const SIZES: Record<CardSize, {
  grid: string; card: string; teams: string; box: string; pick: string; num: string; foot: string; kpi: string; kpiNum: string
}> = {
  compacto: {
    grid: 'md:grid-cols-2 xl:grid-cols-3',
    card: 'gap-3 rounded-2xl p-4',
    teams: 'text-base sm:text-lg',
    box: 'gap-3 rounded-xl p-3',
    pick: 'text-lg',
    num: 'text-2xl',
    foot: 'pt-3',
    kpi: 'rounded-xl px-4 py-3',
    kpiNum: 'text-xl',
  },
  normal: {
    grid: 'md:grid-cols-2',
    card: 'gap-4 rounded-3xl p-5 sm:p-6',
    teams: 'text-xl sm:text-2xl',
    box: 'gap-4 rounded-2xl p-4',
    pick: 'text-2xl',
    num: 'text-3xl',
    foot: 'pt-4',
    kpi: 'rounded-2xl p-4',
    kpiNum: 'text-2xl',
  },
}

/** Modelo contra lo que la casa exige: dos barras con etiqueta y valor (el
 *  color nunca va solo) y la diferencia en puntos. */
function ProbabilityMeter({ modelProb, impliedProb, nba, muted = false }: {
  modelProb: number
  impliedProb: number
  nba: boolean
  muted?: boolean
}) {
  const diff = modelProb - impliedProb
  const positive = diff > 0
  const fill = muted ? 'bg-fg-2/60' : `bg-gradient-to-r ${nba ? 'from-sky to-sky/60' : 'from-lime to-lime/55'}`
  const rows = [
    { label: 'Estimada', value: modelProb, bar: fill, text: 'text-fg' },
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
      <span className={`self-end font-mono text-xs font-semibold ${positive && !muted ? (nba ? 'text-sky' : 'text-lime') : 'text-faint'}`}>
        {positive ? `El modelo ve ${(diff * 100).toFixed(1)} puntos más` : `${(diff * 100).toFixed(1)} puntos`}
      </span>
    </div>
  )
}

/** Una sola barra para la tarjeta compacta: el relleno es el modelo y la marca,
 *  lo que la casa exige. Los dos valores van escritos al lado. */
function MiniMeter({ model, implied, nba, muted }: { model: number; implied: number; nba: boolean; muted: boolean }) {
  return (
    <div
      className="relative h-1.5 w-full rounded-full bg-ink-900 ring-1 ring-ink-700"
      role="meter"
      aria-label={`Estimada ${pct(model)}; la casa exige ${pct(implied)}`}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(model * 100)}
    >
      <div
        className={`h-full rounded-full ${muted ? 'bg-fg-2/60' : nba ? 'bg-sky' : 'bg-lime'}`}
        style={{ width: `${Math.min(Math.max(model * 100, 2), 100)}%` }}
      />
      <div aria-hidden="true" className="absolute -top-1 -bottom-1 w-0.5 rounded bg-fg" style={{ left: `${Math.min(implied * 100, 100)}%` }} />
    </div>
  )
}

interface LineData {
  market: string
  selection: string
  player?: string | null
  odds: number
  bookmaker?: string | null
  probability: number
  is_win?: boolean | null
}

/** Una línea para revisar: su probabilidad (del mercado o del modelo) y desde
 *  qué cuota sería rentable (1 ÷ probabilidad). */
function LineBox({ title, line, teams, nba, boxClass, source }: {
  title: string
  line: LineData
  teams: { home: string; away: string }
  nba: boolean
  boxClass: string
  source: 'mercado' | 'modelo'
}) {
  const fromModel = source === 'modelo'
  const accent = fromModel ? 'text-gold' : nba ? 'text-sky' : 'text-lime'
  return (
    <div className={`flex flex-col border bg-ink-900/70 ${fromModel ? 'border-dashed border-ink-500' : 'border-ink-600'} ${boxClass}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className={`flex items-center gap-2 text-xs font-bold tracking-[0.12em] uppercase ${fromModel ? 'text-muted' : 'text-gold'}`}>
            <span aria-hidden="true" className={`size-1.5 rotate-45 ${fromModel ? 'bg-muted' : 'bg-gold'}`} />
            {title}
          </span>
          {line.player && <span className="text-sm font-semibold text-fg-2">{line.player}</span>}
          <p className="m-0 text-lg leading-tight font-extrabold tracking-tight text-fg">{formatSelection(line.market, line.selection, teams)}</p>
          {!line.player && <span className="text-xs text-muted">{formatMarket(line.market)}</span>}
        </div>
        <div className="flex shrink-0 flex-col items-end text-right">
          <span className="text-xs text-muted">Cuota</span>
          <span className="font-mono text-2xl leading-tight font-bold text-fg">{line.odds.toFixed(2)}</span>
          {line.bookmaker && <span className="text-xs text-muted">{line.bookmaker}</span>}
        </div>
      </div>
      <div className="flex flex-col gap-2 border-t border-ink-700 pt-3">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <span className="text-xs text-muted">
            Probabilidad{fromModel ? ' (modelo)' : ''} <span className={`font-mono text-base font-bold ${accent}`}>{pct(line.probability)}</span>
          </span>
          <span className="font-mono text-xs text-muted">
            rentable desde <span className="font-semibold text-fg">{(1 / line.probability).toFixed(2)}</span>
          </span>
        </div>
        <MiniMeter model={line.probability} implied={1 / line.odds} nba={nba} muted={fromModel} />
      </div>
      {line.is_win != null && (
        <span className={`flex items-center gap-1.5 self-start rounded-full border px-3 py-1 text-xs font-bold ${
          line.is_win ? 'border-win/40 bg-win/10 text-win' : 'border-loss/40 bg-loss/10 text-loss'
        }`}>
          <Icon name={line.is_win ? 'check' : 'x'} size={13} strokeWidth={2.4} />
          {line.is_win ? 'Se dio' : 'No se dio'}
        </span>
      )}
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
  size = 'compacto',
  onOpen,
}: {
  matches: MatchSummary[]
  scope: Scope
  when: string
  size?: CardSize
  onOpen: (m: MatchSummary) => void
}) {
  const sz = SIZES[size]
  const [filter, setFilter] = useState<FilterOption>('all')
  const [expanded, setExpanded] = useState(false)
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
      if (fav && hasEdge(fav)) {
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
      avgOdds: valueMatches > 0 ? (totalOdds / valueMatches).toFixed(2) : '—',
      maxEv: maxEv > 0 ? `+${(maxEv * 100).toFixed(1)}%` : '—',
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
        return hasEdge(fav)
      }
      if (filter === 'settled') {
        return Boolean(fav?.is_settled || m.status === 'FINISHED')
      }
      return true
    })

    // "Todos" va por hora: los picks ya están arriba, aquí no se repiten de primeros.
    if (filter === 'all') return [...list].sort((a, b) => new Date(a.kickoff_utc).getTime() - new Date(b.kickoff_utc).getTime())
    return [...list].sort((a, b) => {
      const favA = getFavorable(a)
      const favB = getFavorable(b)
      const recA = Boolean(a.has_pick || favA?.is_recommended)
      const recB = Boolean(b.has_pick || favB?.is_recommended)
      if (recA !== recB) return recA ? -1 : 1
      const edgeA = hasEdge(favA)
      if (edgeA !== hasEdge(favB)) return edgeA ? -1 : 1
      const evA = favA?.expected_value ?? -1
      const evB = favB?.expected_value ?? -1
      if (Math.abs(evA - evB) > 0.001) return evB - evA
      return new Date(a.kickoff_utc).getTime() - new Date(b.kickoff_utc).getTime()
    })
  }, [matches, filter, search])

  // Si no hay partidos con valor pero sí partidos en total, cae al filtro general
  const activeCount = filteredMatches.length
  const shown = expanded ? filteredMatches : filteredMatches.slice(0, FIRST_CARDS)

  return (
    <section aria-label={`Partidos de ${when}`} className="flex flex-col gap-5">
      {/* Resumen del día */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: 'Analizados', value: String(stats.total), tone: 'text-fg' },
          { label: 'Con ventaja (+EV)', value: String(stats.value), tone: 'text-lime' },
          { label: 'Cuota promedio', value: stats.avgOdds, tone: 'text-fg' },
          { label: 'Mayor ventaja', value: stats.maxEv, tone: 'text-lime neon-text' },
        ].map((k) => (
          <div key={k.label} className={`cyber-card flex flex-col gap-1 ${sz.kpi}`}>
            <span className="text-xs font-semibold tracking-wider text-muted uppercase">{k.label}</span>
            <span className={`font-mono font-bold ${sz.kpiNum} ${k.tone}`}>{k.value}</span>
          </div>
        ))}
      </div>

      {/* Filtros, búsqueda y vista */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div role="group" aria-label="Filtrar partidos" className="scroll-row flex max-w-full gap-1 rounded-2xl border border-ink-600 bg-ink-900 p-1.5 *:flex-none">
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
        <div className={`grid gap-4 ${sz.grid}`}>
          {shown.map((m) => {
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
            const hasAdvantage = hasEdge(ana)
            // La mejor opción del partido, pero no pasa los filtros de pick.
            const notEligible = ana?.eligible === false
            const accentText = isNbaScope ? 'text-sky' : 'text-lime'
            const dense = size === 'compacto'
            // La más probable según las casas con cuota de 1.50 a 2.00 (el backend ya filtra el rango).
            const likelyLine = m.likely?.[0] ?? null
            const label = ana && (
              <span className={`flex items-center gap-2 text-xs font-bold tracking-[0.14em] uppercase ${notEligible ? 'text-muted' : 'text-gold'}`}>
                <span aria-hidden="true" className={`size-1.5 rotate-45 ${notEligible ? 'bg-muted' : 'bg-gold'}`} />
                {notEligible ? 'Mejor opción del mercado' : ana.player ? 'Línea de jugador' : 'Pronóstico principal'}
              </span>
            )
            const result = isSettled && won != null && (
              <span className={`flex items-center gap-1.5 self-start rounded-full border px-3 py-1 text-xs font-bold ${
                won ? 'border-win/40 bg-win/10 text-win' : 'border-loss/40 bg-loss/10 text-loss'
              }`}>
                <Icon name={won ? 'check' : 'x'} size={13} strokeWidth={2.4} />
                {won ? `Acertado +${(odds - 1).toFixed(2)} u` : 'Fallado −1 u'}
              </span>
            )

            return (
              <article
                key={m.match_id}
                aria-label={`${m.home_team} contra ${m.away_team}`}
                className={`deferred-card flex flex-col transition-shadow duration-200 hover:shadow-[0_12px_40px_-12px_rgba(0,0,0,0.8)] ${sz.card} ${
                  isRec ? 'cyber-card-pick' : hasAdvantage ? 'cyber-card-value' : 'cyber-card'
                }`}
              >
                {/* Hora, liga y etiqueta */}
                <div className="flex flex-wrap items-center gap-2">
                  <span className="flex items-center gap-1.5 rounded-lg border border-ink-600 bg-ink-900 px-2.5 py-1 font-mono text-xs font-semibold text-fg-2">
                    <Icon name="clock" size={13} className="text-muted" />
                    {time(m.kickoff_utc)}
                  </span>
                  <span className="min-w-24 flex-1 truncate text-sm text-muted">{m.league}</span>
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
                {dense ? (
                  <h4 className={`m-0 leading-snug font-extrabold tracking-tight text-fg ${sz.teams}`}>
                    {m.home_team} <span className="text-xs font-semibold tracking-widest text-faint uppercase">vs</span> {m.away_team}
                  </h4>
                ) : (
                  <h4 className={`m-0 flex flex-col gap-0.5 leading-tight font-extrabold tracking-tight text-fg ${sz.teams}`}>
                    <span>{m.home_team}</span>
                    <span className="flex items-center gap-2">
                      <span className="text-xs font-semibold tracking-widest text-faint uppercase">vs</span>
                      {m.away_team}
                    </span>
                  </h4>
                )}

                {!isRec && !hasAdvantage && (likelyLine || ana?.model_view) ? (
                  <div className="flex flex-col gap-2">
                    {likelyLine && (
                      <LineBox title="Más probable según el mercado" line={likelyLine} teams={teams} nba={isNbaScope} boxClass={sz.box} source="mercado" />
                    )}
                    {ana?.model_view && (
                      <LineBox title="Más probable según el modelo" line={ana.model_view} teams={teams} nba={isNbaScope} boxClass={sz.box} source="modelo" />
                    )}
                  </div>
                ) : ana ? (
                  <div className={`flex flex-col border border-ink-600 bg-ink-900/70 ${sz.box}`}>
                    {dense ? (
                      <>
                        {/* Pronóstico y cuota en una fila */}
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex min-w-0 flex-col gap-0.5">
                            {label}
                            {ana.player && <span className="text-sm font-semibold text-fg-2">{ana.player}</span>}
                            <p className={`m-0 leading-tight font-extrabold tracking-tight ${sz.pick} ${notEligible ? 'text-fg-2' : 'text-fg'}`}>
                              {formatSelection(ana.market, ana.selection, teams)}
                            </p>
                            {!ana.player && <span className="text-xs text-muted">{formatMarket(ana.market)}</span>}
                          </div>
                          <div className="flex shrink-0 flex-col items-end text-right">
                            <span className="text-xs text-muted">Cuota</span>
                            <span className={`font-mono leading-tight font-bold ${sz.num} ${notEligible ? 'text-fg-2' : 'text-fg'}`}>{odds.toFixed(2)}</span>
                            {ana.bookmaker && <span className="text-xs text-muted">{ana.bookmaker}</span>}
                          </div>
                        </div>

                        {/* Ventaja y modelo contra casa en una barra */}
                        <div className={`flex flex-col gap-2 border-t border-ink-700 ${sz.foot}`}>
                          <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                            <span className="text-xs text-muted">
                              Ventaja{' '}
                              <span className={`font-mono text-base font-bold ${hasAdvantage ? `${accentText} neon-text` : 'text-faint'}`}>{signedPct(ev)}</span>
                            </span>
                            {odds > 1 && (
                              <span className="font-mono text-xs text-muted">
                                Estimada <span className="font-semibold text-fg">{pct(modelProb)}</span> · Casa{' '}
                                <span className="font-semibold text-fg-2">{pct(impliedProb)}</span>
                              </span>
                            )}
                          </div>
                          {odds > 1 && <MiniMeter model={modelProb} implied={impliedProb} nba={isNbaScope} muted={notEligible} />}
                        </div>
                        {result}
                      </>
                    ) : (
                      <>
                        {/* Pronóstico principal */}
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="flex min-w-0 flex-col gap-1">
                            {label}
                            {ana.player && <span className="text-sm font-semibold text-fg-2">{ana.player}</span>}
                            <p className={`m-0 leading-tight font-extrabold tracking-tight ${sz.pick} ${notEligible ? 'text-fg-2' : 'text-fg'}`}>
                              {formatSelection(ana.market, ana.selection, teams)}
                            </p>
                            {!ana.player && <span className="text-sm text-muted">{formatMarket(ana.market)}</span>}
                          </div>
                          {result}
                        </div>

                        {/* Cuota, ventaja y validación */}
                        <div className={`grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-3 border-t border-ink-700 ${sz.foot}`}>
                          <div className="flex flex-col gap-0.5">
                            <span className="text-xs font-medium text-muted">Cuota{ana.bookmaker ? ` · ${ana.bookmaker}` : ''}</span>
                            <span className={`font-mono font-bold ${sz.num} ${notEligible ? 'text-fg-2' : 'text-fg'}`}>{odds.toFixed(2)}</span>
                          </div>
                          <div className="flex flex-col items-end gap-0.5 text-right">
                            <span className="text-xs font-medium text-muted">Ventaja</span>
                            <span className={`font-mono font-bold ${sz.num} ${hasAdvantage ? `${accentText} neon-text` : 'text-faint'}`}>
                              {signedPct(ev)}
                            </span>
                          </div>
                        </div>

                        {odds > 1 && <ProbabilityMeter modelProb={modelProb} impliedProb={impliedProb} nba={isNbaScope} muted={notEligible} />}
                      </>
                    )}

                    {ana.reference_only && !ana.is_settled && (
                      <ReferenceNote bookmaker={ana.bookmaker} min={modelProb > 0 ? Math.ceil((1.02 / modelProb) * 100) / 100 : null} />
                    )}
                    {!ana.is_settled && (
                      <NowOdds issued={odds} current={ana.current_odds} at={ana.current_odds_at} gone={ana.line_gone}
                               min={modelProb > 0 ? Math.ceil((1.02 / modelProb) * 100) / 100 : null} bookmaker={ana.bookmaker} />
                    )}
                    {notEligible ? (
                      <>
                        {ana.reason && (
                          <p className="m-0 flex items-start gap-2 text-xs leading-relaxed text-muted">
                            <Icon name="alert" size={14} className="mt-px shrink-0 text-faint" />
                            <span>{ana.reason}.</span>
                          </p>
                        )}
                        {ana.model_view && (
                          <div className="flex flex-col gap-0.5 rounded-lg border border-dashed border-ink-500 px-3 py-2 text-xs text-muted">
                            <span className="font-semibold tracking-wide uppercase">Según el modelo solo · sin validar</span>
                            <span className="text-sm text-fg-2">
                              {ana.model_view.player && `${ana.model_view.player} · `}
                              {formatSelection(ana.model_view.market, ana.model_view.selection, teams)}
                              <span className="font-mono">
                                {' '}· {ana.model_view.odds.toFixed(2)}
                                {ana.model_view.bookmaker ? ` ${ana.model_view.bookmaker}` : ''} · modelo {pct(ana.model_view.probability)} ·{' '}
                                {signedPct(ana.model_view.expected_value)}
                              </span>
                            </span>
                          </div>
                        )}
                      </>
                    ) : (
                      <span className={`self-start rounded-lg border px-2.5 py-1 text-xs font-semibold ${validation.className}`}>
                        {validation.label}
                      </span>
                    )}
                  </div>
                ) : (
                  <div className="rounded-2xl border border-dashed border-ink-500 bg-ink-900/60 p-4 text-sm text-muted">
                    {m.n_markets > 0
                      ? isNbaScope
                        ? 'Betano y Bwin aún no publican cuotas de este partido. Se traen con «Cuotas Betano / Pinnacle (NBA)», mejor en la tarde (gasta la cuota de baloncesto, aparte).'
                        : 'Tus casas (Betano, Bwin) no tienen cuotas de este partido todavía, o las que hay no están en el rango 1.50–2.00.'
                      : 'Todavía no hay cuotas de este partido.'}
                  </div>
                )}

                {/* Ver todos los mercados */}
                <div className={`mt-auto flex items-center justify-between gap-3 border-t border-ink-700 ${sz.foot}`}>
                  <span className="flex flex-col">
                    <span className="text-sm text-muted">{marketsLabel(m, scope)}</span>
                    <OddsAge m={m} />
                  </span>
                  <button
                    type="button"
                    onClick={() => onOpen(m)}
                    aria-label={`Ver todos los mercados de ${m.home_team} contra ${m.away_team}`}
                    className="group flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border border-ink-500 bg-ink-850 px-4 text-sm font-semibold text-fg transition-colors duration-200 hover:border-lime hover:text-lime"
                  >
                    {dense ? 'Ver mercados' : 'Ver todos los mercados'}
                    <Icon name="arrowRight" size={16} className="transition-transform duration-200 group-hover:translate-x-0.5" />
                  </button>
                </div>
              </article>
            )
          })}
        </div>
      )}

      {/* Tabla condensada */}
      {activeCount > shown.length && viewMode === 'cards' && (
        <button
          type="button"
          onClick={() => setExpanded(true)}
          className="min-h-12 cursor-pointer rounded-2xl border border-ink-500 text-sm font-semibold text-fg transition-colors hover:border-lime hover:text-lime"
        >
          Ver los {activeCount} partidos
        </button>
      )}
      {activeCount > 0 && viewMode === 'table' && (
        <div className="cyber-card overflow-x-auto rounded-3xl">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-ink-700 text-xs font-semibold tracking-wider text-muted uppercase">
                <th className="py-3.5 pr-3 pl-5">Hora / partido</th>
                <th className="px-3 py-3.5">Pronóstico</th>
                <th className="px-3 py-3.5 text-right">Cuota</th>
                <th className="px-3 py-3.5 text-right">Ventaja</th>
                <th className="px-3 py-3.5 text-center">Estimada</th>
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
                          <span className={`font-bold ${ana.eligible === false ? 'text-fg-2' : 'text-fg'}`}>{formatSelection(ana.market, ana.selection, teams)}</span>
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
                        <span className={`font-mono text-sm font-bold ${hasEdge(ana) ? (isNbaScope ? 'text-sky' : 'text-lime') : 'text-faint'}`}>{signedPct(ev)}</span>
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
