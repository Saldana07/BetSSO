import { useEffect, useState, type ReactNode } from 'react'
import { getCombo, localDay } from '../api'
import { dayDate, dayLabel, dayTitle, type DayOffset } from '../format'
import type { Combo, ComboDay, ComboLeg, ComboResult, FootballFormValidation, NbaFormValidation, TeamForm } from '../types'
import { DayTabs } from './Controls'
import { Icon } from './Icon'
import { formatMarket, formatSelection } from './MarketLabel'

const pct = (p: number, digits = 0) => `${(p * 100).toFixed(digits)}%`
const signed = (p: number, digits = 1) => `${p > 0 ? '+' : p < 0 ? '−' : ''}${Math.abs(p * 100).toFixed(digits)}%`
const num = (n: number) => n.toLocaleString('es-CO')

function time(iso: string): string {
  return new Date(iso).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit' })
}

const RESULT: Record<ComboResult, { label: string; icon: 'check' | 'x' | 'alert'; cls: string }> = {
  WON: { label: 'Ganada', icon: 'check', cls: 'border-win/40 bg-win/10 text-win' },
  LOST: { label: 'Perdida', icon: 'x', cls: 'border-loss/40 bg-loss/10 text-loss' },
  VOID: { label: 'Anulada', icon: 'alert', cls: 'border-ink-500 bg-ink-800 text-muted' },
}

