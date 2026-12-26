/** La cuota de AHORA en la casa, al lado de la de emisión del pick: un pick
 *  emitido conserva su cuota (así se cuenta), pero se apuesta a la de ahora. */
export function ago(iso: string): string {
  const min = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000))
  if (min < 60) return `hace ${min} min`
  const h = Math.floor(min / 60)
  return `hace ${h} h${min % 60 ? ` ${min % 60} min` : ''}`
}

/** Pick con cuota de Bet365 (referencia): dónde y desde cuánto apostarlo. */
export function ReferenceNote({ bookmaker, min, className = '' }: { bookmaker?: string | null; min?: number | null; className?: string }) {
  return (
    <span className={`block text-[13px] text-warn ${className}`}>
      Cuota de {bookmaker ?? 'una casa de referencia'}: solo referencia, ahí no apuestas.
      {min != null ? ` En Betano apuéstala solo si paga ${min.toFixed(2)} o más.` : ' Búscala en Betano y compara.'}
    </span>
  )
}

export function NowOdds({ issued, current, at, gone, min, bookmaker, quiet = false, className = '' }: {
  issued: number
  current?: number | null
  at?: string | null
  gone?: boolean
  /** Por debajo de esta cuota ya no conviene. */
  min?: number | null
  bookmaker?: string | null
  /** En listas: solo se dice algo si la cuota cambió. */
  quiet?: boolean
  className?: string
}) {
  if (!at) return null
  const book = bookmaker ?? 'la casa'
  if (gone || current == null) {
    return (
      <span className={`block text-[13px] text-warn ${className}`}>
        {book} ya no ofrece esta línea ({ago(at)}): la movió. No la apuestes a otra línea sin revisar.
      </span>
    )
  }
  const low = min != null && current < min
  const moved = Math.abs(current - issued) >= 0.005
  if (quiet && !moved && !low) return null
  return (
    <span className={`block text-[13px] ${low ? 'text-loss' : moved ? 'text-warn' : 'text-muted'} ${className}`}>
      Ahora en {book}: <span className="font-semibold tabular-nums">{current.toFixed(2)}</span>
      {moved && <> (se emitió a <span className="tabular-nums">{issued.toFixed(2)}</span>)</>} · {ago(at)}
      {low && <> · ya no conviene: pide {min!.toFixed(2)} o más</>}
    </span>
  )
}
