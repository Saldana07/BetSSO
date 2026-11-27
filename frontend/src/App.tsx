import { useCallback, useEffect, useState } from 'react'
import {
  ApiError,
  getColombiaStatus,
  getCombo,
  getDailyCandidates,
  getMatchMarkets,
  getModelVsMarket,
  getNbaStatus,
  getPerformance,
  getTodaysMatches,
  getTopPicks,
  localDay,
} from './api'
import { ActionBar } from './components/ActionBar'
import { ComboView } from './components/ComboView'
import { PlanView } from './components/PlanView'
import { CardSizeToggle, ConfidenceFilter, DayTabs } from './components/Controls'
import { Icon } from './components/Icon'
import { MatchDetail, type MatchRef } from './components/MatchDetail'
import { CandidatesTable, MatchList } from './components/MatchList'
import { ModelVsMarket } from './components/ModelVsMarket'
import { PickTicket } from './components/PickTicket'
import { LikelyList } from './components/LikelyList'
import { ModelLinesCard } from './components/ModelLinesCard'
import { PriceTrial } from './components/PriceTrial'
import { ExtraTrial } from './components/ExtraTrial'
import { RealOddsCard } from './components/RealOddsCard'
import { EmptyPicks } from './components/PicksExtras'
import { ColombiaCard, NbaDataCard, NbaPropsValidationCard, NbaSeasonCard, NbaValidationCard } from './components/Sections'
import { MobileTopBar, Sidebar, type SectionMeta } from './components/Sidebar'
import { CounterCard, KpiStrip } from './components/Stats'
import type {
  CardSize,
  ColombiaStatus,
  ConfidenceLevel,
  DailyCandidate,
  MatchSummary,
  ModelVsMarket as ModelVsMarketData,
  NbaStatus,
  Performance,
  PickOfTheDay,
  Scope,
} from './types'
import { useActions } from './useActions'
import { OddsRangePanel } from './components/OddsRangePanel'
import { dayDate, dayLabel, dayTitle, isNba, type DayOffset } from './format'

type PicksState =
  | { status: 'loading' }
  | { status: 'empty' }
  | { status: 'error'; message: string }
  | { status: 'ready'; picks: PickOfTheDay[] }

type Selected = { match: MatchRef; pick?: PickOfTheDay }

const SCOPES: Scope[] = ['europa', 'colombia', 'nba', 'nba_players']

const EYEBROW: Record<Scope, string> = {
  europa: 'Fútbol europeo',
  colombia: 'Fútbol colombiano · contador propio',
  nba: 'NBA · experimental · contador propio',
  nba_players: 'NBA · jugadores · a prueba, contador propio',
}

const PICKS_HEADING: Record<Scope, string> = { europa: 'Picks', colombia: 'Picks Colombia', nba: 'Picks NBA', nba_players: 'Picks de jugadores' }

function emptyTitle(scope: Scope, offset: DayOffset, minConfidence: ConfidenceLevel | null): string {
  const when = dayLabel(offset)
  if (minConfidence) return `No hay picks con confianza ${minConfidence.toLowerCase()} o mayor ${when}`
  const day = dayTitle(offset)
  if (offset === -1) return scope === 'europa' ? 'Ayer no hubo apuesta segura' : 'Ayer no hubo picks'
  if (scope === 'colombia') return `${day} no hay picks colombianos`
  if (scope === 'nba') return `${day} no hay picks de la NBA`
  if (scope === 'nba_players') return `${day} no hay picks de jugadores`
  return `${day} no hay apuesta segura`
}

