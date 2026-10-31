import { useEffect, useState } from 'react'
import { getModelLines } from '../api'
import type { LineRecord, ModelLines, Scope } from '../types'

const pct = (v: number | null) => (v == null ? '—' : `${(v * 100).toFixed(0)}%`)
const signed = (v: number | null) => (v == null ? '—' : `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}%`)

function Tile({ title, r, note }: { title: string; r: LineRecord; note: string }) {
  return (
    <div className="flex flex-col gap-1 rounded-2xl border border-ink-600 bg-ink-900 px-4 py-3">
      <span className="text-xs font-semibold tracking-wider text-muted uppercase">{title}</span>
      {r.n > 0 ? (
        <>
          <span className="font-mono text-xl font-bold text-fg">
            {r.won} de {r.n} <span className="text-base text-fg-2">({pct(r.won / r.n)})</span>
          </span>
          <span className="text-xs text-muted">
            {note} {pct(r.expected)} · resultado apostando todas{' '}
            <span className={`font-mono font-semibold ${r.roi != null && r.roi > 0 ? 'text-win' : 'text-loss'}`}>{signed(r.roi)}</span>
          </span>
        </>
      ) : (
        <span className="text-sm text-muted">Todavía sin líneas liquidadas.</span>
      )}
    </div>
  )
}

/** Cómo les ha ido a las dos líneas que muestran las tarjetas. */
export function ModelLinesCard({ scope, refreshKey }: { scope: Scope; refreshKey: number }) {
  const [data, setData] = useState<ModelLines | null>(null)
  useEffect(() => {
    let alive = true
    getModelLines(scope)
      .then((d) => alive && setData(d))
      .catch(() => alive && setData(null))
    return () => {
      alive = false
    }
  }, [scope, refreshKey])
  if (!data) return null
  return (
    <section aria-label="Líneas del modelo y del mercado" className="flex flex-col gap-3 rounded-3xl border border-ink-600 bg-ink-850 p-5">
      <div className="flex flex-col gap-1">
        <h3 className="m-0 text-xs font-semibold tracking-[0.12em] text-faint uppercase">Líneas de las tarjetas, ya liquidadas</h3>
        <p className="m-0 text-sm text-muted">
          La línea más probable de cada partido según el modelo y según el mercado (en tus casas, cuota 1.50–2.00), y cómo les fue.
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Tile title="Más probable según el modelo" r={data.model} note="el modelo decía" />
        <Tile title="Más probable según el mercado" r={data.market} note="las casas decían" />
      </div>
    </section>
  )
}
