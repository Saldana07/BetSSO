import { getCombo, localDay } from '../api'
import { dayTitle, hour, type DayOffset } from '../format'
import type { Combo, ComboDay, ComboLeg, ComboResult, FootballFormValidation, NbaFormValidation, TeamForm } from '../types'
import { useApi } from '../useApi'
import { Empty, Loading } from './BetList'
import { Card, Note, Stats, toneOf } from './Card'
import { Icon } from './Icon'
import { betLabel } from './MarketLabel'
import { BackendError } from './ScopePage'

const pct = (p: number, digits = 0) => `${(p * 100).toFixed(digits)}%`
const signed = (p: number, digits = 1) => `${p > 0 ? '+' : p < 0 ? '−' : ''}${Math.abs(p * 100).toFixed(digits)}%`
const num = (n: number) => n.toLocaleString('es-CO')

const RESULT: Record<ComboResult, { label: string; icon: 'check' | 'x' | 'alert'; cls: string }> = {
  WON: { label: 'Ganada', icon: 'check', cls: 'text-win' },
  LOST: { label: 'Perdida', icon: 'x', cls: 'text-loss' },
  VOID: { label: 'Anulada', icon: 'alert', cls: 'text-muted' },
}

function ResultText({ result }: { result: ComboResult }) {
  const r = RESULT[result]
  return (
    <span className={`flex items-center gap-1 text-sm font-semibold ${r.cls}`}>
      <Icon name={r.icon} size={14} strokeWidth={2.4} />
      {r.label}
    </span>
  )
}

/** Por qué entró, en una línea por equipo o jugador. */
function formLines(leg: ComboLeg): string[] {
  const f = leg.form
  if (!f) return []
  if (leg.sport === 'NBA' && f.projection != null && f.line != null) {
    const last = f.last5 ?? []
    return [`Proyección ${f.projection}${last.length ? `. Últimos ${last.length}: ${last.join(', ')} (superó la línea en ${f.over_last5})` : ''}`]
  }
  if (!f.home || !f.away) return []
  const team = (name: string, t: TeamForm) =>
    `${name}: ${t.last5 ? `${t.last5.split('').join(' ')}, ` : ''}marca ${signed(t.attack_trend, 0)} y recibe ${signed(t.defense_trend, 0)} frente a lo suyo`
  return [team(leg.home_team, f.home), team(leg.away_team, f.away)]
}

function LegRow({ leg }: { leg: ComboLeg }) {
  return (
    <li className="flex items-start justify-between gap-5 py-4 first:pt-0 last:pb-0">
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className="text-[15px] leading-snug font-semibold">
          {betLabel(leg.market, leg.selection, { home: leg.home_team, away: leg.away_team }, leg.player_name)}
        </span>
        <span className="text-[13px] text-muted">{leg.home_team} vs {leg.away_team} · {leg.league} · {hour(leg.kickoff_utc)}</span>
        {formLines(leg).map((t) => <span key={t} className="text-[13px] text-muted">{t}</span>)}
      </div>
      <div className="flex shrink-0 flex-col items-end gap-0.5">
        <span className="text-lg leading-tight font-bold tabular-nums">{leg.odds.toFixed(2)}</span>
        {leg.result ? <ResultText result={leg.result} /> : <span className="text-[13px] text-muted">{pct(leg.probability)}</span>}
      </div>
    </li>
  )
}

/** Lo que dio el historial de combinadas armadas con las mismas reglas. */
function historyNote(combo: Combo, football: FootballFormValidation | null, nba: NbaFormValidation | null): string {
  const sports = new Set(combo.legs.map((l) => l.sport))
  const notes: string[] = []
  const f = football?.average_odds.combos
  if (sports.has('FUTBOL') && f && f.n > 0 && f.won != null) notes.push(`En el historial de fútbol, ${num(f.n)} combinadas así acertaron el ${pct(f.won / f.n)} y dejaron ${signed(f.roi ?? 0)}.`)
  const n = nba?.closing_test.combos
  if (sports.has('NBA') && n && n.n > 0 && n.won != null) notes.push(`En la NBA, ${n.n} así acertaron el ${pct(n.won / n.n)} y dejaron ${signed(n.roi ?? 0)}: son pocas, puede ser suerte.`)
  return notes.join(' ')
}