function emptyBody(scope: Scope, offset: DayOffset, minConfidence: ConfidenceLevel | null): string {
  if (minConfidence) return 'Prueba bajando el filtro de confianza, o vuelve cuando haya más mercados con backtest validado.'
  if (scope === 'nba_players')
    return 'Un pick de jugador necesita que Betano o Bwin paguen más de lo justo por una línea de puntos, rebotes, asistencias o triples. Las casas publican esas líneas el mismo día del partido: «Cuotas Betano / Pinnacle» las trae.'
  if (scope === 'nba')
    return 'Un pick de la NBA necesita que Betano o Bwin paguen más de lo justo (con «Cuotas Betano / Pinnacle»). Si no hay, es que el mercado está bien puesto: en la NBA pasa casi siempre.'
  if (offset === 1)
    return 'Las cuotas de mañana aún no están o ningún mercado validado tiene ventaja. Se traen con «Actualizar el día», que se hace sola la primera vez que abres la página cada mañana.'
  return `Ningún partido de ${dayLabel(offset)} tiene equipos con historial suficiente y una cuota con ventaja creíble. El sistema prefiere no recomendar antes que recomendar a ciegas. Abajo están todos los partidos que analizó.`
}

function App() {
  const [scope, setScope] = useState<Scope>(() => {
    const s = new URLSearchParams(window.location.search).get('seccion')
    return s === 'colombia' || s === 'nba' || s === 'nba_players' ? s : 'europa'
  })
  // Combinada recomendada: apartado aparte (modelo de forma, contador propio).
  const [comboView, setComboView] = useState(() => new URLSearchParams(window.location.search).get('seccion') === 'combinada')
  const [comboCount, setComboCount] = useState<number | null>(null)
  // Plan del día: presupuesto diario repartido entre los picks (apartado aparte).
  const [planView, setPlanView] = useState(() => new URLSearchParams(window.location.search).get('seccion') === 'plan')
  const [colombiaStatus, setColombiaStatus] = useState<ColombiaStatus | null>(null)
  const [nbaStatus, setNbaStatus] = useState<NbaStatus | null>(null)
  const [minConfidence, setMinConfidence] = useState<ConfidenceLevel | null>(null)
  const [dayOffset, setDayOffset] = useState<DayOffset>(0)
  const [picksState, setPicksState] = useState<PicksState>({ status: 'loading' })
  const [candidates, setCandidates] = useState<DailyCandidate[]>([])
  const [matches, setMatches] = useState<MatchSummary[]>([])
  const [performances, setPerformances] = useState<Record<Scope, Performance | null>>({
    europa: null,
    colombia: null,
    nba: null,
    nba_players: null,
  })
  const [modelVsMarket, setModelVsMarket] = useState<ModelVsMarketData | null>(null)
  const [selected, setSelected] = useState<Selected | null>(null)
  const [refreshKey, setRefreshKey] = useState(0)
  // Tamaño de las tarjetas: preferencia de este navegador (compacto por defecto).
  const [cardSize, setCardSize] = useState<CardSize>(() => {
    try {
      return localStorage.getItem('tamanoTarjetas') === 'normal' ? 'normal' : 'compacto'
    } catch {
      return 'compacto'
    }
  })
  const changeCardSize = (v: CardSize) => {
    setCardSize(v)
    try {
      localStorage.setItem('tamanoTarjetas', v)
    } catch {
      // Sin almacenamiento (modo privado): vale solo para esta visita.
    }
  }

  // Estable: los efectos de las acciones la usan (una función nueva en cada
  // render los relanzaría).
  const reload = useCallback(() => setRefreshKey((k) => k + 1), [])
  const actions = useActions(scope, reload, isNba(scope) || planView)

  const day = localDay(dayOffset)
  const when = dayLabel(dayOffset)
  // En Colombia y la NBA todos los picks son experimentales (confianza baja):
  // el filtro de confianza solo tiene sentido en Europa.
  const confidence = scope === 'europa' ? minConfidence ?? undefined : undefined

  useEffect(() => {
    setPicksState({ status: 'loading' })

    getTopPicks(confidence, day, scope)
      .then((picks) => setPicksState({ status: 'ready', picks }))
      .catch((err) => {
        if (err instanceof ApiError && err.status === 404) {
          setPicksState({ status: 'empty' })
        } else {
          setPicksState({ status: 'error', message: err.message ?? 'No se pudo conectar con la API' })
        }
      })

    getDailyCandidates(confidence, day, scope)
      .then(setCandidates)
      .catch(() => setCandidates([]))

    // Los tres contadores: el lateral muestra el de cada apartado.
    Promise.all(SCOPES.map((s) => getPerformance(s).catch(() => null))).then(([europa, colombia, nba, nba_players]) =>
      setPerformances({ europa, colombia, nba, nba_players }),
    )

    getModelVsMarket(scope)
      .then(setModelVsMarket)
      .catch(() => setModelVsMarket(null))

    getColombiaStatus()
      .then(setColombiaStatus)
      .catch(() => setColombiaStatus(null))
    getNbaStatus()
      .then(setNbaStatus)
      .catch(() => setNbaStatus(null))

    getTodaysMatches(day, scope)
      .then(setMatches)
      .catch(() => setMatches([]))

  }, [refreshKey, confidence, day, dayOffset, scope])

  useEffect(() => {
    getCombo()
      .then((c) => setComboCount(c.performance.settled))
      .catch(() => setComboCount(null))
  }, [refreshKey])

  const openPlan = () => {
    setPlanView(true)
    setComboView(false)
    const url = new URL(window.location.href)
    url.searchParams.set('seccion', 'plan')
    window.history.replaceState(null, '', url)
  }

  const openCombo = () => {
    setComboView(true)
    setPlanView(false)
    const url = new URL(window.location.href)
    url.searchParams.set('seccion', 'combinada')
    window.history.replaceState(null, '', url)
  }

  const changeScope = (next: Scope) => {
    setScope(next)
    setComboView(false)
    setPlanView(false)
    const url = new URL(window.location.href)
    if (next === 'europa') url.searchParams.delete('seccion')
    else url.searchParams.set('seccion', next)
    window.history.replaceState(null, '', url)
  }

  // Relectura periódica de la base de datos (no gasta consultas a la API): por
  // si una acción se lanzó desde otra pestaña o desde daily.bat.
  useEffect(() => {
    const id = window.setInterval(reload, 5 * 60 * 1000)
    return () => window.clearInterval(id)
  }, [reload])

  // Enlace directo a un partido: ?match=ID abre su análisis (compartible).
  useEffect(() => {
    const id = Number(new URLSearchParams(window.location.search).get('match'))
    if (!id) return
    getMatchMarkets(id)
      .then((m) => setSelected({ match: { match_id: m.match_id, home_team: m.home_team, away_team: m.away_team, league: m.league, kickoff_utc: m.kickoff_utc } }))
      .catch(() => undefined)
  }, [])

  const openPick = (pick: PickOfTheDay) => setSelected({ match: pick, pick })
  const openMatch = (m: MatchSummary) => {
    const pick = picksState.status === 'ready' ? picksState.picks.find((p) => p.match_id === m.match_id) : undefined
    setSelected({ match: m, pick })
  }

  const topPickKeys = new Set(
    picksState.status === 'ready' ? picksState.picks.map((p) => `${p.match_id}-${p.market}-${p.selection}`) : [],
  )
  const otherCandidates = candidates.filter((c) => !topPickKeys.has(`${c.match_id}-${c.market}-${c.selection}`))
  const perf = performances[scope]
  // Europa: lo que tiene ventaja de precio, aparte de lo que solo es muy probable.
  const allPicks = picksState.status === 'ready' ? picksState.picks : []
  const probable = allPicks.filter((p) => p.probable)
  const pickGroups: { title: string | null; note: string; tone: string; picks: PickOfTheDay[] }[] = probable.length
    ? [
        { title: 'Con ventaja', note: 'la cuota paga más de lo justo', tone: 'text-lime', picks: allPicks.filter((p) => !p.probable) },
        { title: 'Muy probables', note: 'modelo y casa de acuerdo; aciertan seguido, no siempre hay ventaja', tone: 'text-sky', picks: probable },
      ].filter((g) => g.picks.length > 0)
    : [{ title: null, note: '', tone: '', picks: allPicks }]

  const nbaStart = nbaStatus?.regular_season_start_utc
  const seasonMeta = nbaStart && !nbaStatus?.regular_season_started
    ? { text: new Date(nbaStart).toLocaleDateString('es-CO', { day: 'numeric', month: 'short' }) }
    : null
  const meta: Record<Scope, SectionMeta | null> = {
    europa: performances.europa ? { text: String(performances.europa.recommended_settled ?? performances.europa.settled_picks), mono: true } : null,
    colombia: performances.colombia ? { text: String((performances.colombia.recommended_settled ?? performances.colombia.settled_picks) + performances.colombia.pending_picks), mono: true } : null,
    nba: seasonMeta ?? (performances.nba ? { text: String(performances.nba.settled_picks), mono: true } : null),
    nba_players: seasonMeta ?? (performances.nba_players ? { text: String(performances.nba_players.settled_picks), mono: true } : null),
  }

  const emptyActions =
    dayOffset === 0
      ? [
          { label: 'Ver los picks de mañana', onClick: () => setDayOffset(1), primary: true },
          { label: 'Cómo terminaron los de ayer', onClick: () => setDayOffset(-1) },
        ]
      : [{ label: 'Volver a hoy', onClick: () => setDayOffset(0), primary: true }]

  return (
    <div className="min-h-screen bg-ink-950 bg-dots text-fg lg:flex">
      <Sidebar
        scope={scope}
        onScope={changeScope}
        meta={meta}
        status={actions.status}
        onReload={reload}
        combo={comboView}
        onCombo={openCombo}
        comboMeta={comboCount != null ? { text: String(comboCount), mono: true } : null}
        plan={planView}
        onPlan={openPlan}
      />

      <div className="min-w-0 flex-1">
        <MobileTopBar scope={scope} onScope={changeScope} status={actions.status} onReload={reload} combo={comboView} onCombo={openCombo} plan={planView} onPlan={openPlan} />

        {planView ? (
          <main className="mx-auto flex max-w-[1240px] flex-col gap-7 px-4 py-6 sm:px-8 lg:px-11 lg:py-9">
            <PlanView
              dayOffset={dayOffset}
              onDay={setDayOffset}
              refreshKey={refreshKey}
              onEvaluate={() => actions.run('nba')}
              evaluating={actions.status?.running?.action === 'nba'}
              onFreshOdds={() => actions.run('nba_cuotas')}
            >
              <ActionBar scope={scope} actions={actions} />
            </PlanView>
          </main>
        ) : comboView ? (
          <main className="mx-auto flex max-w-[1240px] flex-col gap-7 px-4 py-6 sm:px-8 lg:px-11 lg:py-9">
            <ComboView dayOffset={dayOffset} onDay={setDayOffset} refreshKey={refreshKey}>
              <ActionBar scope={scope} actions={actions} />
            </ComboView>
          </main>
        ) : (
        <main className="mx-auto flex max-w-[1240px] flex-col gap-5 px-4 py-4 sm:gap-7 sm:px-8 sm:py-6 lg:px-11 lg:py-9">
          <header className="flex flex-wrap items-end justify-between gap-4 sm:gap-5">
            <div className="flex flex-col gap-1.5">
              <span className={`text-xs font-semibold tracking-[0.14em] uppercase ${isNba(scope) ? 'text-sky' : 'text-lime'}`}>{EYEBROW[scope]}</span>
              <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
                <h1 className="m-0 font-display text-4xl leading-none font-extrabold tracking-tight sm:text-[56px]">{dayTitle(dayOffset)}</h1>
                <span className="text-[17px] text-muted">{dayDate(dayOffset)}</span>
              </div>
            </div>
            <DayTabs value={dayOffset} onChange={setDayOffset} />
          </header>

          <ActionBar scope={scope} actions={actions} />

          {/* Arriba solo los picks recomendados; debajo, todos los análisis; y lo
              demás (contador, pruebas del modelo, datos) plegado al final. */}
          <section aria-label={`${PICKS_HEADING[scope]} de ${when}`} className="flex min-w-0 flex-col gap-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="m-0 text-xl font-bold tracking-tight text-fg">
                  {PICKS_HEADING[scope]} de {when}
                </h2>
                <div className="flex max-w-full min-w-0 flex-wrap items-center gap-3">
                  {scope === 'europa' && <ConfidenceFilter value={minConfidence} onChange={setMinConfidence} />}
                  <div className="hidden sm:block">
                    <CardSizeToggle value={cardSize} onChange={changeCardSize} />
                  </div>
                </div>
              </div>

              {dayOffset === 1 && (
                <p className="m-0 text-[13px] text-faint">
                  {isNba(scope)
                    ? 'Adelanto con las líneas de ahora: se rehacen cada vez que se actualiza la NBA (las lesiones de última hora mueven mucho las líneas).'
                    : 'Adelanto con las cuotas de ahora: se rehacen cuando abras la página mañana, o con «Refrescar cuotas» antes del partido.'}
                </p>
              )}
              {dayOffset === -1 && (
                <p className="m-0 text-[13px] text-faint">
                  Lo que el sistema recomendó ayer y cómo terminó. «Verificar resultados» trae los resultados y los liquida (la API publica las
                  estadísticas ~2-3 h después del inicio).
                </p>
              )}

              {picksState.status === 'loading' && (
                <div className="flex min-h-72 items-center justify-center rounded-3xl border border-ink-600 bg-ink-850 text-sm text-muted">
                  Cargando picks de {when}...
                </div>
              )}

              {picksState.status === 'error' && (
                <div className="flex flex-col gap-2 rounded-3xl border border-loss-line bg-loss/5 p-6 text-sm">
                  <span className="flex items-center gap-2 font-semibold text-loss">
                    <Icon name="alert" />
                    No se pudo conectar con la API
                  </span>
                  <span className="text-fg-2">{picksState.message}</span>
                  <span className="text-muted">
                    Verifica que el backend esté corriendo en <code className="font-mono">http://127.0.0.1:8000</code>.
                  </span>
                </div>
              )}

              {picksState.status === 'empty' && (
                matches.length > 0 ? (
                  <div className="flex flex-col sm:flex-row items-center justify-between gap-3 rounded-2xl border border-ink-600 bg-ink-850 px-5 py-4 text-xs sm:text-sm">
                    <span className="flex items-center gap-2.5 text-fg-2">
                      <span className="flex size-6 items-center justify-center rounded-full bg-lime/10 text-lime font-bold text-xs shrink-0">i</span>
                      {scope === 'colombia'
                        ? `Hoy no hay picks con los filtros más estrictos, pero abajo tienes ${matches.length} partidos colombianos analizados con sus mejores mercados y recomendaciones señaladas.`
                        : `Hoy ningún mercado pasó el filtro ultra estricto de pick del día, pero abajo tienes ${matches.length} partidos analizados con sus mejores opciones señaladas.`}
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        const el = document.querySelector('section[aria-label^="Partidos de"]')
                        el?.scrollIntoView({ behavior: 'smooth' })
                      }}
                      className="rounded-xl bg-ink-700 px-3.5 py-1.5 text-xs font-semibold text-fg hover:bg-ink-600 transition-colors shrink-0 whitespace-nowrap"
                    >
                      Ver análisis de hoy ({matches.length})
                    </button>
                  </div>
                ) : (
                  <EmptyPicks
                    title={emptyTitle(scope, dayOffset, confidence ? minConfidence : null)}
                    body={emptyBody(scope, dayOffset, confidence ? minConfidence : null)}
                    actions={emptyActions}
                  />
                )
              )}

              {picksState.status === 'ready' &&
                pickGroups.map((g) => (
                  <div key={g.title ?? 'todos'} className="flex flex-col gap-3">
                    {g.title && (
                      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
                        <h3 className={`m-0 text-base font-bold ${g.tone}`}>{g.title}</h3>
                        <span className="text-sm text-muted">{g.note}</span>
                      </div>
                    )}
                    <div className={`grid ${cardSize === 'compacto' ? 'gap-4 md:grid-cols-2 2xl:grid-cols-3' : 'gap-5 xl:grid-cols-2'}`}>
                      {g.picks.map((pick) => {
                        const i = picksState.picks.indexOf(pick)
                        const hero = cardSize === 'normal' && i === 0
                        return (
                          <div key={`${pick.match_id}-${pick.market}-${pick.selection}`} className={hero ? 'xl:col-span-2' : ''}>
                            <PickTicket pick={pick} scope={scope} rank={i + 1} variant={hero ? 'hero' : 'compact'} onOpen={() => openPick(pick)} />
                          </div>
                        )
                      })}
                    </div>
                  </div>
                ))}
          </section>

          {scope === 'europa' && (
            <ExtraTrial
              day={day}
              when={when}
              refreshKey={refreshKey}
              onOpen={(l) =>
                setSelected({ match: { match_id: l.match_id, home_team: l.home_team, away_team: l.away_team, league: l.league, kickoff_utc: l.kickoff_utc } })
              }
            />
          )}
          {isNba(scope) && (
            <OddsRangePanel day={day} kind={scope === 'nba_players' ? 'player' : 'team'} when={when} refreshKey={refreshKey} />
          )}
          <MatchList matches={matches} scope={scope} when={when} size={cardSize} onOpen={openMatch} />
          <CandidatesTable candidates={otherCandidates} when={when} />
          {(scope === 'europa' || scope === 'colombia') && (
            <LikelyList day={day} scope={scope} when={when} refreshKey={refreshKey} />
          )}

          <details className="group rounded-3xl border border-ink-600 bg-ink-900">
            <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-3 px-6 py-4 [&::-webkit-details-marker]:hidden">
              <span className="flex items-center gap-2.5 text-sm font-semibold text-fg-2">
                <Icon name="chevronRight" size={18} className="text-faint transition-transform group-open:rotate-90" />
                Contador y pruebas del modelo
              </span>
              {perf && (
                <span className="text-xs text-faint">
                  {perf.recommended_settled ?? perf.settled_picks} {(perf.recommended_settled ?? perf.settled_picks) === 1 ? 'pick liquidado' : 'picks liquidados'}
                </span>
              )}
            </summary>
            <div className="flex flex-col gap-5 px-4 pb-6 sm:px-6">
              {isNba(scope) && <NbaSeasonCard status={nbaStatus} players={scope === 'nba_players'} />}
              {perf && perf.settled_picks > 0 ? <KpiStrip performance={perf} /> : <CounterCard scope={scope} performance={perf} />}
              <div className="grid items-start gap-5 lg:grid-cols-2">
                {scope === 'colombia' && <ColombiaCard status={colombiaStatus} />}
                {isNba(scope) && <NbaDataCard status={nbaStatus} players={scope === 'nba_players'} />}
                {modelVsMarket && <ModelVsMarket data={modelVsMarket} />}
              </div>
              <ModelLinesCard scope={scope} refreshKey={refreshKey} />
              {scope === 'europa' && <PriceTrial day={day} when={when} refreshKey={refreshKey} />}
              {(scope === 'europa' || scope === 'colombia') && <RealOddsCard scope={scope} refreshKey={refreshKey} />}
              {scope === 'nba' && <NbaValidationCard v={nbaStatus?.validation ?? null} />}
              {scope === 'nba_players' && <NbaPropsValidationCard v={nbaStatus?.props_validation ?? null} />}
            </div>
          </details>
        </main>
        )}
      </div>

      {selected && <MatchDetail match={selected.match} pick={selected.pick} scope={scope} onClose={() => setSelected(null)} />}
    </div>
  )
}

export default App
