import { useCallback, useEffect, useState } from 'react'
import { getMatchMarkets } from './api'
import { ComboView } from './components/ComboView'
import { MatchDetail, type MatchRef } from './components/MatchDetail'
import { PageHeader } from './components/PageHeader'
import { PlanView } from './components/PlanView'
import { ScopePage } from './components/ScopePage'
import { MobileTopBar, Sidebar } from './components/Sidebar'
import { isNba, type DayOffset } from './format'
import type { PickOfTheDay, Scope } from './types'
import { useActions } from './useActions'
import { useRoute, type Section } from './useRoute'

const TITLE: Record<Section, string> = {
  europa: 'Fútbol europeo',
  colombia: 'Fútbol colombiano',
  nba: 'NBA',
  nba_players: 'NBA jugadores',
  combinada: 'Combinada',
  plan: 'Plan del día',
}

const RELOAD_MS = 5 * 60 * 1000

function App() {
  const [{ section, view }, go] = useRoute()
  const [dayOffset, setDayOffset] = useState<DayOffset>(0)
  const [selected, setSelected] = useState<{ match: MatchRef; pick?: PickOfTheDay } | null>(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const reload = useCallback(() => setRefreshKey((k) => k + 1), [])

  // La combinada se arma con lo del fútbol; el plan es de la NBA.
  const scope: Scope = section === 'combinada' ? 'europa' : section === 'plan' ? 'nba' : section
  const actions = useActions(scope, reload, isNba(scope))
  const goSection = (s: Section) => go({ section: s, view: 'picks' })

  // Relee la base de datos cada 5 minutos (no gasta consultas). Con la pestaña
  // oculta espera, y se pone al día al volver.
  useEffect(() => {
    let last = Date.now()
    const tick = () => {
      if (document.visibilityState !== 'visible' || Date.now() - last < RELOAD_MS) return
      last = Date.now()
      reload()
    }
    const id = window.setInterval(tick, 30_000)
    document.addEventListener('visibilitychange', tick)
    return () => {
      window.clearInterval(id)
      document.removeEventListener('visibilitychange', tick)
    }
  }, [reload])

  // Enlace directo a un partido: ?match=ID abre su análisis.
  useEffect(() => {
    const id = Number(new URLSearchParams(window.location.search).get('match'))
    if (!id) return
    const ctrl = new AbortController()
    getMatchMarkets(id, 'europa', ctrl.signal).then((match) => setSelected({ match })).catch(() => undefined)
    return () => ctrl.abort()
  }, [])

  return (
    <div className="min-h-dvh lg:flex">
      <Sidebar section={section} onSection={goSection} />
      <div className="min-w-0 flex-1">
        <MobileTopBar section={section} onSection={goSection} />
        <main className="mx-auto flex max-w-5xl flex-col gap-7 px-4 py-6 sm:px-8 lg:py-9">
          <PageHeader title={TITLE[section]} dayOffset={dayOffset} onDay={setDayOffset} scope={scope} actions={actions} onReload={reload} />
          {section === 'plan' ? (
            <PlanView dayOffset={dayOffset} refreshKey={refreshKey} onFreshOdds={() => actions.run('nba_cuotas')} />
          ) : section === 'combinada' ? (
            <ComboView dayOffset={dayOffset} refreshKey={refreshKey} />
          ) : (
            <ScopePage
              scope={section}
              view={view}
              dayOffset={dayOffset}
              refreshKey={refreshKey}
              onView={(v) => go({ section, view: v })}
              onDay={setDayOffset}
              onOpen={(match, pick) => setSelected({ match, pick })}
            />
          )}
        </main>
      </div>
      {selected && <MatchDetail match={selected.match} pick={selected.pick} scope={scope} onClose={() => setSelected(null)} />}
    </div>
  )
}

export default App
