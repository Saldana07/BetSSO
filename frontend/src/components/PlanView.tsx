import { useEffect, useState, type ReactNode } from 'react'
import { getPlan, localDay, saveRealBet } from '../api'
import { dayDate, dayLabel, dayTitle, type DayOffset } from '../format'
import type { DayPlan, PlanItem } from '../types'
import { DayTabs } from './Controls'
import { Icon } from './Icon'
import { formatMarket, formatSelection } from './MarketLabel'
import { NowOdds } from './NowOdds'

const cop = (v: number) => v.toLocaleString('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 })
const signedCop = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${cop(Math.abs(v))}`

function time(iso: string): string {
  return new Date(iso).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit' })
}

/** Un consejo según cómo va el día y el mes (gestión emocional y prudencia). */
function discipline(plan: DayPlan): string {
  if (plan.prudent) return 'Vas en pérdida este mes: hoy se apuesta la mitad. No persigas lo perdido; el plan se recupera con constancia, no subiendo montos.'
  if (plan.yesterday && plan.yesterday.profit < 0)
    return 'Ayer se perdió: hoy NO se sube el monto para recuperar. Subir después de perder no cambia la probabilidad de ganar y agranda las malas rachas; se recupera jugando solo líneas con ventaja.'
  if (!plan.items.length) return 'Hoy no hay líneas NBA con ventaja: no apostar también es una decisión ganadora. El presupuesto de hoy no se acumula para mañana.'
  if (plan.month.profit > 0) return 'Vas ganando en el mes: no subas el presupuesto diario por la racha. Las rachas buenas también se acaban.'
  const tips = [
    'Apuesta exactamente lo asignado, ni un peso más. Si pierdes, no busques recuperarlo en otro partido.',
    'Revisa la cuota en tu casa antes de apostar: si bajó de la indicada, la ventaja puede haber desaparecido.',
    'Una apuesta perdida no cambia el plan: se juzga a fin de mes, no partido a partido.',
  ]
  return tips[new Date(plan.day).getDate() % tips.length]
}

/** Lo que apostaste de verdad: el contador del mes usa esto si lo registras. */
function RealBetForm({ item, day, onSaved }: { item: PlanItem; day: string; onSaved: () => void }) {
  const [stake, setStake] = useState(String(item.real?.stake ?? item.stake))
  const [odds, setOdds] = useState(String(item.real?.odds ?? item.odds))
  const [error, setError] = useState(false)
  const save = (s: number, o: number) => {
    setError(false)
    saveRealBet(day, item.ref_id, s, o).then(onSaved).catch(() => setError(true))
  }
  const field = 'min-h-11 w-24 rounded-lg border border-ink-600 bg-ink-900 px-2 font-mono text-sm text-fg focus:border-lime focus:outline-none'
  return (
    <div className="flex flex-wrap items-end gap-2 border-t border-ink-700 pt-3 text-xs text-muted">
      <label className="flex flex-col gap-1">
        Aposté ($)
        <input className={field} inputMode="numeric" value={stake} onChange={(e) => setStake(e.target.value)} />
      </label>
      <label className="flex flex-col gap-1">
        Cuota real
        <input className={field} inputMode="decimal" value={odds} onChange={(e) => setOdds(e.target.value)} />
      </label>
      <button
        type="button"
        onClick={() => save(Number(stake), Number(odds.replace(',', '.')))}
        className="min-h-11 cursor-pointer rounded-lg border border-ink-500 px-3 text-sm font-semibold text-fg hover:border-lime hover:text-lime"
      >
        Guardar
      </button>
      <button
        type="button"
        onClick={() => save(0, 0)}
        className="min-h-11 cursor-pointer rounded-lg px-3 text-sm text-muted hover:text-fg"
      >
        No la aposté
      </button>
      {item.real && (
        <span className="pb-3 text-win">{item.real.stake ? `Registrada: ${cop(item.real.stake)} a ${item.real.odds.toFixed(2)}` : 'Registrada: no apostada'}</span>
      )}
      {error && <span className="pb-3 text-loss">No se pudo guardar</span>}
    </div>
  )
}

function Option({ item, index, day, onSaved }: { item: PlanItem; index: number; day?: string; onSaved?: () => void }) {
  const teams = { home: item.home, away: item.away }
  const line = formatSelection(item.market, item.selection, teams)
  return (
    <article className="cyber-card flex flex-col gap-3 rounded-2xl p-5">
      <div className="flex flex-wrap items-center gap-2">
        <span className="flex size-7 items-center justify-center rounded-lg bg-gold font-mono text-sm font-black text-ink-950">{index + 1}</span>
        <h3 className="m-0 min-w-0 flex-1 text-base font-bold text-fg">
          Opción {index + 1}: {item.player ? `${item.player} · ` : ''}
          {line}
        </h3>
        {item.result && (
          <span className={`flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-bold ${
            item.result === 'WON' ? 'border-win/40 bg-win/10 text-win' : item.result === 'LOST' ? 'border-loss/40 bg-loss/10 text-loss' : 'border-ink-500 text-muted'
          }`}>
            <Icon name={item.result === 'WON' ? 'check' : item.result === 'LOST' ? 'x' : 'alert'} size={12} strokeWidth={2.4} />
            {item.result === 'WON' ? `Ganada ${signedCop(item.stake * (item.odds - 1))}` : item.result === 'LOST' ? `Perdida ${signedCop(-item.stake)}` : 'Anulada'}
          </span>
        )}
        <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${item.validated ? 'border-win/40 text-win' : 'border-ink-500 text-muted'}`}>
          {item.section}
        </span>
      </div>
      <dl className="m-0 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-xs text-muted">Partido / Competición</dt>
          <dd className="m-0 text-fg-2">
            {item.home} vs {item.away} · {item.league} · <span className="font-mono">{time(item.kickoff)}</span>
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Mercado / Línea</dt>
          <dd className="m-0 text-fg-2">
            {formatMarket(item.market)} · {line}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Cuota</dt>
          <dd className="m-0 font-mono text-lg font-bold text-fg">
            {item.odds.toFixed(2)} <span className="text-xs font-normal text-muted">{item.bookmaker}</span>
          </dd>
          {item.min_odds != null && (
            <dd className="m-0 text-xs font-semibold text-warn">Apuesta solo si paga {item.min_odds.toFixed(2)} o más</dd>
          )}
          {!item.result && (
            <dd className="m-0">
              <NowOdds issued={item.odds} current={item.current_odds} at={item.current_odds_at} gone={item.line_gone}
                       min={item.min_odds} bookmaker={item.bookmaker} />
            </dd>
          )}
        </div>
        <div>
          <dt className="text-xs text-muted">Asignación (stake)</dt>
          <dd className="m-0 font-mono text-lg font-bold text-gold">
            {cop(item.stake)} <span className="text-xs font-normal text-muted">({Math.round((item.stake / 30000) * 100)} % del presupuesto)</span>
          </dd>
        </div>
      </dl>
      <p className="m-0 text-sm leading-relaxed text-muted">
        <strong className="text-fg-2">Justificación: </strong>
        {item.justification}
      </p>
      {day && onSaved && <RealBetForm item={item} day={day} onSaved={onSaved} />}
    </article>
  )
}

