import type { DailyCandidate, ExtraLine, PickOfTheDay, PriceTrialResponse, Scope } from '../types'
import { BetPanel, BetRow, BetSection, signedPct } from './BetList'
import { NowOdds, ReferenceNote } from './NowOdds'

const key = (p: { match_id: number; market: string; selection: string }) => `${p.match_id}-${p.market}-${p.selection}`

function PickRow({ pick, onOpen }: { pick: PickOfTheDay; onOpen: (p: PickOfTheDay) => void }) {
  return (
    <BetRow
      bet={{ ...pick, odds: pick.bookmaker_odds, stake: pick.kelly_fraction }}
      stat={
        pick.probable
          ? { value: `${(pick.model_probability * 100).toFixed(0)}%`, label: 'probable' }
          : { value: signedPct(pick.expected_value), label: 'ventaja', good: pick.expected_value > 0 }
      }
      onOpen={() => onOpen(pick)}
    >
      {!pick.is_settled && (
        <NowOdds quiet issued={pick.bookmaker_odds} current={pick.current_odds} at={pick.current_odds_at} gone={pick.line_gone} min={pick.min_odds} bookmaker={pick.bookmaker} />
      )}
      {pick.reference_only && !pick.is_settled && <ReferenceNote bookmaker={pick.bookmaker} min={pick.min_odds} />}
    </BetRow>
  )
}

const VALUE_NOTE: Record<Scope, string> = {
  europa: 'La cuota paga más de lo justo según las demás casas.',
  colombia: 'Opinión de un modelo propio, todavía sin validar.',
  nba: 'La cuota paga más de lo justo según Pinnacle.',
  nba_players: 'La cuota paga más de lo justo según las demás casas.',
}

/** Lo que hay para apostar hoy, de lo más respaldado a lo menos. */
export function PicksView({ scope, picks, candidates, trial, onPick, onExtra }: {
  scope: Scope
  picks: PickOfTheDay[]
  candidates: DailyCandidate[]
  trial: PriceTrialResponse | null
  onPick: (p: PickOfTheDay) => void
  onExtra: (l: ExtraLine) => void
}) {
  const value = picks.filter((p) => !p.probable)
  const probable = picks.filter((p) => p.probable)
  const shown = new Set(picks.map(key))
  const others = candidates.filter((c) => !shown.has(key(c)))
  const extra = trial?.extra_lines ?? []

  return (
    <div className="flex flex-col gap-9">
      {value.length > 0 && (
        <BetSection title="Con ventaja" tag="A prueba" note={VALUE_NOTE[scope]}>
          {value.map((p) => <PickRow key={key(p)} pick={p} onOpen={onPick} />)}
        </BetSection>
      )}
      {probable.length > 0 && (
        <BetSection title="Muy probables" tag="A prueba" note="60 % o más según las demás casas, a un precio justo.">
          {probable.map((p) => <PickRow key={key(p)} pick={p} onOpen={onPick} />)}
        </BetSection>
      )}
      {extra.length > 0 && (
        <BetSection title="Goles, córners y faltas" tag="Sin ventaja comprobada" note="La línea mejor pagada de cada partido. Apuesta mínima.">
          {extra.map((l) => (
            <BetRow key={key(l)} bet={l} stat={{ value: `${(l.probability * 100).toFixed(0)}%`, label: 'probable' }} onOpen={() => onExtra(l)} />
          ))}
        </BetSection>
      )}
      {others.length > 0 && (
        <details className="group flex flex-col">
          <summary className="disclosure">Otros candidatos ({others.length})</summary>
          <div className="pt-3">
            <BetPanel>
              {others.map((c) => <PickRow key={key(c)} pick={c} onOpen={onPick} />)}
            </BetPanel>
          </div>
        </details>
      )}
    </div>
  )
}
