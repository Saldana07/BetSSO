import { getModelLines } from '../api'
import type { LineRecord, Scope } from '../types'
import { useApi } from '../useApi'
import { signedPct } from './BetList'
import { Card, Stats, toneOf, type Stat } from './Card'

const pct = (v: number | null) => (v == null ? '—' : `${(v * 100).toFixed(0)}%`)

function stats(who: string, r: LineRecord): Stat[] {
  if (!r.n) return [{ label: `Según ${who}`, value: '—', note: 'sin líneas jugadas' }]
  return [
    { label: `Acierto según ${who}`, value: pct(r.won / r.n), note: `${r.won} de ${r.n}; se esperaba ${pct(r.expected)}` },
    { label: 'Apostándolas todas', value: r.roi == null ? '—' : signedPct(r.roi), tone: toneOf(r.roi) },
  ]
}

/** Cómo les ha ido a las líneas «Casas» y «Modelo» de la lista de partidos. */
export function ModelLinesCard({ scope, refreshKey }: { scope: Scope; refreshKey: number }) {
  const { data } = useApi(scope, (s) => getModelLines(scope, s), refreshKey)
  if (!data) return null
  return (
    <Card title="Lo más probable de cada partido" note="Las líneas «Casas» y «Modelo» de la lista de partidos, ya jugadas.">
      <Stats items={[...stats('las casas', data.market), ...stats('el modelo', data.model)]} />
    </Card>
  )
}