/** Apartado "Plan del día": presupuesto diario repartido entre los picks. */
export function PlanView({ dayOffset, onDay, refreshKey, onEvaluate, evaluating, onFreshOdds, children }: {
  dayOffset: DayOffset
  onDay: (d: DayOffset) => void
  refreshKey: number
  onEvaluate: () => void     // trae resultados de la NBA: gratis, no gasta consultas
  evaluating: boolean
  onFreshOdds: () => void    // cuotas de Betano: gasta la cuota de baloncesto, aparte
  children?: ReactNode
}) {
  const [state, setState] = useState<{ status: 'loading' } | { status: 'error'; message: string } | { status: 'ready'; plan: DayPlan }>({ status: 'loading' })
  const day = localDay(dayOffset)
  const [saved, setSaved] = useState(0)

  useEffect(() => {
    let alive = true
    getPlan(day)
      .then((plan) => alive && setState({ status: 'ready', plan }))
      .catch((err) => alive && setState({ status: 'error', message: err.message ?? 'No se pudo conectar con la API' }))
    return () => {
      alive = false
    }
  }, [day, refreshKey, saved])

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-5">
        <div className="flex flex-col gap-1.5">
          <span className="text-xs font-semibold tracking-[0.14em] text-gold uppercase">Plan de apuestas NBA · gestión de banca</span>
          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <h1 className="m-0 font-display text-5xl leading-none font-extrabold tracking-tight sm:text-[56px]">{dayTitle(dayOffset)}</h1>
            <span className="text-[17px] text-muted">{dayDate(dayOffset)}</span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={onEvaluate}
            disabled={evaluating}
            className="flex min-h-11 cursor-pointer items-center gap-2 rounded-xl bg-gold px-4 text-sm font-bold text-ink-950 transition-opacity disabled:cursor-wait disabled:opacity-60"
          >
            <Icon name="check" size={16} strokeWidth={2.4} />
            {evaluating ? 'Evaluando…' : 'Evaluar resultados'}
          </button>
          <DayTabs value={dayOffset} onChange={onDay} />
        </div>
      </header>
      {children}

      {state.status === 'loading' && (
        <div className="flex min-h-60 items-center justify-center rounded-3xl border border-ink-600 bg-ink-850 text-sm text-muted">
          Armando el plan de {dayLabel(dayOffset)}...
        </div>
      )}
      {state.status === 'error' && (
        <div className="rounded-3xl border border-loss-line bg-loss/5 p-6 text-sm text-fg-2">
          No se pudo cargar el plan: {state.message}. Si acabas de actualizar, reinicia el backend (start.bat).
        </div>
      )}
      {state.status === 'ready' && <PlanBody plan={state.plan} onSaved={() => setSaved((n) => n + 1)} onFreshOdds={onFreshOdds} />}
    </>
  )
}

