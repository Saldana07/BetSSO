import { useCallback, useEffect, useState } from 'react'
import type { Scope } from './types'

export type Section = Scope | 'combinada' | 'plan'
export type View = 'picks' | 'partidos' | 'resultados'

export interface Route {
  section: Section
  view: View
}

const SECTIONS: readonly string[] = ['europa', 'colombia', 'nba', 'nba_players', 'combinada', 'plan']
const VIEWS: readonly string[] = ['picks', 'partidos', 'resultados']

function read(): Route {
  const q = new URLSearchParams(window.location.search)
  const section = q.get('seccion') ?? ''
  const view = q.get('vista') ?? ''
  return {
    section: SECTIONS.includes(section) ? (section as Section) : 'europa',
    view: VIEWS.includes(view) ? (view as View) : 'picks',
  }
}

/** Apartado y vista en la dirección: el botón «atrás» del navegador vuelve a lo
 *  que se estaba viendo y cada pantalla se puede guardar o compartir. */
export function useRoute(): [Route, (next: Route) => void] {
  const [route, setRoute] = useState(read)

  useEffect(() => {
    const onPop = () => setRoute(read())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  const go = useCallback((next: Route) => {
    const url = new URL(window.location.href)
    url.search = ''
    if (next.section !== 'europa') url.searchParams.set('seccion', next.section)
    if (next.view !== 'picks') url.searchParams.set('vista', next.view)
    if (url.href !== window.location.href) window.history.pushState(null, '', url)
    setRoute(next)
    window.scrollTo(0, 0)
  }, [])

  return [route, go]
}
