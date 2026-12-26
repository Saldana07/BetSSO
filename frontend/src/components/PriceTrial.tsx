import type { PriceTrialResponse } from '../types'
import { signedPct } from './BetList'
import { Card, TableScroll, td, th, toneOf } from './Card'

const STATUS: Record<PriceTrialResponse['status'], string> = {
  A_PRUEBA: 'A prueba',
  DETENIDA: 'Detenida: la casa va ganando',
  COMPLETA: 'Prueba completa',
}

type Count = PriceTrialResponse['mixed'][number]

function CountTable({ label, rows }: { label: string; rows: Count[] }) {
  return (
    <TableScroll label={label}>
      <table className="w-full text-sm">
        <thead>
          <tr>
            <th scope="col" className={th}>Regla</th>
            <th scope="col" className={th}>Jugadas</th>
            <th scope="col" className={th}>Ganadas</th>
            <th scope="col" className={th}>Resultado</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} className="border-t border-ink-700">
              <th scope="row" className={`${td} font-normal text-fg-2`}>{r.label}</th>
              <td className={td}>{r.n}</td>
              <td className={td}>{r.n ? `${((r.won / r.n) * 100).toFixed(0)}%` : '—'}</td>
              <td className={`${td} ${toneOf(r.roi)}`}>{r.roi == null ? '—' : signedPct(r.roi)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableScroll>
  )
}

/** Contador de los picks por precio y de sus pruebas hermanas. */
export function PriceTrial({ data }: { data: PriceTrialResponse }) {
  const c = data.counter
  const rows: Count[] = [{ label: 'Con ventaja de precio', n: c.n, won: c.won, roi: c.roi }, ...data.mixed]
  return (
    <Card
      title="Prueba de los picks por precio"
      aside={`${STATUS[data.status]} · ${data.measured} de ${data.goal} medidas`}
      note="Se apuesta cuando tu casa paga más de lo justo según al menos otras dos. Si desde 50 va claramente perdiendo, se detiene sola."
    >
      <CountTable label="Resultado de cada regla" rows={rows} />
      {data.previous.length > 0 && (
        <details>
          <summary className="disclosure">Reglas anteriores</summary>
          <CountTable label="Resultado de las reglas anteriores" rows={data.previous} />
        </details>
      )}
    </Card>
  )
}