function PlanBody({ plan, onSaved, onFreshOdds }: { plan: DayPlan; onSaved: () => void; onFreshOdds: () => void }) {
  const m = plan.month
  return (
    <>
      {(plan.yesterday || plan.recovery) && (
        <section aria-label="Ayer y recuperación" className="flex flex-col gap-1 rounded-2xl border border-ink-600 bg-ink-850 px-5 py-4 text-sm text-fg-2">
          {plan.yesterday && (
            <span>
              <strong>Ayer:</strong> apostado {cop(plan.yesterday.stake)} · {plan.yesterday.won} ganadas, {plan.yesterday.lost} perdidas
              {plan.yesterday.pending ? `, ${plan.yesterday.pending} pendientes` : ''} ·{' '}
              <span className={`font-mono font-semibold ${plan.yesterday.profit > 0 ? 'text-win' : plan.yesterday.profit < 0 ? 'text-loss' : 'text-muted'}`}>
                {signedCop(plan.yesterday.profit)}
              </span>
            </span>
          )}
          {plan.recovery && (
            <span>
              <strong>Por recuperar en el mes:</strong> {cop(plan.recovery.deficit)}.{' '}
              {plan.recovery.days_at_today_rate
                ? `Con la ventaja esperada de hoy, unos ${plan.recovery.days_at_today_rate} días de plan, sin subir montos.`
                : 'Hoy no hay ventaja esperada para recuperar: mejor no forzar apuestas.'}
            </span>
          )}
        </section>
      )}

      <section aria-label="Presupuesto" className="grid gap-3 sm:grid-cols-3">
        <div className="cyber-card flex flex-col gap-1 rounded-2xl px-5 py-4">
          <span className="text-xs font-semibold tracking-wider text-muted uppercase">Presupuesto disponible hoy</span>
          <span className="font-mono text-2xl font-bold text-fg">{cop(plan.day_budget)}</span>
          {plan.prudent && <span className="text-xs text-warn">Modo prudente: la mitad, por el freno de pérdidas del mes</span>}
        </div>
        <div className="cyber-card flex flex-col gap-1 rounded-2xl px-5 py-4">
          <span className="text-xs font-semibold tracking-wider text-muted uppercase">Meta del día (ganancia esperada)</span>
          <span className="font-mono text-2xl font-bold text-lime">{signedCop(plan.expected_profit)}</span>
          <span className="text-xs text-muted">Promedio esperado según el sistema, no una promesa</span>
        </div>
        <div className="cyber-card flex flex-col gap-1 rounded-2xl px-5 py-4">
          <span className="text-xs font-semibold tracking-wider text-muted uppercase">Mes en curso</span>
          <span className={`font-mono text-2xl font-bold ${m.profit > 0 ? 'text-win' : m.profit < 0 ? 'text-loss' : 'text-fg'}`}>{signedCop(m.profit)}</span>
          <span className="text-xs text-muted">
            {m.days} {m.days === 1 ? 'día' : 'días'} con plan · apostado {cop(m.staked)}
            {m.roi != null ? ` · rendimiento ${m.roi > 0 ? '+' : ''}${(m.roi * 100).toFixed(1)} %` : ''}
          </span>
        </div>
      </section>

      <section aria-label="Selección de líneas recomendadas" className="flex flex-col gap-3">
        <h2 className="m-0 text-xs font-semibold tracking-[0.12em] text-faint uppercase">Líneas NBA recomendadas ({plan.items.length})</h2>
        {plan.items.length ? (
          plan.items.map((item, i) => <Option key={`${item.kind}-${item.ref_id}`} item={item} index={i} day={plan.day} onSaved={onSaved} />)
        ) : (
          <div className="flex flex-col items-center gap-2 rounded-3xl border border-dashed border-ink-500 bg-ink-850 p-8 text-center">
            <Icon name="ticketOff" size={28} className="text-faint" />
            <p className="m-0 font-bold text-fg">Hoy no se apuesta (todavía)</p>
            <p className="m-0 max-w-lg text-sm text-muted">
              No hay líneas NBA con ventaja en Betano o Bwin, o sus partidos ya empezaron. Betano publica las líneas en la tarde: trae
              las cuotas con «Cuotas Betano / Pinnacle (NBA)» y vuelve aquí; las que salgan se agregan al plan.
            </p>
          </div>
        )}
      </section>

      {plan.draft_items.length > 0 && (
        <section aria-label="Borrador" className="flex flex-col gap-3 rounded-3xl border border-dashed border-ink-500 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-col gap-1">
              <h2 className="m-0 text-xs font-semibold tracking-[0.12em] text-warn uppercase">Borrador: todavía no apostar</h2>
              <p className="m-0 text-sm text-muted">
                {plan.odds_age_hours != null ? `Estas cuotas son de hace ${plan.odds_age_hours.toFixed(1)} h. ` : ''}
                Una línea entra al plan con cuotas de menos de 2 horas y a menos de 6 horas del partido: en la tarde, trae las cuotas y se emiten solas.
              </p>
            </div>
            <button
              type="button"
              onClick={onFreshOdds}
              className="min-h-11 cursor-pointer rounded-xl border border-ink-500 px-4 text-sm font-semibold text-fg hover:border-lime hover:text-lime"
            >
              Traer cuotas de Betano
            </button>
          </div>
          {plan.draft_items.map((item, i) => <Option key={`d-${item.ref_id}`} item={item} index={i} />)}
        </section>
      )}

      {plan.items.length > 0 && (
        <section aria-label="Proyección y gestión de riesgo" className="flex flex-col gap-3 rounded-3xl border border-ink-600 bg-ink-850 p-5">
          <h2 className="m-0 text-xs font-semibold tracking-[0.12em] text-faint uppercase">Proyección y gestión de riesgo</h2>
          <dl className="m-0 grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <dt className="text-xs text-muted">Inversión planeada</dt>
              <dd className="m-0 font-mono text-lg font-bold text-fg">{cop(plan.total_stake)}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Retorno si salen todas</dt>
              <dd className="m-0 font-mono text-lg font-bold text-fg">{cop(plan.potential_return)}</dd>
              <dd className="m-0 text-xs text-muted">ganancia {signedCop(plan.potential_return - plan.total_stake)}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Nivel de riesgo del día</dt>
              <dd className="m-0 font-mono text-lg font-bold text-fg">{plan.risk}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Resultado del día</dt>
              <dd className={`m-0 font-mono text-lg font-bold ${plan.profit == null ? 'text-muted' : plan.profit >= 0 ? 'text-win' : 'text-loss'}`}>
                {plan.profit == null ? 'Pendiente' : signedCop(plan.profit)}
              </dd>
            </div>
          </dl>
        </section>
      )}

      <p className="m-0 flex items-start gap-2 rounded-2xl border border-warn-line bg-warn-bg px-4 py-3 text-sm leading-relaxed text-warn-fg">
        <Icon name="alert" size={16} className="mt-0.5 shrink-0" />
        <span>
          <strong>Consejo de disciplina: </strong>
          {discipline(plan)} Freno del mes: si las pérdidas llegan a {cop(-m.stop_loss)}, el plan baja a la mitad. Recuerda que el CLV todavía
          no confirma que el sistema le gane a la casa: estas cifras son estimaciones, no ganancias aseguradas.
        </span>
      </p>

      {plan.history.length > 0 && (
        <section aria-label="Días del mes" className="flex flex-col gap-2">
          <h2 className="m-0 text-xs font-semibold tracking-[0.12em] text-faint uppercase">Camino a fin de mes</h2>
          <ul className="m-0 flex list-none flex-col divide-y divide-ink-700 rounded-2xl border border-ink-600 bg-ink-850 p-0">
            {plan.history.map((h) => (
              <li key={h.day} className="flex flex-wrap items-center gap-3 px-4 py-2.5 text-sm">
                <span className="font-mono text-muted">{h.day}</span>
                <span className="text-fg-2">
                  apostado {cop(h.stake)} · {h.won} ganadas, {h.lost} perdidas{h.pending ? `, ${h.pending} pendientes` : ''}
                </span>
                <span className="grow" />
                <span className={`font-mono font-semibold ${h.profit > 0 ? 'text-win' : h.profit < 0 ? 'text-loss' : 'text-muted'}`}>{signedCop(h.profit)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}
