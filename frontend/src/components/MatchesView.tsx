import { useDeferredValue, useMemo, useState } from 'react'
import { hour } from '../format'
import type { MatchSummary, Scope } from '../types'
import { BetPanel, Empty, signedPct } from './BetList'
import { Segmented } from './Controls'
import { Icon } from './Icon'
import { betLabel } from './MarketLabel'

type Filter = 'all' | 'value' | 'settled'

const best = (m: MatchSummary) => m.mercadoFavorable ?? m.top_analysis ?? m.mercado_favorable ?? null
const isValue = (m: MatchSummary) => {
  const a = best(m)
  return Boolean(m.has_pick || a?.is_recommended || (a && a.eligible !== false && a.expected_value > 0))
}
const isSettled = (m: MatchSummary) => Boolean(best(m)?.is_settled || m.status === 'FINISHED')

interface Line {
  label: string
  text: string
  value: string
  odds: number
  good?: boolean
  win?: boolean | null
}

/** Las líneas que resumen un partido: la que tiene ventaja (si hay) y la más
 *  probable según las casas y según el modelo. */
function linesOf(m: MatchSummary): Line[] {
  const teams = { home: m.home_team, away: m.away_team }
  const text = (l: { market: string; selection: string; player?: string | null }) => betLabel(l.market, l.selection, teams, l.player)
  const pct = (p: number) => `${(p * 100).toFixed(0)}%`
  const a = best(m)
  const out: Line[] = []
  if (a && isValue(m) && a.eligible !== false) out.push({ label: 'Ventaja', text: text(a), value: signedPct(a.expected_value), odds: a.odds, good: true, win: a.is_win })
  const likely = m.likely?.[0]
  if (likely) out.push({ label: 'Casas', text: text(likely), value: pct(likely.probability), odds: likely.odds, win: likely.is_win })
  if (a?.model_view) out.push({ label: 'Modelo', text: text(a.model_view), value: pct(a.model_view.probability), odds: a.model_view.odds, win: a.model_view.is_win })
  if (!out.length && a) out.push({ label: 'Mejor', text: text(a), value: pct(a.model_probability), odds: a.odds, win: a.is_win })
  return out
}

function MatchRow({ m, onOpen }: { m: MatchSummary; onOpen: (m: MatchSummary) => void }) {
  const lines = linesOf(m)
  return (
    <li className="deferred-row">
      <button type="button" onClick={() => onOpen(m)} className="group flex w-full flex-col gap-3 px-4 py-3.5 text-left transition-colors hover:bg-ink-850 focus-visible:-outline-offset-2 @2xl:flex-row @2xl:items-center @2xl:gap-5 @2xl:px-5">
        <span className="flex min-w-0 flex-1 gap-4">
          <span className="w-18 shrink-0 pt-0.5 text-[13px] text-muted">{hour(m.kickoff_utc)}</span>
          <span className="flex min-w-0 flex-col gap-0.5">
            <span className="text-[15px] leading-snug font-semibold">{m.home_team} vs {m.away_team}</span>
            <span className="text-[13px] text-muted">
              {m.league}
              {m.final_score && <span className="font-medium text-fg-2"> · Final {m.final_score}</span>}
            </span>
          </span>
        </span>
        <span className="flex w-full flex-col gap-1 text-[13px] @2xl:w-1/2">
          {lines.length === 0 && <span className="text-faint">Sin cuotas de tus casas</span>}
          {lines.map((l) => (
            <span key={l.label} className="grid grid-cols-[4.25rem_minmax(0,1fr)_3.25rem_2.5rem] items-baseline gap-2">
              <span className={l.good ? 'font-medium text-lime' : 'text-muted'}>{l.label}</span>
              <span className="flex items-center gap-1.5 text-fg-2">
                {l.text}
                {l.win != null && (
                  <>
                    <Icon name={l.win ? 'check' : 'x'} size={13} strokeWidth={2.6} className={l.win ? 'text-win' : 'text-loss'} />
                    <span className="sr-only">{l.win ? 'se dio' : 'no se dio'}</span>
                  </>
                )}
              </span>
              <span className={`text-right tabular-nums ${l.good ? 'font-semibold text-lime' : 'text-muted'}`}>{l.value}</span>
              <span className="text-right font-semibold tabular-nums">{l.odds.toFixed(2)}</span>
            </span>
          ))}
        </span>
        <Icon name="chevronRight" size={16} className="hidden text-faint transition-transform group-hover:translate-x-0.5 @2xl:block" />
      </button>
    </li>
  )
}

/** Horas de la cuota más vieja entre los partidos que faltan por jugar. */
function oddsAge(matches: MatchSummary[]): number | null {
  const now = Date.now()
  const at = matches.filter((m) => m.odds_at && new Date(m.kickoff_utc).getTime() > now).map((m) => new Date(m.odds_at!).getTime())
  return at.length ? (now - Math.min(...at)) / 3_600_000 : null
}

/** Todos los partidos del día, por hora. */
export function MatchesView({ matches, scope, when, onOpen }: { matches: MatchSummary[]; scope: Scope; when: string; onOpen: (m: MatchSummary) => void }) {
  const [filter, setFilter] = useState<Filter>('all')
  const [search, setSearch] = useState('')
  // La lista se rehace después de pintar la letra: escribir no se traba.
  const query = useDeferredValue(search).trim().toLowerCase()

  const shown = useMemo(
    () =>
      matches
        .filter((m) => (filter === 'value' ? isValue(m) : filter === 'settled' ? isSettled(m) : true))
        .filter((m) => !query || `${m.home_team} ${m.away_team} ${m.league} ${best(m)?.player ?? ''}`.toLowerCase().includes(query))
        .toSorted((a, b) => a.kickoff_utc.localeCompare(b.kickoff_utc)),
    [matches, filter, query],
  )
  const age = useMemo(() => oddsAge(matches), [matches])
  const label = scope === 'nba_players' ? 'Buscar jugador o equipo' : 'Buscar equipo o liga'

  if (matches.length === 0) return <Empty title={`No hay partidos ${when}`} body="Aparecen al actualizar el día." />

  return (
    <section aria-label={`Partidos de ${when}`} className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented
          label="Filtrar partidos"
          options={[
            { value: 'all', label: 'Todos' },
            { value: 'value', label: 'Con ventaja' },
            { value: 'settled', label: 'Terminados' },
          ]}
          value={filter}
          onChange={setFilter}
        />
        <label className="relative w-full sm:w-64">
          <span className="sr-only">{label}</span>
          <Icon name="search" size={16} className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-faint" />
          <input
            type="search"
            placeholder={label}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="min-h-11 w-full rounded-xl border border-ink-600 bg-ink-900 pr-3 pl-10 text-sm placeholder:text-faint"
          />
        </label>
      </div>
      <p className="m-0 text-[13px] text-muted">
        Lo más probable según las casas y según el modelo, con su probabilidad y su cuota.
        {age != null && (
          <span className={age > 3 ? 'text-warn' : ''}>
            {' '}Cuotas de hace {age < 1 ? `${Math.max(1, Math.round(age * 60))} min` : `${Math.round(age)} h`}{age > 3 ? ': refréscalas antes de apostar.' : '.'}
          </span>
        )}
      </p>
      {shown.length ? (
        <BetPanel>{shown.map((m) => <MatchRow key={m.match_id} m={m} onOpen={onOpen} />)}</BetPanel>
      ) : (
        <Empty title="Ningún partido con este filtro" actions={[{ label: 'Ver todos', onClick: () => { setFilter('all'); setSearch('') } }]} />
      )}
    </section>
  )
}