function ResultChip({ result }: { result: ComboResult }) {
  const r = RESULT[result]
  return (
    <span className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-bold ${r.cls}`}>
      <Icon name={r.icon} size={13} strokeWidth={2.4} />
      {r.label}
    </span>
  )
}

/** Últimos 5 resultados: la letra va escrita (el color nunca va solo). */
function Last5({ seq }: { seq: string }) {
  const tone: Record<string, string> = { G: 'bg-lime/15 text-lime', E: 'bg-ink-700 text-fg-2', P: 'bg-loss/15 text-loss' }
  return (
    <span className="flex gap-1" aria-label={`Últimos resultados: ${seq.split('').join(' ')}`}>
      {seq.split('').map((r, i) => (
        <span key={i} aria-hidden="true" className={`flex size-5 items-center justify-center rounded font-mono text-[11px] font-bold ${tone[r] ?? ''}`}>
          {r}
        </span>
      ))}
    </span>
  )
}

function trend(v: number, word: string) {
  const strong = Math.abs(v) >= 0.05
  return `${word} ${signed(v, 0)}${strong ? '' : ' (igual)'}`
}

function TeamFormRow({ name, f }: { name: string; f: TeamForm }) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
      <span className="min-w-0 flex-1 truncate font-semibold text-fg-2">{name}</span>
      {f.last5 && <Last5 seq={f.last5} />}
      <span className="font-mono text-muted">
        {trend(f.attack_trend, 'marca')} · {trend(f.defense_trend, 'recibe')}
      </span>
    </div>
  )
}

/** Por qué entró: la actualidad de los equipos o del jugador. */
function FormBox({ leg }: { leg: ComboLeg }) {
  const f = leg.form
  if (!f) return null
  if (leg.sport === 'NBA' && f.projection != null && f.line != null) {
    const last = f.last5 ?? []
    return (
      <div className="flex flex-col gap-1.5 rounded-xl border border-ink-700 bg-ink-900/70 px-3 py-2.5 text-xs">
        <span className="text-muted">
          Proyección por su forma: <strong className="font-mono text-fg">{f.projection}</strong> (línea {f.line})
        </span>
        {last.length > 0 && (
          <span className="flex flex-wrap items-center gap-1.5 text-muted">
            Últimos {last.length}:
            {last.map((v, i) => (
              <span key={i} className={`rounded px-1.5 font-mono font-semibold ${v > f.line! ? 'bg-sky/15 text-sky' : 'bg-ink-700 text-fg-2'}`}>
                {v}
              </span>
            ))}
            <span>
              · superó la línea en {f.over_last5} de {last.length}
            </span>
          </span>
        )}
      </div>
    )
  }
  if (!f.home || !f.away) return null
  return (
    <div className="flex flex-col gap-1.5 rounded-xl border border-ink-700 bg-ink-900/70 px-3 py-2.5">
      <TeamFormRow name={leg.home_team} f={f.home} />
      <TeamFormRow name={leg.away_team} f={f.away} />
      {f.expected_goals && (
        <span className="text-xs text-muted">
          Goles esperados: <strong className="font-mono text-fg">{f.expected_goals[0].toFixed(1)} – {f.expected_goals[1].toFixed(1)}</strong>
          <span className="text-faint"> · marca/recibe: frente a su propio historial</span>
        </span>
      )}
    </div>
  )
}

function LegRow({ leg, index }: { leg: ComboLeg; index: number }) {
  const teams = { home: leg.home_team, away: leg.away_team }
  const nba = leg.sport === 'NBA'
  return (
    <li className="flex flex-col gap-3 border-t border-ink-700 py-4 first:border-t-0 first:pt-0">
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
        <span className={`flex size-6 items-center justify-center rounded-md font-mono text-xs font-black text-ink-950 ${nba ? 'bg-sky' : 'bg-lime'}`}>
          {index + 1}
        </span>
        <Icon name={nba ? 'ball' : 'globe'} size={14} className="text-faint" />
        <span className="font-mono font-semibold text-fg-2">{time(leg.kickoff_utc)}</span>
        <span className="min-w-0 flex-1 truncate">{leg.league}</span>
        {leg.result && <ResultChip result={leg.result} />}
      </div>
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="text-sm font-semibold text-fg-2">
            {leg.home_team} <span className="text-xs text-faint">vs</span> {leg.away_team}
          </span>
          {leg.player_name && <span className="text-sm font-bold text-fg">{leg.player_name}</span>}
          <span className="text-lg leading-tight font-extrabold text-fg">{formatSelection(leg.market, leg.selection, teams)}</span>
          {!nba && <span className="text-xs text-muted">{formatMarket(leg.market)}</span>}
        </div>
        <div className="flex shrink-0 flex-col items-end">
          <span className="font-mono text-xl font-bold text-fg">{leg.odds.toFixed(2)}</span>
          <span className="text-xs text-muted">forma {pct(leg.probability)}</span>
        </div>
      </div>
      <FormBox leg={leg} />
    </li>
  )
}

/** Lo que dijo el historial de combinadas armadas con las mismas reglas, por
 *  cada deporte que tenga la combinada. */
function historyNotes(combo: Combo, football: FootballFormValidation | null, nba: NbaFormValidation | null): string[] {
  const sports = new Set(combo.legs.map((l) => l.sport))
  const notes: string[] = []
  const f = football?.average_odds.combos
  if (sports.has('FUTBOL') && f && f.n > 0 && f.won != null) {
    notes.push(`Fútbol: en ${football!.test_from.slice(0, 4)}–${football!.test_to.slice(0, 4)}, ${num(f.n)} combinadas armadas así acertaron el ${pct(f.won / f.n)} (el modelo decía ${pct(f.avg_prob ?? 0)}) y dejaron ${signed(f.roi ?? 0)} por combinada.`)
  }
  const n = nba?.closing_test.combos
  if (sports.has('NBA') && n && n.n > 0 && n.won != null) {
    notes.push(`NBA: contra los cierres de DraftKings, ${n.n} combinadas así acertaron el ${pct(n.won / n.n)} (el modelo decía ${pct(n.avg_prob ?? 0)}) y dejaron ${signed(n.roi ?? 0)}; con tan pocas, puede ser suerte.`)
  }
  return notes
}

function ComboTicket({ combo, validation }: { combo: Combo; validation: ComboDay['validation'] }) {
  const notes = historyNotes(combo, validation.football, validation.nba)
  return (
    <article aria-label="Combinada del día" className="cyber-card-pick flex flex-col gap-5 rounded-3xl p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-2">
        <span className="flex items-center gap-1.5 rounded-full bg-gold px-3 py-1 text-xs font-extrabold tracking-wider text-ink-950 uppercase">
          <Icon name="layers" size={13} strokeWidth={2.4} />
          Combinada de {combo.legs.length}
        </span>
        <span className="rounded-full border border-ink-500 bg-ink-800 px-3 py-1 text-xs font-semibold text-fg-2">Todo en {combo.bookmaker}</span>
        {!combo.issued && (
          <span className="rounded-full border border-warn-line bg-warn-bg px-3 py-1 text-xs font-semibold text-warn">Adelanto: se rehace</span>
        )}
        <span className="grow" />
        {combo.result && <ResultChip result={combo.result} />}
      </div>

      <div className="grid grid-cols-3 gap-3">
        <div className="flex flex-col gap-0.5 rounded-2xl border border-ink-600 bg-ink-900/70 p-3">
          <span className="text-xs text-muted">Cuota total</span>
          <span className="font-mono text-2xl font-bold text-fg sm:text-3xl">{combo.combined_odds.toFixed(2)}</span>
        </div>
        <div className="flex flex-col gap-0.5 rounded-2xl border border-ink-600 bg-ink-900/70 p-3">
          <span className="text-xs text-muted">Prob. según la forma</span>
          <span className="font-mono text-2xl font-bold text-fg sm:text-3xl">{pct(combo.probability)}</span>
        </div>
        <div className="flex flex-col gap-0.5 rounded-2xl border border-ink-600 bg-ink-900/70 p-3">
          <span className="text-xs text-muted">Ventaja según la forma</span>
          <span className="font-mono text-2xl font-bold text-gold sm:text-3xl">{signed(combo.expected_value)}</span>
        </div>
      </div>

      {notes.length > 0 && (
        <div className="flex items-start gap-2 rounded-xl border border-warn-line bg-warn-bg px-3.5 py-2.5 text-sm leading-relaxed text-warn-fg">
          <Icon name="alert" size={16} className="mt-0.5 shrink-0" />
          <div className="flex flex-col gap-1">
            <strong>Lo que dice el historial</strong>
            {notes.map((n) => <span key={n}>{n}</span>)}
          </div>
        </div>
      )}

      <ol className="m-0 flex list-none flex-col p-0">
        {combo.legs.map((leg, i) => <LegRow key={`${leg.market}-${leg.selection}-${i}`} leg={leg} index={i} />)}
      </ol>

      {combo.profit_loss != null && (
        <span className="text-sm text-muted">
          Resultado: <strong className={`font-mono ${combo.profit_loss > 0 ? 'text-win' : combo.profit_loss < 0 ? 'text-loss' : 'text-fg'}`}>
            {combo.profit_loss > 0 ? '+' : ''}{combo.profit_loss.toFixed(2)} u
          </strong>
        </span>
      )}
    </article>
  )
}

function Counter({ data }: { data: ComboDay }) {
  const p = data.performance
  const tiles = [
    { label: 'Emitidas', value: String(p.issued) },
    { label: 'Ganadas / perdidas', value: `${p.won} / ${p.lost}` },
    { label: 'Resultado', value: `${p.profit > 0 ? '+' : ''}${p.profit.toFixed(2)} u`, tone: p.profit > 0 ? 'text-win' : p.profit < 0 ? 'text-loss' : 'text-fg' },
    { label: 'Rendimiento', value: p.roi == null ? '—' : signed(p.roi), tone: 'text-fg' },
  ]
  return (
    <section aria-label="Contador de la combinada" className="flex flex-col gap-3">
      <h2 className="m-0 text-xs font-semibold tracking-[0.12em] text-faint uppercase">Contador propio de la combinada (1 u por combinada)</h2>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {tiles.map((t) => (
          <div key={t.label} className="cyber-card flex flex-col gap-1 rounded-xl px-4 py-3">
            <span className="text-xs font-semibold tracking-wider text-muted uppercase">{t.label}</span>
            <span className={`font-mono text-xl font-bold ${t.tone ?? 'text-fg'}`}>{t.value}</span>
          </div>
        ))}
      </div>
      {p.recent.length > 0 && (
        <ul className="m-0 flex list-none flex-col divide-y divide-ink-700 rounded-2xl border border-ink-600 bg-ink-850 p-0">
          {p.recent.map((r) => (
            <li key={r.day} className="flex flex-wrap items-center gap-3 px-4 py-2.5 text-sm">
              <span className="font-mono text-muted">{r.day}</span>
              <span className="text-fg-2">{r.n_legs} selecciones · cuota {r.combined_odds.toFixed(2)}</span>
              <span className="grow" />
              {r.result ? <ResultChip result={r.result} /> : <span className="text-xs text-faint">Pendiente</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function Validation({ football, nba }: { football: FootballFormValidation | null; nba: NbaFormValidation | null }) {
  if (!football && !nba) return null
  const recent = football ? Math.round(football.params.mix * 100) : null
  const mixes = football?.by_mix ?? {}
  const onlyForm = mixes['1.0']?.logloss_1x2
  const chosen = football ? mixes[String(football.params.mix)]?.logloss_1x2 : undefined
  const fc = football?.average_odds.combos
  const fcBest = football?.best_odds.combos
  const nt = nba?.closing_test
  return (
    <details className="group rounded-3xl border border-ink-600 bg-ink-900" open>
      <summary className="flex min-h-14 cursor-pointer list-none items-center gap-2.5 px-6 py-4 text-sm font-semibold text-fg-2 [&::-webkit-details-marker]:hidden">
        <Icon name="chevronRight" size={18} className="text-faint transition-transform group-open:rotate-90" />
        Cómo funciona y qué dijo el historial
      </summary>
      <div className="flex flex-col gap-4 px-6 pb-6 text-sm leading-relaxed text-fg-2">
        <p className="m-0">
          Es un modelo aparte: no usa nada de los otros modelos, solo resultados y estadísticas. Cada equipo tiene un ataque y una
          defensa que se actualizan partido a partido a dos velocidades: una lenta (su historial) y una rápida (su racha). En la NBA,
          lo mismo con los puntos, rebotes y asistencias de cada jugador. La combinada junta 2 o 3 selecciones de partidos distintos,
          todas en la misma casa, con cuota de 1.25 a 2.20 cada una y una ventaja de 3 a 10 % según la forma (cuando el modelo se aleja
          más de la casa, casi siempre es él el que se equivoca). Entre las que cumplen, se elige la más probable.
        </p>
        {football && recent != null && (
          <p className="m-0">
            <strong className="text-fg">Cuánto pesa la actualidad:</strong> en fútbol, {recent}% la racha y {100 - recent}% el historial.
            Lo eligió el propio historial (2012–2022){onlyForm && chosen ? `: solo con la racha el modelo se equivoca más (${onlyForm.toFixed(3)} contra ${chosen.toFixed(3)} de error)` : ''}.
            {nba && ` En la NBA, ${Math.round(nba.params.mix * 100)}% los últimos ~${nba.params.hl_fast} partidos y el resto su media larga.`}
          </p>
        )}
        {football && fc && fc.n > 0 && (
          <div className="flex flex-col gap-1.5 rounded-2xl border border-ink-600 bg-ink-850 p-4">
            <span className="font-semibold text-fg">
              Fútbol, prueba sin mirar el futuro ({football.test_from.slice(0, 7)} a {football.test_to.slice(0, 7)}, {num(football.n_test_matches)} partidos)
            </span>
            <span>
              La casa acierta más que el modelo de forma: error {football.quality['1x2'].market.toFixed(3)} contra {football.quality['1x2'].model.toFixed(3)} en 1X2,
              y {football.quality.ou25.market.toFixed(3)} contra {football.quality.ou25.model.toFixed(3)} en más/menos 2.5 (menos es mejor).
            </span>
            <span>
              Combinadas con estas reglas: <strong className="text-fg">{num(fc.n)}</strong>, acertó {num(fc.won ?? 0)} ({pct((fc.won ?? 0) / fc.n)}),
              resultado <strong className="text-loss">{signed(fc.roi ?? 0)}</strong> por combinada con la cuota promedio
              {fcBest && fcBest.n > 0 ? ` y ${signed(fcBest.roi ?? 0)} con la mejor cuota del mercado` : ''}.
            </span>
          </div>
        )}
        {nt && nt.n_lines > 0 && nt.logloss_model != null && nt.logloss_market != null && (
          <div className="flex flex-col gap-1.5 rounded-2xl border border-ink-600 bg-ink-850 p-4">
            <span className="font-semibold text-fg">NBA jugadores, contra los cierres de DraftKings ({num(nt.n_lines)} líneas)</span>
            <span>
              En general la casa acierta más: error {nt.logloss_market.toFixed(3)} contra {nt.logloss_model.toFixed(3)}. Pero las que pasan
              las reglas de la combinada (ventaja de 3 a 10 %) salieron así:
              {nt.singles && nt.singles.n > 0 && ` sueltas ${num(nt.singles.n)}, acertó ${pct((nt.singles.won ?? 0) / nt.singles.n)}, ${signed(nt.singles.roi ?? 0)};`}
              {nt.combos && nt.combos.n > 0 && ` combinadas ${nt.combos.n}, ${signed(nt.combos.roi ?? 0)}.`}
              {' '}Prometedor, pero con esta muestra todavía puede ser suerte.
            </span>
          </div>
        )}
        <p className="m-0 flex items-start gap-2 rounded-2xl border border-warn-line bg-warn-bg px-4 py-3 text-warn-fg">
          <Icon name="alert" size={16} className="mt-1 shrink-0" />
          <span>
            Veredicto honesto: en fútbol la forma reciente sola no le gana a la casa; en jugadores de la NBA pinta mejor, pero falta
            muestra. Una combinada suma el margen de la casa de cada selección. Se muestra para seguirla y medirla en vivo con su propio
            contador: si apuestas, que sea poco.
          </span>
        </p>
      </div>
    </details>
  )
}

/** Apartado "Combinada recomendada": modelo de forma reciente, contador propio. */
export function ComboView({ dayOffset, onDay, refreshKey, children }: {
  dayOffset: DayOffset
  onDay: (d: DayOffset) => void
  refreshKey: number
  children?: ReactNode   // la barra de acciones, bajo el título como en los demás apartados
}) {
  const [state, setState] = useState<{ status: 'loading' } | { status: 'error'; message: string } | { status: 'ready'; data: ComboDay }>({ status: 'loading' })
  const day = localDay(dayOffset)

  useEffect(() => {
    let alive = true
    setState({ status: 'loading' })
    getCombo(day)
      .then((data) => alive && setState({ status: 'ready', data }))
      .catch((err) => alive && setState({ status: 'error', message: err.message ?? 'No se pudo conectar con la API' }))
    return () => {
      alive = false
    }
  }, [day, refreshKey])

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-5">
        <div className="flex flex-col gap-1.5">
          <span className="text-xs font-semibold tracking-[0.14em] text-gold uppercase">Combinada · modelo de forma · experimental, contador propio</span>
          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <h1 className="m-0 font-display text-5xl leading-none font-extrabold tracking-tight sm:text-[56px]">{dayTitle(dayOffset)}</h1>
            <span className="text-[17px] text-muted">{dayDate(dayOffset)}</span>
          </div>
        </div>
        <DayTabs value={dayOffset} onChange={onDay} />
      </header>
      {children}

      {state.status === 'loading' && (
        <div className="flex min-h-60 items-center justify-center rounded-3xl border border-ink-600 bg-ink-850 text-sm text-muted">
          Cargando la combinada de {dayLabel(dayOffset)}...
        </div>
      )}
      {state.status === 'error' && (
        <div className="flex flex-col gap-2 rounded-3xl border border-loss-line bg-loss/5 p-6 text-sm">
          <span className="flex items-center gap-2 font-semibold text-loss">
            <Icon name="alert" />
            No se pudo cargar la combinada
          </span>
          <span className="text-fg-2">{state.message}. Si acabas de actualizar, reinicia el backend (start.bat).</span>
        </div>
      )}
      {state.status === 'ready' && (
        <>
          {state.data.combo ? (
            <ComboTicket combo={state.data.combo} validation={state.data.validation} />
          ) : (
            <div className="flex flex-col items-center gap-3 rounded-3xl border border-dashed border-ink-500 bg-ink-850 p-10 text-center">
              <div className="flex size-12 items-center justify-center rounded-2xl bg-ink-800 text-faint">
                <Icon name="layers" size={24} />
              </div>
              <h2 className="m-0 text-base font-bold text-fg">{dayTitle(dayOffset)} no hay combinada</h2>
              <p className="m-0 max-w-lg text-sm text-muted">
                {dayOffset === -1
                  ? 'Ayer no se armó ninguna.'
                  : 'Se arma sola con «Actualizar el día» (y se rehace el adelanto de mañana con cada actualización). Hace falta que al menos dos partidos distintos tengan en Betano o Bwin una selección con cuota de 1.25 a 2.20 que la forma reciente vea por encima de lo que paga la casa.'}
              </p>
            </div>
          )}
          <Counter data={state.data} />
          <Validation football={state.data.validation.football} nba={state.data.validation.nba} />
        </>
      )}
    </>
  )
}
