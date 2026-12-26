import { ApiError, getDailyCandidates, getPriceTrial, getTodaysMatches, getTopPicks, localDay } from '../api'
import { dayLabel, dayTitle, isNba, type DayOffset } from '../format'
import type { PickOfTheDay, Scope } from '../types'
import { useApi } from '../useApi'
import type { View } from '../useRoute'
import { Empty, Loading } from './BetList'
import type { MatchRef } from './MatchDetail'
import { MatchesView } from './MatchesView'
import { ViewNav } from './PageHeader'
import { PicksView } from './PicksView'
import { ResultsView } from './ResultsView'

const WHAT: Record<Scope, string> = { europa: 'picks', colombia: 'picks de Colombia', nba: 'picks de la NBA', nba_players: 'picks de jugadores' }

function emptyBody(scope: Scope, offset: DayOffset): string | undefined {
  if (offset === -1) return undefined
  if (offset === 1) return 'Las cuotas de mañana salen con «Actualizar el día», que se hace sola la primera vez que abres la página en la mañana.'
  if (isNba(scope)) return 'Betano publica las líneas en la tarde. Si ya las trajiste, es que ninguna paga más de lo justo.'
  return 'Ninguna cuota paga lo suficiente. Hoy no apostar también es una buena decisión.'
}

export function BackendError({ error }: { error: Error }) {
  return (
    <div role="alert" className="flex flex-col gap-1 rounded-2xl border border-loss/40 p-6 text-[15px]">
      <span className="font-semibold text-loss">No se pudieron cargar los datos</span>
      <span className="text-muted">{error.message}. Revisa que el backend esté encendido (start.bat).</span>
    </div>
  )
}

/** Un apartado (Europa, Colombia, NBA): picks, partidos y resultados. */
export function ScopePage({ scope, view, dayOffset, refreshKey, onView, onDay, onOpen }: {
  scope: Scope
  view: View
  dayOffset: DayOffset
  refreshKey: number
  onView: (v: View) => void
  onDay: (d: DayOffset) => void
  onOpen: (match: MatchRef, pick?: PickOfTheDay) => void
}) {
  const day = localDay(dayOffset)
  const when = dayLabel(dayOffset)
  const key = `${scope}:${day}`

  // 404 = ese día no tiene picks: no es un error.
  const picks = useApi(key, (s) => getTopPicks(day, scope, s).catch((e) => {
    if (e instanceof ApiError && e.status === 404) return []
    throw e
  }), refreshKey)
  const candidates = useApi(key, (s) => getDailyCandidates(day, scope, s).catch(() => []), refreshKey)
  const matches = useApi(key, (s) => getTodaysMatches(day, scope, s), refreshKey)
  const trial = useApi(key, (s) => (scope === 'europa' ? getPriceTrial(day, s).catch(() => null) : Promise.resolve(null)), refreshKey)

  const list = picks.data ?? []
  const extra = trial.data?.extra_lines ?? []
  const nothing = !list.length && !extra.length

  return (
    <>
      <ViewNav value={view} counts={{ picks: list.length + extra.length, partidos: matches.data?.length }} onChange={onView} />

      {view === 'picks' && (
        picks.loading || (trial.loading && !list.length) ? <Loading />
        : picks.error && !picks.data ? <BackendError error={picks.error} />
        : (
          <div className="flex flex-col gap-9">
            {nothing && (
              <Empty
                title={dayOffset === -1 ? `Ayer no hubo ${WHAT[scope]}` : `${dayTitle(dayOffset)} no hay ${WHAT[scope]}`}
                body={emptyBody(scope, dayOffset)}
                actions={[
                  ...(matches.data?.length ? [{ label: `Ver los partidos (${matches.data.length})`, onClick: () => onView('partidos') }] : []),
                  ...(dayOffset === 0
                    ? [{ label: 'Picks de mañana', onClick: () => onDay(1) }, { label: 'Resultados de ayer', onClick: () => onDay(-1) }]
                    : [{ label: 'Volver a hoy', onClick: () => onDay(0) }]),
                ]}
              />
            )}
            {!nothing && dayOffset === 1 && (
              <p className="m-0 text-sm text-muted">Adelanto con las cuotas de ahora: pueden cambiar cuando se actualicen mañana.</p>
            )}
            <PicksView scope={scope} picks={list} candidates={candidates.data ?? []} trial={trial.data} onPick={(p) => onOpen(p, p)} onExtra={(l) => onOpen(l)} />
          </div>
        )
      )}

      {view === 'partidos' && (
        matches.loading ? <Loading rows={8} />
        : matches.error && !matches.data ? <BackendError error={matches.error} />
        : <MatchesView key={key} matches={matches.data ?? []} scope={scope} when={when} onOpen={(m) => onOpen(m, list.find((p) => p.match_id === m.match_id))} />
      )}

      {view === 'resultados' && <ResultsView scope={scope} trial={trial.data} refreshKey={refreshKey} />}
    </>
  )
}
