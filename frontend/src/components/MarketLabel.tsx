import { MARKET_LABELS, SELECTION_LABELS } from '../types'

function line(market: string, prefix: string): string {
  return market.slice(prefix.length)
}

// Mercados de conteo: prefijo -> nombre de la estadística (plural).
const COUNT_STATS: Record<string, string> = {
  CORNERS_OU_: 'córners',
  SHOTS_OU_: 'tiros',
  SOT_OU_: 'tiros a puerta',
  CARDS_OU_: 'tarjetas',
  FOULS_OU_: 'faltas',
}

function countStat(market: string): { prefix: string; name: string } | null {
  for (const [prefix, name] of Object.entries(COUNT_STATS)) {
    if (market.startsWith(prefix)) return { prefix, name }
  }
  return null
}

/** Línea del local de un hándicap vista desde la selección: el visitante la
 *  tiene con el signo invertido (local -5.5 = visitante +5.5). */
function sideLine(homeLine: string, selection: string): string {
  if (selection === 'HOME') return homeLine.startsWith('-') ? homeLine : `+${homeLine}`
  return homeLine.startsWith('-') ? `+${homeLine.slice(1)}` : `-${homeLine}`
}

// Líneas de jugadores: "P1629029_PRA_45.5" (jugador, estadística, línea).
const PROP_STATS: Record<string, string> = {
  PTS: 'puntos',
  REB: 'rebotes',
  AST: 'asistencias',
  FG3M: 'triples',
  PR: 'puntos + rebotes',
  PA: 'puntos + asistencias',
  RA: 'rebotes + asistencias',
  PRA: 'puntos + rebotes + asistencias',
}

function propMarket(market: string): { stat: string; line: string } | null {
  const m = /^P\d+_([A-Z0-9]+)_([\d.]+)$/.exec(market)
  return m && PROP_STATS[m[1]] ? { stat: PROP_STATS[m[1]], line: m[2] } : null
}

export function formatMarket(market: string): string {
  if (MARKET_LABELS[market]) return MARKET_LABELS[market]
  const prop = propMarket(market)
  if (prop) return `Línea de jugador · ${prop.stat}`
  // NBA
  if (market.startsWith('SPREAD_')) return `Hándicap de puntos (local ${sideLine(line(market, 'SPREAD_'), 'HOME')})`
  if (market.startsWith('TOTAL_')) return `Más/menos de ${line(market, 'TOTAL_')} puntos`
  const stat = countStat(market)
  if (stat) return `Más/menos de ${line(market, stat.prefix)} ${stat.name}`
  if (market.startsWith('TEAM_OU_HOME_')) return `Goles del local (línea ${line(market, 'TEAM_OU_HOME_')})`
  if (market.startsWith('TEAM_OU_AWAY_')) return `Goles del visitante (línea ${line(market, 'TEAM_OU_AWAY_')})`
  if (market.startsWith('OU_')) return `Más/menos de ${line(market, 'OU_')} goles`
  if (market.startsWith('AH_')) return `Hándicap asiático (local ${line(market, 'AH_')})`
  return market
}

export interface Teams {
  home: string
  away: string
}

/** La selección en palabras. Con `teams`, "Local"/"Visitante" pasan a ser el
 *  nombre del equipo: "Empate o Millonarios" en vez de "Empate o visitante". */
export function formatSelection(market: string, selection: string, teams?: Teams): string {
  const side = (sel: string) =>
    teams && sel === 'HOME' ? teams.home : teams && sel === 'AWAY' ? teams.away : (SELECTION_LABELS[sel] ?? sel)
  if (teams && market === 'DOUBLE_CHANCE') {
    if (selection === '1X') return `${teams.home} o empate`
    if (selection === 'X2') return `Empate o ${teams.away}`
    if (selection === '12') return `${teams.home} o ${teams.away}`
  }
  const prop = propMarket(market)
  if (prop) return `${SELECTION_LABELS[selection] ?? selection} ${prop.line} ${prop.stat}`
  const stat = countStat(market)
  if (stat) return `${SELECTION_LABELS[selection] ?? selection} ${line(market, stat.prefix)} ${stat.name}`
  if (market.startsWith('TEAM_OU_')) {
    const l = market.replace(/^TEAM_OU_(HOME|AWAY)_/, '')
    const label = `${SELECTION_LABELS[selection] ?? selection} ${l} goles`
    // Goles de UN equipo: sin su nombre se confunde con el total del partido.
    const team = market.startsWith('TEAM_OU_HOME_') ? teams?.home : teams?.away
    return team ? `${team}: ${label.charAt(0).toLowerCase()}${label.slice(1)}` : label
  }
  if (market.startsWith('OU_')) return `${SELECTION_LABELS[selection] ?? selection} ${line(market, 'OU_')} goles`
  if (market.startsWith('AH_')) {
    const l = line(market, 'AH_')
    // La línea es del local; para el visitante se muestra con el signo invertido.
    const shown = selection === 'HOME' ? l : l.startsWith('-') ? `+${l.slice(1)}` : `-${l.slice(1)}`
    return `${side(selection)} ${shown}`
  }
  if (market === 'EXACT_SCORE') return selection.replace('-', ' – ')
  if (market.startsWith('SPREAD_')) return `${side(selection)} ${sideLine(line(market, 'SPREAD_'), selection)}`
  if (market.startsWith('TOTAL_')) return `${SELECTION_LABELS[selection] ?? selection} ${line(market, 'TOTAL_')} puntos`
  return side(selection)
}

/** La apuesta completa en una frase, sin tener que leer aparte el mercado:
 *  "Gana Millonarios", "Ambos marcan: sí", "Más de 2.5 goles". */
export function betLabel(market: string, selection: string, teams: Teams, player?: string | null): string {
  const text = formatSelection(market, selection, teams)
  if (player) return `${player}: ${text.charAt(0).toLowerCase()}${text.slice(1)}`
  if ((market === '1X2' || market === 'ML') && selection !== 'DRAW') return `Gana ${text}`
  if (market === 'BTTS') return `Ambos marcan: ${text.toLowerCase()}`
  if (market === 'EXACT_SCORE') return `Marcador ${text}`
  if (market.startsWith('AH_')) return `${text} (hándicap)`
  return text
}