function ComboTicket({ combo, validation }: { combo: Combo; validation: ComboDay['validation'] }) {
  const note = historyNote(combo, validation.football, validation.nba)
  return (
    <Card title={`${combo.legs.length} selecciones en ${combo.bookmaker}`} aside={combo.result ? <ResultText result={combo.result} /> : combo.issued ? undefined : 'Adelanto: puede cambiar'}>
      <Stats
        items={[
          { label: 'Cuota total', value: combo.combined_odds.toFixed(2) },
          { label: 'Probabilidad', value: pct(combo.probability), note: 'según la forma' },
          { label: 'Ventaja', value: signed(combo.expected_value), note: 'según la forma' },
          ...(combo.profit_loss != null ? [{ label: 'Resultado', value: `${combo.profit_loss > 0 ? '+' : ''}${combo.profit_loss.toFixed(2)} u`, tone: toneOf(combo.profit_loss) }] : []),
        ]}
      />
      <ol className="m-0 list-none divide-y divide-ink-700 border-t border-ink-700 p-0 pt-5">
        {combo.legs.map((leg, i) => <LegRow key={`${leg.market}-${leg.selection}-${i}`} leg={leg} />)}
      </ol>
      {note && <Note>{note}</Note>}
    </Card>
  )
}

function Counter({ data }: { data: ComboDay }) {
  const p = data.performance
  return (
    <Card title="Combinadas ya jugadas">
      <Stats
        items={[
          { label: 'Ganadas', value: `${p.won} de ${p.won + p.lost}`, note: `${p.issued} emitidas` },
          { label: 'Resultado', value: `${p.profit > 0 ? '+' : ''}${p.profit.toFixed(2)} u`, tone: toneOf(p.profit), note: p.roi == null ? undefined : `${signed(p.roi)} de lo apostado` },
        ]}
      />
      {p.recent.length > 0 && (
        <details>
          <summary className="disclosure">Últimas combinadas</summary>
          <ul className="m-0 list-none divide-y divide-ink-700 p-0">
            {p.recent.map((r) => (
              <li key={r.day} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2.5 text-sm">
                <span className="text-fg-2 tabular-nums">{r.day}<span className="text-muted"> · {r.n_legs} selecciones a {r.combined_odds.toFixed(2)}</span></span>
                {r.result ? <ResultText result={r.result} /> : <span className="text-muted">Pendiente</span>}
              </li>
            ))}
          </ul>
        </details>
      )}
    </Card>
  )
}

function HowItWorks({ football, nba }: { football: FootballFormValidation | null; nba: NbaFormValidation | null }) {
  const fc = football?.average_odds.combos
  const nt = nba?.closing_test
  return (
    <details>
      <summary className="disclosure">Cómo se arma y qué dice el historial</summary>
      <div className="flex max-w-3xl flex-col gap-3 pt-2 text-[15px] leading-relaxed text-muted">
        <p className="m-0">
          Junta 2 o 3 selecciones de partidos distintos en la misma casa, con cuota de 1.25 a 2.20, donde la forma reciente de los equipos o
          jugadores da una ventaja de 3 a 10 %. Es un modelo aparte, con su propio contador.
        </p>
        {football && fc && fc.n > 0 && (
          <p className="m-0">
            Fútbol, {football.test_from.slice(0, 7)} a {football.test_to.slice(0, 7)}: {num(fc.n)} combinadas con estas reglas acertaron el{' '}
            {pct((fc.won ?? 0) / fc.n)} y dejaron <span className={toneOf(fc.roi)}>{signed(fc.roi ?? 0)}</span>. La forma sola no le gana a la casa.
          </p>
        )}
        {nt?.combos && nt.combos.n > 0 && (
          <p className="m-0">
            Jugadores de la NBA, contra los cierres de DraftKings: {nt.combos.n} combinadas dejaron{' '}
            <span className={toneOf(nt.combos.roi)}>{signed(nt.combos.roi ?? 0)}</span>. Promete, pero falta muestra.
          </p>
        )}
        <p className="m-0">Cada selección suma el margen de la casa: si apuestas, que sea poco.</p>
      </div>
    </details>
  )
}

/** Apartado "Combinada": modelo de forma reciente, contador propio. */
export function ComboView({ dayOffset, refreshKey }: { dayOffset: DayOffset; refreshKey: number }) {
  const day = localDay(dayOffset)
  const { data, error, loading } = useApi(day, (s) => getCombo(day, s), refreshKey)
  if (loading) return <Loading rows={3} />
  if (!data) return <BackendError error={error!} />
  return (
    <div className="flex flex-col gap-5">
      {data.combo ? (
        <ComboTicket combo={data.combo} validation={data.validation} />
      ) : (
        <Empty
          title={dayOffset === -1 ? 'Ayer no se armó combinada' : `${dayTitle(dayOffset)} no hay combinada`}
          body={dayOffset === -1 ? undefined : 'Hacen falta al menos dos partidos con ventaja según la forma. Se arma sola con «Actualizar el día».'}
        />
      )}
      <Counter data={data} />
      <HowItWorks football={data.validation.football} nba={data.validation.nba} />
    </div>
  )
}
