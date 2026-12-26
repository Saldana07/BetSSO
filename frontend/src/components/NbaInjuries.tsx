import { getNbaInjuries, type NbaInjury } from '../api'
import { hour } from '../format'
import { useApi } from '../useApi'
import { Status } from './Card'

function TeamList({ team, rows }: { team: string; rows: NbaInjury[] }) {
  return (
    <section className="flex flex-col gap-3">
      <h3 className="m-0 text-base font-semibold">{team}</h3>
      {rows.length === 0 ? (
        <p className="m-0 text-sm text-muted">Sin bajas reportadas.</p>
      ) : (
        <ul className="m-0 list-none divide-y divide-ink-700 p-0">
          {rows.map((r) => (
            <li key={r.player} className="flex flex-col gap-1 py-3 text-sm first:pt-0">
              <span className="flex flex-wrap items-baseline justify-between gap-x-3">
                <span className="font-medium">{r.player}</span>
                <span className={r.out ? 'text-loss' : 'text-warn'}>{r.status}</span>
              </span>
              {r.comment && <span lang="en" className="text-[13px] leading-relaxed text-muted">{r.comment}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/** Parte de lesiones de ESPN (gratis) de los dos equipos. */
export function NbaInjuries({ matchId }: { matchId: number }) {
  const { data, loading } = useApi(String(matchId), (s) => getNbaInjuries(matchId, s))
  if (loading) return <Status>Leyendo las lesiones</Status>
  if (!data) return <Status error>No se pudo leer el parte de lesiones de ESPN.</Status>
  return (
    <div className="flex flex-col gap-7">
      <div className="grid gap-8 sm:grid-cols-2">
        <TeamList team={data.home_team} rows={data.home} />
        <TeamList team={data.away_team} rows={data.away} />
      </div>
      <p className="m-0 text-[13px] text-muted">
        Una baja de última hora mueve mucho la cuota: revisa antes de apostar. Fuente: ESPN{data.updated_at && `, leído a las ${hour(data.updated_at)}`}.
      </p>
    </div>
  )
}
