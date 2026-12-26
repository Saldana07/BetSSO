import { useCallback, useEffect, useRef, useState } from 'react'
import { getActionEstimates, getActionStatus, launchAction } from './api'
import { isNba as isNbaScope } from './format'
import type { ActionEstimates, ActionName, ActionResult, ActionStatus, AnyActionName, Scope } from './types'

const POLL_MS = 2500
/** Por encima de esto se pide confirmación antes de gastar. */
const CONFIRM_ABOVE = 15

export const NBA_ACTIONS: ActionName[] = ['nba', 'nba_cuotas']
const NBA_ANY: AnyActionName[] = ['nba', 'nba_cuotas', 'nba_cuotas_auto']

export interface Actions {
  status: ActionStatus | null
  estimates: ActionEstimates | null
  error: string | null
  /** La última acción terminada de ESTE apartado (fútbol o NBA). */
  latest: [AnyActionName, ActionResult] | undefined
  run: (action: ActionName) => void
  /** Pregunta pendiente antes de gastar muchas consultas. */
  confirm: { text: string; accept: () => void; cancel: () => void } | null
}

/** Consultas a la API y las acciones que las gastan. Entrar a la página solo
 *  relee la base de datos; lo único que se lanza solo es la actualización del
 *  día (fútbol y NBA), UNA por día de cuota: la primera visita desde las 6:00
 *  (AUTO_UPDATE_HOUR en backend/.env) y antes de las 19:00, cuando se renueva
 *  la cuota. (La verificación de antes de la renovación la lanza el backend,
 *  no la página.) Solo se sondea el estado mientras algo corre. */
/** Cada cuánto se pregunta si toca traer cuotas NBA nuevas (lo decide el
 *  backend: partidos en las próximas 8 h con cuotas de más de una hora y
 *  consultas de baloncesto de sobra; on_demand.nba_odds_refresh_due). */
const NBA_ODDS_CHECK_MS = 5 * 60 * 1000

export function useActions(scope: Scope, onFinished: () => void, watchNbaOdds = false): Actions {
  const isNba = isNbaScope(scope)
  const [status, setStatus] = useState<ActionStatus | null>(null)
  const [estimates, setEstimates] = useState<ActionEstimates | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [asking, setAsking] = useState<{ text: string; action: ActionName } | null>(null)
  const wasRunning = useRef(false)

  const refresh = useCallback(async () => {
    try {
      const s = await getActionStatus()
      setStatus(s)
      setError(null)
      if (wasRunning.current && !s.running) {
        onFinished()
        getActionEstimates().then(setEstimates).catch(() => undefined)
      }
      wasRunning.current = !!s.running
      return s
    } catch {
      setError('No se pudo leer el estado de las consultas (¿backend apagado?).')
      return null
    }
  }, [onFinished])

  const launch = useCallback(
    async (action: ActionName, auto = false) => {
      let failure: string | null = null
      try {
        const res = await launchAction(action, auto)
        if (res.started) wasRunning.current = true
      } catch (err) {
        // La automática puede chocar con otra pestaña que ya la lanzó: no es un error.
        if (!auto) failure = err instanceof Error ? err.message : 'No se pudo lanzar la acción.'
      }
      await refresh()
      if (failure) setError(failure)
    },
    [refresh],
  )

  useEffect(() => {
    refresh().then((s) => {
      if (!s || s.running) return
      if (s.update_due) launch('actualizar', true)
    })
    getActionEstimates().then(setEstimates).catch(() => undefined)
  }, [refresh, launch])

  // Cuotas NBA al día mientras se mira la NBA o el Plan del día: Betano mueve
  // las líneas y la página mostraba cuotas más altas que las de la casa.
  useEffect(() => {
    if (!watchNbaOdds) return
    const check = () => {
      if (document.visibilityState === 'visible') launch('nba_cuotas', true)
    }
    check()
    const id = window.setInterval(check, NBA_ODDS_CHECK_MS)
    return () => window.clearInterval(id)
  }, [watchNbaOdds, launch])

  const running = status?.running ?? null
  useEffect(() => {
    if (!running) return
    // Con la pestaña oculta no se pregunta; al volver, enseguida.
    const poll = () => {
      if (document.visibilityState === 'visible') refresh()
    }
    const id = window.setInterval(poll, POLL_MS)
    document.addEventListener('visibilitychange', poll)
    return () => {
      window.clearInterval(id)
      document.removeEventListener('visibilitychange', poll)
    }
  }, [running, refresh])

  const run = (action: ActionName) => {
    const n = estimates?.[action].requests ?? 0
    if (status && action !== 'completar' && n > CONFIRM_ABOVE) {
      const q = NBA_ACTIONS.includes(action) ? status.quota_basketball : status.quota
      const left = Math.max(0, q.limit - q.used)
      setAsking({ action, text: `Esto gastará unas ${n} de las ${left} consultas que te quedan hoy. ¿Seguir?` })
      return
    }
    launch(action)
  }

  // La actualización del día también trae la NBA: cuenta en los dos apartados.
  const inThisSection = (a: AnyActionName) =>
    a === 'actualizar' || NBA_ANY.includes(a) === isNba
  const latest = status
    ? (Object.entries(status.last) as [AnyActionName, ActionResult][])
        .filter(([a]) => inThisSection(a))
        .toSorted((a, b) => b[1].finished_at.localeCompare(a[1].finished_at))[0]
    : undefined

  const confirm = asking && {
    text: asking.text,
    accept: () => void launch(asking.action),
    cancel: () => setAsking(null),
  }

  return { status, estimates, error, latest, run, confirm }
}
