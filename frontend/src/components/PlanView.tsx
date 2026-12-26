import { useState, type FormEvent } from 'react'
import { getPlan, localDay, saveRealBet } from '../api'
import { hour, type DayOffset } from '../format'
import type { DayPlan, PlanItem } from '../types'
import { useApi } from '../useApi'
import { Empty, Loading } from './BetList'
import { Card, Note, Stats, toneOf } from './Card'
import { Icon } from './Icon'
import { betLabel } from './MarketLabel'
import { NowOdds } from './NowOdds'
import { BackendError } from './ScopePage'

const cop = (v: number) => v.toLocaleString('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 })
const signedCop = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${cop(Math.abs(v))}`

/** Un consejo según cómo va el día y el mes. */
function discipline(plan: DayPlan): string {
  if (plan.prudent) return 'Vas en pérdida este mes: hoy se apuesta la mitad. No persigas lo perdido.'
  if (plan.yesterday && plan.yesterday.profit < 0) return 'Ayer se perdió: hoy no se sube el monto para recuperar.'
  if (!plan.items.length) return 'Lo que no se apuesta hoy no se acumula para mañana.'
  if (plan.month.profit > 0) return 'Vas ganando en el mes: no subas el presupuesto por la racha.'
  return 'Apuesta solo lo asignado, y revisa la cuota en tu casa antes: si bajó, la ventaja puede haber desaparecido.'
}

/** Lo que apostaste de verdad: el contador del mes usa esto si lo registras. */
function RealBetForm({ item, day, onSaved }: { item: PlanItem; day: string; onSaved: () => void }) {
  const [stake, setStake] = useState(String(item.real?.stake ?? item.stake))
  const [odds, setOdds] = useState(String(item.real?.odds ?? item.odds))
  const [error, setError] = useState<string | null>(null)
  const save = (s: number, o: number) => {
    setError(null)
    saveRealBet(day, item.ref_id, s, o).then(onSaved).catch(() => setError('No se pudo guardar.'))
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const s = Number(stake.replace(/[.\s]/g, '').replace(',', '.'))
    const o = Number(odds.replace(',', '.'))
    if (!(s > 0) || !(o > 1)) return setError('Escribe un monto y una cuota mayor que 1.')
    save(s, o)
  }
  const field = 'min-h-11 w-28 rounded-xl border border-ink-600 bg-ink-950 px-3 text-sm text-fg tabular-nums'
  return (
    <details>
      <summary className="disclosure text-sm">
        {item.real ? (item.real.stake ? `Registrada: ${cop(item.real.stake)} a ${item.real.odds.toFixed(2)}` : 'Registrada: no apostada') : 'Registrar lo que aposté'}
      </summary>
      <form onSubmit={submit} className="flex flex-wrap items-end gap-2.5 pt-1 pb-1 text-[13px] text-muted">
        <label className="flex flex-col gap-1.5">
          Monto ($)
          <input className={field} inputMode="numeric" value={stake} onChange={(e) => setStake(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1.5">
          Cuota
          <input className={field} inputMode="decimal" value={odds} onChange={(e) => setOdds(e.target.value)} />
        </label>
        <button type="submit" className="min-h-11 rounded-xl border border-ink-500 px-4 text-sm font-medium text-fg hover:bg-ink-800">Guardar</button>
        <button type="button" onClick={() => save(0, 0)} className="min-h-11 rounded-xl px-3 text-sm hover:text-fg">No la aposté</button>
        {error && <span role="alert" className="w-full text-loss">{error}</span>}
      </form>
    </details>
  )
}

function Option({ item, day, onSaved }: { item: PlanItem; day?: string; onSaved?: () => void }) {
  const won = item.result === 'WON'
  const lost = item.result === 'LOST'
  return (
    <li className="flex flex-col gap-2 px-4 py-4 sm:px-5">
      <div className="flex items-start justify-between gap-5">
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="text-[15px] leading-snug font-semibold">
            {betLabel(item.market, item.selection, { home: item.home, away: item.away }, item.player)}
          </span>
          <span className="text-[13px] text-muted">{item.home} vs {item.away} · {hour(item.kickoff)}</span>
          <span className="text-[13px] text-muted">
            Cuota <span className="font-semibold text-fg tabular-nums">{item.odds.toFixed(2)}</span> en {item.bookmaker}
            {item.min_odds != null && !item.result && `; por menos de ${item.min_odds.toFixed(2)}, no`}
          </span>
          {!item.result && <NowOdds quiet issued={item.odds} current={item.current_odds} at={item.current_odds_at} gone={item.line_gone} min={item.min_odds} bookmaker={item.bookmaker} />}
        </div>
        <div className="flex shrink-0 flex-col items-end gap-0.5">
          <span className="text-lg leading-tight font-bold tabular-nums">{cop(item.stake)}</span>
          {item.result && (
            <span className={`flex items-center gap-1 text-[13px] font-semibold ${won ? 'text-win' : lost ? 'text-loss' : 'text-muted'}`}>
              <Icon name={won ? 'check' : lost ? 'x' : 'alert'} size={13} strokeWidth={2.4} />
              {won ? `Ganada ${signedCop(item.stake * (item.odds - 1))}` : lost ? 'Perdida' : 'Anulada'}
            </span>
          )}
        </div>
      </div>
      <div className="flex flex-wrap items-start gap-x-8">
      <details>
        <summary className="disclosure text-sm">Por qué</summary>
        <p className="m-0 max-w-3xl pb-1 text-sm leading-relaxed text-muted">{item.justification}</p>
      </details>
      {day && onSaved && <RealBetForm key={`${item.real?.stake}-${item.real?.odds}`} item={item} day={day} onSaved={onSaved} />}
      </div>
    </li>
  )
}

const panel = 'm-0 list-none divide-y divide-ink-700 overflow-clip rounded-2xl border border-ink-700 bg-ink-900 p-0'

/** Apartado "Plan del día": presupuesto diario repartido entre los picks de la NBA. */
export function PlanView({ dayOffset, refreshKey, onFreshOdds }: {
  dayOffset: DayOffset
  refreshKey: number
  onFreshOdds: () => void    // cuotas de Betano: gasta la cuota de baloncesto, aparte
}) {
  const day = localDay(dayOffset)
  const [saved, setSaved] = useState(0)
  const { data: plan, error, loading } = useApi(day, (s) => getPlan(day, s), `${refreshKey}:${saved}`)
  if (loading) return <Loading rows={3} />
  if (!plan) return <BackendError error={error!} />
  const m = plan.month

  return (
    <div className="flex flex-col gap-7">
      <Card title="Presupuesto" note={`${discipline(plan)} Las ganancias esperadas son estimaciones: el sistema todavía no demuestra que le gane a la casa.`}>
        <Stats
          items={[
            { label: 'Para hoy', value: cop(plan.day_budget), note: plan.prudent ? 'la mitad, por prudencia' : plan.total_stake ? `${cop(plan.total_stake)} repartidos` : undefined },
            { label: 'Ganancia esperada', value: signedCop(plan.expected_profit), note: plan.items.length ? `si salen todas, ${signedCop(plan.potential_return - plan.total_stake)}` : undefined },
            ...(plan.profit != null ? [{ label: 'Resultado del día', value: signedCop(plan.profit), tone: toneOf(plan.profit) }] : []),
            { label: 'Este mes', value: signedCop(m.profit), tone: toneOf(m.profit), note: `apostado ${cop(m.staked)}`, help: `Si las pérdidas del mes llegan a ${cop(-m.stop_loss)}, el plan baja a la mitad.` },
          ]}
        />
      </Card>

      {plan.items.length ? (
        <section className="flex flex-col gap-3">
          <h2 className="m-0 text-base font-semibold">Apuestas del día</h2>
          <ul className={panel}>{plan.items.map((item) => <Option key={`${item.kind}-${item.ref_id}`} item={item} day={plan.day} onSaved={() => setSaved((n) => n + 1)} />)}</ul>
        </section>
      ) : (
        <Empty
          title={dayOffset === -1 ? 'Ayer no hubo apuestas en el plan' : dayOffset === 1 ? 'El plan de mañana aún no está' : 'Hoy no se apuesta, por ahora'}
          body={dayOffset === -1 ? undefined : 'Betano publica las líneas de la NBA en la tarde. Las que salgan con ventaja se agregan aquí.'}
          actions={dayOffset === 0 && !plan.draft_items.length ? [{ label: 'Traer cuotas de Betano', onClick: onFreshOdds }] : []}
        />
      )}

      {plan.draft_items.length > 0 && (
        <section className="flex flex-col gap-3">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="flex flex-col gap-0.5">
              <h2 className="m-0 text-base font-semibold">Borrador: todavía no apostar</h2>
              <p className="m-0 text-sm text-muted">
                {plan.odds_age_hours != null && `Cuotas de hace ${plan.odds_age_hours.toFixed(1)} h. `}Entran al plan con cuotas frescas y a menos de 6 horas del partido.
              </p>
            </div>
            <button type="button" onClick={onFreshOdds} className="min-h-11 rounded-xl border border-ink-500 px-4 text-sm font-medium hover:bg-ink-800">Traer cuotas de Betano</button>
          </div>
          <ul className={panel}>{plan.draft_items.map((item) => <Option key={`d-${item.ref_id}`} item={item} />)}</ul>
        </section>
      )}

      {plan.recovery && (
        <Note>
          Este mes faltan {cop(plan.recovery.deficit)} para quedar en cero.{' '}
          {plan.recovery.days_at_today_rate ? `Con la ventaja esperada de hoy serían unos ${plan.recovery.days_at_today_rate} días, sin subir montos.` : 'Hoy no hay ventaja para recuperarlos: mejor no forzar.'}
        </Note>
      )}

      {plan.history.length > 0 && (
        <details>
          <summary className="disclosure">Días del mes ({plan.history.length})</summary>
          <ul className={`${panel} mt-2`}>
            {plan.history.map((h) => (
              <li key={h.day} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-4 py-3 text-sm sm:px-5">
                <span className="text-fg-2 tabular-nums">
                  {h.day}
                  <span className="text-muted"> · {cop(h.stake)}, {h.won} ganadas y {h.lost} perdidas{h.pending ? `, ${h.pending} pendientes` : ''}</span>
                </span>
                <span className={`font-semibold tabular-nums ${toneOf(h.profit)}`}>{signedCop(h.profit)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
