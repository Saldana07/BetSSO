import { useId, useRef } from 'react'
import { isNba as isNbaScope, resetTime } from '../format'
import type { ActionEstimates, ActionName, ActionStatus, Scope } from '../types'
import type { Actions } from '../useActions'
import { Icon } from './Icon'
import { Modal } from './Modal'

const FOOTBALL: { action: ActionName; label: string; help: string }[] = [
  { action: 'actualizar', label: 'Actualizar el día', help: 'Resultados, partidos, cuotas y picks de hoy y mañana, y la NBA. Se hace sola la primera vez que abres la página en el día.' },
  { action: 'cuotas', label: 'Refrescar cuotas', help: 'Cuotas nuevas de los partidos de las próximas 12 horas.' },
  { action: 'verificar', label: 'Verificar resultados', help: 'Trae cómo terminaron los partidos con picks.' },
  { action: 'completar', label: 'Completar datos', help: 'Usa las consultas que sobren para medir mejor el modelo.' },
]

const NBA: { action: ActionName; label: string; help: string }[] = [
  { action: 'nba_cuotas', label: 'Cuotas de Betano', help: 'Partidos, resultados y cuotas de las próximas 36 horas. Usa las consultas de baloncesto.' },
  { action: 'nba', label: 'Actualizar NBA', help: 'Calendario, resultados y líneas de ESPN, sin cuotas de Betano.' },
]

function cost(action: ActionName, est: ActionEstimates | null): string {
  if (action === 'nba') return 'gratis'
  if (!est) return ''
  const n = est[action].requests
  if (n === 0) return action === 'completar' ? 'hoy no sobran' : 'gratis'
  return `${action === 'completar' ? 'hasta ' : action === 'actualizar' ? '≈ ' : ''}${n} ${n === 1 ? 'consulta' : 'consultas'}`
}

function timeAgo(iso: string): string {
  const min = Math.round((Date.now() - new Date(iso).getTime()) / 60000)
  if (min < 1) return 'hace un momento'
  if (min < 60) return `hace ${min} min`
  const h = Math.round(min / 60)
  return h < 24 ? `hace ${h} h` : new Date(iso).toLocaleString('es-CO', { dateStyle: 'short', timeStyle: 'short' })
}

function LastRun({ status, latest }: { status: ActionStatus; latest: NonNullable<Actions['latest']> }) {
  const [action, r] = latest
  return (
    <details className="text-xs text-muted">
      <summary className="cursor-pointer py-1">
        <span className={r.ok ? 'text-win' : 'text-loss'}>{r.ok ? 'Bien' : 'Con errores'}</span>: {status.titles[action].replace(/ \(.*/, '')}, {timeAgo(r.finished_at)}
      </summary>
      <ul className="m-0 mt-1.5 flex list-none flex-col gap-1.5 p-0">
        {r.steps.map((s) => (
          <li key={s.label} className="flex gap-2">
            <Icon name={s.ok ? 'check' : 'x'} size={13} className={`mt-0.5 ${s.ok ? 'text-win' : 'text-loss'}`} />
            <span className="min-w-0 wrap-break-word">
              <span className="text-fg-2">{s.label}</span>
              {s.summary && ` · ${s.summary}`}
            </span>
          </li>
        ))}
      </ul>
    </details>
  )
}

/** Un solo botón para todo lo que trae datos: dentro, cada opción con lo que
 *  hace y las consultas que gastaría ahora. */
export function ActionMenu({ scope, actions, onReload }: { scope: Scope; actions: Actions; onReload: () => void }) {
  const { status, estimates, latest, run, confirm } = actions
  const id = useId()
  const menu = useRef<HTMLDivElement>(null)
  const nba = isNbaScope(scope)
  const running = status?.running ?? null
  const quota = status && (nba ? status.quota_basketball : status.quota)

  const pick = (fn: () => void) => () => {
    menu.current?.hidePopover()
    fn()
  }

  return (
    <>
      <button
        type="button"
        popoverTarget={id}
        className="flex min-h-11 items-center gap-2 rounded-xl bg-lime px-4 text-sm font-semibold text-ink-950 transition-colors hover:bg-lime/85"
      >
        <Icon name="refresh" size={16} strokeWidth={2.2} className={running ? 'animate-spin' : ''} />
        {running ? (running.step_index > 0 ? `Paso ${running.step_index} de ${running.steps}` : 'Arrancando') : 'Actualizar'}
      </button>
      <p role="status" className="sr-only">{running ? `${running.title}: ${running.step}` : ''}</p>

      <div ref={menu} id={id} popover="auto" className="menu w-96 max-w-[calc(100vw-2rem)] rounded-2xl border border-ink-600 bg-ink-850 p-2 text-fg shadow-2xl shadow-black/60">
        {running && (
          <p className="m-0 mb-1 rounded-xl bg-lime/10 px-3 py-2.5 text-[13px] text-lime">
            {running.title.replace(/ \(.*/, '')}: {running.step}
          </p>
        )}
        {(nba ? NBA : FOOTBALL).map(({ action, label, help }) => (
          <button
            key={action}
            type="button"
            disabled={!status || !!running || (action === 'completar' && estimates?.completar.requests === 0)}
            onClick={pick(() => run(action))}
            className="flex w-full flex-col gap-0.5 rounded-xl px-3 py-2.5 text-left transition-colors not-disabled:hover:bg-ink-750 disabled:opacity-50"
          >
            <span className="flex w-full items-baseline justify-between gap-3">
              <span className="text-sm font-semibold">{label}</span>
              <span className="shrink-0 text-xs text-muted">{cost(action, estimates)}</span>
            </span>
            <span className="text-[13px] leading-snug text-muted">{help}</span>
          </button>
        ))}
        <button type="button" onClick={pick(onReload)} className="flex w-full items-baseline justify-between gap-3 rounded-xl px-3 py-2.5 text-left transition-colors hover:bg-ink-750">
          <span className="text-sm font-semibold">Recargar la página</span>
          <span className="text-xs text-muted">gratis</span>
        </button>

        {status && (
          <div className="mt-2 flex flex-col gap-1 border-t border-ink-700 px-3 pt-3 pb-1.5 text-xs text-muted">
            <span className={quota && quota.used >= quota.limit ? 'text-warn' : ''}>
              Consultas de hoy: fútbol {status.quota.used}/{status.quota.limit}, baloncesto {status.quota_basketball.used}/{status.quota_basketball.limit}. Vuelven a las {resetTime(status)}
            </span>
            {latest && <LastRun status={status} latest={latest} />}
          </div>
        )}
      </div>

      {confirm && (
        <Modal key={confirm.text} labelledBy={`${id}-confirm`} onClose={confirm.cancel} className="w-[min(26rem,calc(100vw-2rem))] rounded-2xl">
          <form method="dialog" className="flex flex-col gap-5 p-6">
            <h2 id={`${id}-confirm`} className="m-0 text-base leading-snug font-semibold">{confirm.text}</h2>
            <div className="flex justify-end gap-2">
              <button type="submit" className="min-h-11 rounded-xl px-4 text-sm font-medium text-fg-2 hover:bg-ink-800">Cancelar</button>
              <button type="submit" onClick={confirm.accept} className="min-h-11 rounded-xl bg-lime px-4 text-sm font-semibold text-ink-950 hover:bg-lime/85">Sí, seguir</button>
            </div>
          </form>
        </Modal>
      )}
    </>
  )
}
