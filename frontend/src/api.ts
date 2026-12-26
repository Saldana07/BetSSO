import type {
  ActionEstimates,
  ActionName,
  ActionStatus,
  DailyCandidate,
  MatchMarkets,
  ColombiaStatus,
  ComboDay,
  DayPlan,
  ModelLines,
  PriceTrialResponse,
  RealOddsCheck,
  MatchSummary,
  ModelVsMarket,
  NbaStatus,
  Performance,
  PickOfTheDay,
  Scope,
  Simulation,
} from './types'

class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(path, { signal })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new ApiError(body.detail ?? `Error ${res.status}`, res.status)
  }
  return res.json() as Promise<T>
}

export { ApiError }

/** Zona horaria del navegador (IANA, ej. America/Bogota). La API la usa para
 *  que "hoy" sea el hoy del usuario y no el de UTC: a las 9 pm en Colombia ya
 *  es "mañana" en UTC y la app mostraba vacío. */
export const LOCAL_TZ: string = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'

/** Fecha LOCAL de hoy + offset días, como YYYY-MM-DD. */
export function localDay(offsetDays: number): string {
  const d = new Date()
  d.setDate(d.getDate() + offsetDays)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

function withParams(path: string, params: Record<string, string | undefined>): string {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v) q.set(k, v)
  const qs = q.toString()
  return qs ? `${path}?${qs}` : path
}

/** La NBA tiene su propia API (/api/nba) con las mismas respuestas (kind=player
 *  para las líneas de jugadores); fútbol usa /api/predictions con scope. */
function route(path: string, scope: Scope): [string, Record<string, string | undefined>] {
  if (scope === 'nba') return [`/api/nba${path}`, {}]
  if (scope === 'nba_players') return [`/api/nba${path}`, { kind: 'player' }]
  return [`/api/predictions${path}`, { scope }]
}

export function getTopPicks(day?: string, scope: Scope = 'europa', signal?: AbortSignal): Promise<PickOfTheDay[]> {
  const [path, extra] = route('/top-picks', scope)
  return getJson<PickOfTheDay[]>(withParams(path, { ...extra, day, tz: LOCAL_TZ }), signal)
}

export function getDailyCandidates(day?: string, scope: Scope = 'europa', signal?: AbortSignal): Promise<DailyCandidate[]> {
  const [path, extra] = route('/daily-candidates', scope)
  return getJson<DailyCandidate[]>(withParams(path, { ...extra, day, tz: LOCAL_TZ }), signal)
}

export function getPerformance(scope: Scope = 'europa', signal?: AbortSignal): Promise<Performance> {
  const [path, extra] = route('/performance', scope)
  return getJson<Performance>(withParams(path, extra), signal)
}

export function getNbaStatus(signal?: AbortSignal): Promise<NbaStatus> {
  return getJson<NbaStatus>('/api/nba/status', signal)
}

export interface NbaInjury {
  player: string
  status: string
  out: boolean
  comment: string
  date: string | null
}

export interface NbaInjuries {
  updated_at: string | null
  home_team: string
  away_team: string
  home: NbaInjury[]
  away: NbaInjury[]
}

export function getNbaInjuries(matchId: number, signal?: AbortSignal): Promise<NbaInjuries> {
  return getJson<NbaInjuries>(`/api/nba/games/${matchId}/injuries`, signal)
}

export function getColombiaStatus(signal?: AbortSignal): Promise<ColombiaStatus> {
  return getJson<ColombiaStatus>('/api/predictions/colombia/status', signal)
}

export function getSimulation(matchId: number, signal?: AbortSignal): Promise<Simulation> {
  return getJson<Simulation>(`/api/predictions/${matchId}/simulation`, signal)
}

export function getTodaysMatches(day?: string, scope: Scope = 'europa', signal?: AbortSignal): Promise<MatchSummary[]> {
  const [path, extra] = scope === 'nba' || scope === 'nba_players' ? route('/games/today', scope) : route('/matches/today', scope)
  return getJson<MatchSummary[]>(withParams(path, { ...extra, day, tz: LOCAL_TZ }), signal)
}

export function getMatchMarkets(matchId: number, scope: Scope = 'europa', signal?: AbortSignal): Promise<MatchMarkets> {
  if (scope === 'nba' || scope === 'nba_players') {
    const [path, extra] = route(`/games/${matchId}/markets`, scope)
    return getJson<MatchMarkets>(withParams(path, extra), signal)
  }
  return getJson<MatchMarkets>(`/api/predictions/${matchId}/markets`, signal)
}

export function getModelVsMarket(scope: Scope = 'europa', signal?: AbortSignal): Promise<ModelVsMarket> {
  const [path, extra] = route('/model-vs-market', scope)
  return getJson<ModelVsMarket>(withParams(path, extra), signal)
}

export function getActionStatus(signal?: AbortSignal): Promise<ActionStatus> {
  return getJson<ActionStatus>('/api/actions/status', signal)
}

export function getActionEstimates(signal?: AbortSignal): Promise<ActionEstimates> {
  return getJson<ActionEstimates>('/api/actions/estimates', signal)
}

/** Lanza una acción que gasta cuota de API; responde al instante y la acción
 *  sigue en segundo plano (su progreso, en getActionStatus). */
export async function launchAction(action: ActionName, auto = false): Promise<{ started: boolean; reason?: string }> {
  const res = await fetch(withParams(`/api/actions/${action}`, { auto: auto ? 'true' : undefined }), { method: 'POST' })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new ApiError(body.detail ?? `Error ${res.status}`, res.status)
  return body
}

/** Combinada recomendada del día (modelo de forma, apartado aparte). */
export function getCombo(day?: string, signal?: AbortSignal): Promise<ComboDay> {
  return getJson<ComboDay>(withParams('/api/combos', { day, tz: LOCAL_TZ }), signal)
}

/** Prueba con cuotas reales por familia de mercado y CLV de los picks. */
export function getPriceTrial(day: string, signal?: AbortSignal): Promise<PriceTrialResponse> {
  return getJson<PriceTrialResponse>(withParams('/api/price-trial', { day, tz: LOCAL_TZ }), signal)
}

export function getRealOddsCheck(scope: 'europa' | 'colombia', signal?: AbortSignal): Promise<RealOddsCheck> {
  return getJson<RealOddsCheck>(withParams('/api/real-odds', { scope }), signal)
}

/** Contador de la línea más probable según el modelo y según el mercado. */
export function getModelLines(scope: Scope, signal?: AbortSignal): Promise<ModelLines> {
  return getJson<ModelLines>(withParams('/api/model-lines', { scope }), signal)
}

/** Plan del día: reparto del presupuesto diario entre los picks. */
export function getPlan(day?: string, signal?: AbortSignal): Promise<DayPlan> {
  return getJson<DayPlan>(withParams('/api/plan', { day, tz: LOCAL_TZ }), signal)
}

/** Lo que apostaste de verdad en una línea del plan (monto 0 = no la apostaste). */
export async function saveRealBet(day: string, refId: number, stake: number, odds: number): Promise<void> {
  const res = await fetch('/api/plan/real', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ day, ref_id: refId, stake, odds }),
  })
  if (!res.ok) throw new ApiError(`Error ${res.status}`, res.status)
}
