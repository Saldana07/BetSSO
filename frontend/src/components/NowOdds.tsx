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
    <p className={`m-0 rounded-lg border border-warn/40 bg-warn/5 px-3 py-2 text-xs font-semibold text-warn ${className}`}>
      Cuota de {bookmaker ?? 'una casa de referencia'}: solo referencia, ahí no apuestas.
      {min != null ? ` En Betano apuéstala solo si paga ${min.toFixed(2)} o más.` : ' Búscala en Betano y compara.'}
    </p>
  )
}

export function NowOdds({ issued, current, at, gone, min, bookmaker, className = '' }: {
  issued: number
  current?: number | null
  at?: string | null
  gone?: boolean
  /** Por debajo de esta cuota ya no conviene. */
  min?: number | null
  bookmaker?: string | null
  className?: string
}) {
  if (!at) return null
  const book = bookmaker ?? 'la casa'
  if (gone || current == null) {
    return (
      <p className={`m-0 text-xs font-semibold text-warn ${className}`}>
        {book} ya no ofrece esta línea ({ago(at)}): la movió. No la apuestes a otra línea sin revisar.
      </p>
    )
  }
  const low = min != null && current < min
  const moved = Math.abs(current - issued) >= 0.005
  return (
    <p className={`m-0 text-xs ${low ? 'font-semibold text-loss' : moved ? 'text-warn' : 'text-muted'} ${className}`}>
      Ahora en {book}: <span className="font-mono font-bold">{current.toFixed(2)}</span>
      {moved && <> (se emitió a <span className="font-mono">{issued.toFixed(2)}</span>)</>} · {ago(at)}
      {low && <> · ya no conviene: pide {min!.toFixed(2)} o más</>}
    </p>
  )
}
