import { useEffect, useState } from 'react'
import { getPriceTrial } from '../api'
import type { PriceTrialResponse } from '../types'

const signedPct = (v: number) => `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}%`
const tone = (v: number | null) => (v == null ? 'text-faint' : v > 0 ? 'text-win' : 'text-loss')

const STATUS: Record<PriceTrialResponse['status'], string> = {
  A_PRUEBA: 'a prueba',
  DETENIDA: 'detenida: la casa va ganando',
  COMPLETA: 'prueba completa',
}

/** Contador de las tarjetas a prueba (los picks salen con los demás). */
export function PriceTrial({ day, when, refreshKey }: { day: string; when: string; refreshKey: number }) {
  const [data, setData] = useState<PriceTrialResponse | null>(null)

  useEffect(() => {
    let alive = true
    getPriceTrial(day)
      .then((d) => alive && setData(d))
      .catch(() => alive && setData(null))
    return () => {
      alive = false
    }
  }, [day, refreshKey])

  if (!data) return null
  const c = data.counter
  return (
    <section aria-label="Tarjetas a prueba" className="flex flex-col gap-3 rounded-3xl border border-warn/40 bg-ink-900 p-5 sm:p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="m-0 text-base font-bold text-fg">
          Tarjetas por precio <span className="text-sm font-semibold text-warn">· {STATUS[data.status]}</span>
        </h2>
        <span className="font-mono text-xs text-muted">
          {data.measured}/{data.goal} medidas
        </span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-ink-700" aria-hidden="true">
        <div className="h-full bg-warn" style={{ width: `${Math.min(100, (data.measured / data.goal) * 100)}%` }} />
      </div>

      <p className="m-0 text-sm text-muted">
        {c.n > 0 ? (
          <>
            Jugadas: <span className="font-mono text-fg-2">{c.n}</span> · ganadas <span className="font-mono text-fg-2">{c.won}</span> ·
            resultado <span className={`font-mono ${tone(c.roi)}`}>{c.roi == null ? '—' : signedPct(c.roi)}</span> · contra el cierre{' '}
            <span className={`font-mono ${tone(c.clv)}`}>{c.clv == null ? '—' : signedPct(c.clv)}</span>
          </>
        ) : (
          'Contador propio: todavía sin jugar ninguna.'
        )}
        {(data.following_today > 0 || data.followed_settled > 0) && (
          <>
            {' '}
            En seguimiento sin apostar (córners y otros): {data.following_today} para {when}, {data.followed_settled} ya medidas.
          </>
        )}
      </p>
      {data.mixed.map((m) => (
        <p key={m.label} className="m-0 text-sm text-muted">
          Muy probables (modelo + casa), cuota {m.label}: <span className="font-mono text-fg-2">{m.n}</span> jugadas
          {m.n > 0 && (
            <>
              {' '}
              · ganadas <span className="font-mono text-fg-2">{m.won}</span> ({((m.won / m.n) * 100).toFixed(0)} %) · resultado{' '}
              <span className={`font-mono ${tone(m.roi)}`}>{m.roi == null ? '—' : signedPct(m.roi)}</span>
            </>
          )}
        </p>
      ))}
      <p className="m-0 text-xs text-muted">
        Las tarjetas a prueba salen arriba, entre los picks del día, con su etiqueta. Aquí va su contador, aparte del de los picks. Si desde 50
        va claramente perdiendo, se detiene sola.
      </p>
    </section>
  )
}
