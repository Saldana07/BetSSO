import { useEffect, useEffectEvent, useState } from 'react'

export interface ApiState<T> {
  data: T | null
  error: Error | null
  loading: boolean
}

/** Pide datos y cancela la petición si cambia `key` (otro día, otro apartado) o
 *  se sale de la pantalla: una respuesta lenta no pisa a la nueva. Al recargar
 *  (`refreshKey`) lo que ya se ve se queda hasta que llega lo nuevo. */
export function useApi<T>(key: string, load: (signal: AbortSignal) => Promise<T>, refreshKey: number | string = 0): ApiState<T> {
  const [state, setState] = useState<{ key: string; data: T | null; error: Error | null } | null>(null)
  const run = useEffectEvent(load)

  useEffect(() => {
    const ctrl = new AbortController()
    run(ctrl.signal).then(
      (data) => { if (!ctrl.signal.aborted) setState({ key, data, error: null }) },
      (err) => { if (!ctrl.signal.aborted) setState({ key, data: null, error: err instanceof Error ? err : new Error(String(err)) }) },
    )
    return () => ctrl.abort()
  }, [key, refreshKey])

  if (state?.key !== key) return { data: null, error: null, loading: true }
  return { data: state.data, error: state.error, loading: false }
}
