export type ConfidenceLevel = 'ALTA' | 'MEDIA' | 'BAJA'

export interface PickOfTheDay {
  match_id: number
  home_team: string
  away_team: string
  league: string
  kickoff_utc: string
  market: string
  selection: string
  bookmaker: string | null
  bookmaker_odds: number
  model_probability: number
  implied_probability: number
  expected_value: number
  kelly_fraction: number | null
  historical_accuracy: number | null
  /** accuracy − tasa base del backtest: habilidad real del modelo en este mercado. */
  historical_skill: number | null
  backtest_n_bets: number | null
  confidence_label: ConfidenceLevel
  /** Resultado, si el partido ya se jugó y el pick se liquidó (vista "Ayer"). */
  is_settled: boolean
  is_win: boolean | null
  profit_loss: number | null
  final_score: string | null
  /** Total real de la estadística del mercado de conteo (córners, tiros...). */
  actual_stat: number | null
  closing_odds: number | null
  /** Cuota mínima a la que el pick sigue valiendo la pena, en cualquier casa. */
  min_odds: number | null
  /** Elegido por precio y a prueba (tarjetas): apuesta chica y contador aparte. */
  trial?: boolean
  /** 60 % o más según las demás casas, pagando lo justo. */
  probable?: boolean
  /** Líneas de jugadores de la NBA: a quién se refiere el pick. */
  player?: string | null
  /** Cuota de una casa de referencia (Bet365): no se apuesta ahí; buscarla en Betano. */
  reference_only?: boolean
  /** NBA: cuota de ahora en la misma casa (la de arriba es la de emisión). */
  current_odds?: number | null
  current_odds_at?: string | null
  line_gone?: boolean
}

export interface DailyCandidate extends PickOfTheDay {
  is_pick_of_day: boolean
}

export interface Performance {
  settled_picks: number
  wins: number
  losses: number
  hit_rate: number | null
  profit_loss_units: number
  yield_pct: number | null
  pending_picks: number
  recommended_settled?: number | null
  recommended_wins?: number | null
  recommended_losses?: number | null
  recommended_hit_rate?: number | null
  recommended_profit_loss?: number | null
  recommended_yield_pct?: number | null
  /** Closing Line Value: picks con cuota de cierre, CLV medio (%) y % con CLV positivo. */
  clv_picks: number
  avg_clv_pct: number | null
  positive_clv_rate: number | null
}

/** Por debajo de esto, los porcentajes son ruido estadístico, no evidencia. */
export const MIN_PICKS_FOR_SIGNIFICANCE = 30

export interface OutcomeProbs {
  HOME: number
  DRAW: number
  AWAY: number
}

export interface ValueCandidate {
  outcome: 'HOME' | 'DRAW' | 'AWAY'
  market_fair: number
  monte_carlo: number
  classifier: number
  edge_min: number
}

export interface Simulation {
  match_id: number
  home_team: string
  away_team: string
  n_simulations: number
  home_history: number
  away_history: number
  expected_home_goals: number
  expected_away_goals: number
  monte_carlo: OutcomeProbs
  ci_home: [number, number]
  ci_draw: [number, number]
  ci_away: [number, number]
  total_goals_distribution: Record<string, number>
  top_scorelines: [string, number][]
  p_over_2_5: number
  p_btts: number
  classifier: OutcomeProbs
  market_fair: OutcomeProbs | null
  model_disagreement: number
  value_candidates: ValueCandidate[]
  conclusion: string
}

export interface MatchAnalysisSummary {
  market: string
  selection: string
  bookmaker: string | null
  odds: number
  model_probability: number
  implied_probability: number
  expected_value: number
  validation: Validation
  is_recommended: boolean
  confidence_label: ConfidenceLevel
  is_settled: boolean
  is_win: boolean | null
  profit_loss: number | null
  player?: string | null
  /** false: no pasa los filtros de pick (mejor del mercado, sin ventaja suficiente). */
  eligible?: boolean
  reason?: string | null
  /** Lo que prefiere el modelo solo (sin validar): para revisar a mano. */
  model_view?: ModelView | null
  /** Cuota de una casa de referencia (Bet365): no se apuesta ahí; buscarla en Betano. */
  reference_only?: boolean
  /** NBA: cuota de ahora en la misma casa (la de arriba es la de emisión). */
  current_odds?: number | null
  current_odds_at?: string | null
  line_gone?: boolean
}

export interface ModelView {
  market: string
  selection: string
  bookmaker?: string | null
  odds: number
  probability: number
  expected_value: number
  player?: string | null
  is_win?: boolean | null
}

export interface MatchSummary {
  match_id: number
  home_team: string
  away_team: string
  league: string
  kickoff_utc: string
  n_markets: number
  /** Mercados que el modelo analizó (fútbol). 0 = sin analizar (cuotas viejas). */
  n_evaluated?: number | null
  has_pick: boolean
  status: string
  final_score: string | null
  top_analysis?: MatchAnalysisSummary | null
  mercadoFavorable?: MatchAnalysisSummary | null
  mercado_favorable?: MatchAnalysisSummary | null
  /** Líneas más probables según las casas (cada una paga más que la anterior). */
  likely?: LikelyOption[]
  /** Última foto de cuotas (fútbol): para saber si conviene refrescarlas. */
  odds_at?: string | null
}

export type Validation = 'VALIDADO' | 'SIN_VALIDAR' | 'SIN_VENTAJA'

export interface MarketRow {
  market: string
  selection: string
  bookmaker: string
  odds: number
  model_probability: number
  implied_probability: number
  expected_value: number
  historical_skill: number | null
  backtest_n_bets: number | null
  validation: Validation
  in_odds_range: boolean
  ev_suspicious: boolean
  is_pick: boolean
  /** Líneas de jugadores de la NBA. */
  player?: string | null
  model_only_probability?: number | null
}

export interface MatchMarkets extends Omit<MatchSummary, 'n_markets' | 'has_pick'> {
  home_history: number
  away_history: number
  rows: MarketRow[]
}

export const VALIDATION_LABELS: Record<Validation, { label: string; hint: string }> = {
  VALIDADO: {
    label: 'Validado',
    hint: 'Backtest contra cuotas o resultados reales con habilidad ≥ 0: el modelo al menos no es peor que apostar a ciegas aquí.',
  },
  SIN_VALIDAR: {
    label: 'Sin validar',
    hint: 'No hay backtest para este mercado. El EV es una opinión del modelo sin evidencia de que sepa algo que el mercado no sepa.',
  },
  SIN_VENTAJA: {
    label: 'Sin ventaja',
    hint: 'Backtest con cuotas reales: el modelo pierde contra el mercado en este mercado. Un EV positivo aquí es casi seguro un error del modelo.',
  },
}

export const OUTCOME_LABELS: Record<keyof OutcomeProbs, string> = {
  HOME: 'Victoria local',
  DRAW: 'Empate',
  AWAY: 'Victoria visitante',
}

export const MARKET_LABELS: Record<string, string> = {
  '1X2': 'Ganador del partido',
  DOUBLE_CHANCE: 'Doble oportunidad',
  'OU_1.5': 'Más/menos de 1.5 goles',
  'OU_2.5': 'Más/menos de 2.5 goles',
  BTTS: 'Ambos marcan',
  'CORNERS_OU_8.5': 'Más/menos de 8.5 córners',
  'CORNERS_OU_9.5': 'Más/menos de 9.5 córners',
  EXACT_SCORE: 'Marcador exacto',
  ML: 'Ganador (incluye prórroga)',
}

export const SELECTION_LABELS: Record<string, string> = {
  HOME: 'Local',
  DRAW: 'Empate',
  AWAY: 'Visitante',
  '1X': 'Local o empate',
  X2: 'Empate o visitante',
  '12': 'Local o visitante',
  OVER: 'Más de',
  UNDER: 'Menos de',
  YES: 'Sí',
  NO: 'No',
}

export interface ModelVsMarketFamily {
  family: string
  n_matches: number
  n_markets: number
  brier_model: number
  /** Probabilidad de las casas sin su margen. */
  brier_market: number
  t_stat: number | null
  verdict: 'MODELO' | 'CASA' | 'EMPATE' | 'POCA_MUESTRA'
  value_bets: number
  value_bets_won: number
  value_bets_pnl: number
  /** Peso del modelo sobre la casa en los picks de esta familia (fútbol). */
  weight?: number | null
  weight_source?: 'propio' | 'conjunto' | 'casa' | null
}

export interface ModelWeight {
  value: number
  raw: number
  t_stat: number | null
  n_matches: number
  borrowed: boolean
  /** Sección de prueba (Colombia): los picks siguen al modelo tal cual. */
  model_only?: boolean
}

export interface ModelVsMarket {
  evaluated: number
  settled: number
  families: ModelVsMarketFamily[]
  model_weight?: ModelWeight | null
}

/** Apartado de la app: Europa (modelo validado) o fútbol colombiano (contador propio). */
export type Scope = 'europa' | 'colombia' | 'nba' | 'nba_players'

/** Validación del modelo de jugadores (models/nba/props.json). */
export interface NbaPropsMarketTest {
  n: number
  games?: number
  by_stat?: Record<string, { n: number; brier_model: number; brier_market: number; t: number | null }>
  blend?: { w_first_half: number; test_brier_blend: number | null; test_brier_market: number | null }
  betting_model?: { bets: number; roi: number | null; wins: number }
}

export interface NbaPropsValidation {
  w_live: number
  trained_at: string | null
  test_seasons: string[] | null
  outcomes: Record<string, { n: number; mae_model: number; mae_last10: number; brier: number }> | null
  market: Partial<Record<'CLOSE' | 'OPEN', NbaPropsMarketTest>> | null
}

/** Apartado NBA: datos, calendario y la validación del modelo contra las líneas de cierre. */
export interface NbaValidationPart {
  mae_model: number
  mae_market: number
  w: number
  t: number | null
  test_rmse_market: number
  test_rmse_blend: number
  used_weight: number
}

export interface NbaBetSim {
  bets: number
  wins: number
  profit: number
  roi: number | null
}

export interface NbaValidation {
  trained_at: string
  fit_seasons: string[]
  test_seasons: string[]
  n_fit: number
  n_test: number
  margin: NbaValidationPart
  total: NbaValidationPart
  ml: { n: number; brier_model: number; brier_market: number; t: number | null }
  betting: Record<'close' | 'open', { modelo_solo: NbaBetSim }>
  /** La regla en vivo con w = 0 (comprar el precio de una casa que se aparta
   *  de las demás), probada donde ESPN tiene 3+ casas. No fiable: ver `reason`. */
  price_shopping: {
    n_games: number
    seasons: string[]
    near: NbaBetSim
    far: NbaBetSim
    trusted: boolean
    reason: string
  }
  weights_live: { margin: number; total: number }
}

export interface NbaStatus {
  games: number
  first_season: string | null
  last_season: string | null
  games_with_closing_odds: number
  next_game_utc: string | null
  next_game: string | null
  next_game_preseason: boolean
  regular_season_start_utc: string | null
  regular_season_started: boolean
  validation: NbaValidation | null
  props_validation: NbaPropsValidation | null
  props_coverage: { lines: number; games: number; since: string | null } | null
}

export interface ColombiaStatus {
  matches: number
  matches_with_stats: number
  teams_ready: number
  teams_total: number
  import_requests_left: number
}

/** Botones que gastan cuota de API-Football. */
export type ActionName = 'actualizar' | 'cuotas' | 'verificar' | 'completar' | 'nba' | 'nba_cuotas'
/** Más la que lanza el backend solo antes de renovarse la cuota (sin botón). */
export type AnyActionName = ActionName | 'verificar_auto' | 'nba_cuotas_auto'

export interface ActionRun {
  action: AnyActionName
  title: string
  started_at: string
  step: string
  step_index: number
  steps: number
}

export interface ActionResult {
  finished_at: string
  ok: boolean
  /** Consultas gastadas (null si la acción cruzó la renovación de la cuota). */
  spent: number | null
  steps: { label: string; ok: boolean; summary: string }[]
}

export interface ActionStatus {
  quota: { used: number; limit: number; breakdown: Record<string, number>; resets_at: string }
  /** API de baloncesto (NBA): misma clave, cuota aparte. */
  quota_basketball: { used: number; limit: number; breakdown: Record<string, number> }
  running: ActionRun | null
  last: Partial<Record<AnyActionName, ActionResult>>
  /** Toca la actualización del día (una por día de cuota, desde `auto_update_hour`). */
  update_due: boolean
  /** Hora local desde la que la página actualiza el día sola (6 = 6:00 a. m.). */
  auto_update_hour: number
  /** Cuándo verifica solo el backend lo pendiente, antes de renovarse la cuota (null: apagado). */
  auto_verify_at: string | null
  /** Esa verificación ya se miró en este día de cuota. */
  auto_verify_done: boolean
  titles: Record<AnyActionName, string>
}

export interface ActionEstimates {
  nba: { requests: number; games: number }
  nba_cuotas: { requests: number; games: number }
  actualizar: { requests: number; approximate: boolean }
  cuotas: { requests: number }
  verificar: { requests: number; matches: number }
  completar: { requests: number; measurement_matches: number }
}

/** Tamaño de las tarjetas (picks y análisis), elegido por el usuario. */
export type CardSize = 'compacto' | 'normal'

// --- Combinada recomendada (modelo de forma reciente, apartado aparte) ----------

export type ComboResult = 'WON' | 'LOST' | 'VOID'

/** Actualidad de un equipo: últimos 5 (G/E/P) y cuánto rinde ahora frente a su historial. */
export interface TeamForm {
  last5: string
  attack_trend: number
  defense_trend: number
}

/** Lo que justificó la selección: en fútbol, la forma de los dos equipos; en
 *  la NBA, la proyección del jugador y sus últimos 5 partidos. */
export interface ComboForm {
  expected_goals?: [number, number]
  home?: TeamForm
  away?: TeamForm
  projection?: number
  line?: number
  last5?: number[]
  over_last5?: number
}

export interface ComboLeg {
  sport: 'FUTBOL' | 'NBA'
  home_team: string
  away_team: string
  league: string
  kickoff_utc: string
  player_name?: string | null
  market: string
  selection: string
  odds: number
  probability: number
  result?: ComboResult | null
  form?: ComboForm | null
}

export interface Combo {
  day: string
  bookmaker: string
  combined_odds: number
  probability: number
  expected_value: number
  issued: boolean
  result?: ComboResult | null
  profit_loss?: number | null
  legs: ComboLeg[]
}

export interface ComboRecord {
  day: string
  combined_odds: number
  n_legs: number
  result?: ComboResult | null
  profit_loss?: number | null
}

export interface ComboPerformance {
  issued: number
  settled: number
  won: number
  lost: number
  void: number
  profit: number
  roi: number | null
  recent: ComboRecord[]
}

export interface BetSummary {
  n: number
  won?: number
  roi?: number
  t?: number | null
  avg_odds?: number
  avg_prob?: number
}

export interface FootballFormValidation {
  params: { slow: number; fast: number; mix: number }
  test_from: string
  test_to: string
  n_test_matches: number
  quality: Record<'1x2' | 'ou25', { model: number; market: number; n: number }>
  by_mix: Record<string, { logloss_1x2: number; logloss_ou25: number }>
  average_odds: { singles: BetSummary; combos: BetSummary }
  best_odds: { singles: BetSummary; combos: BetSummary }
}

export interface NbaFormValidation {
  params: { hl_fast: number; hl_slow: number; mix: number }
  closing_test: { n_lines: number; logloss_model?: number; logloss_market?: number; singles?: BetSummary; combos?: BetSummary; days?: number }
  by_mix: Record<string, number>
}

export interface ComboDay {
  day: string
  combo: Combo | null
  performance: ComboPerformance
  validation: { football: FootballFormValidation | null; nba: NbaFormValidation | null }
}

// --- Las más probables (probabilidad de las casas, sin valor) -------------------

export interface LikelyBet {
  match_id: number
  home_team: string
  away_team: string
  league: string
  kickoff_utc: string
  market: string
  selection: string
  bookmaker: string
  odds: number
  probability: number
  is_win?: boolean | null
}

export interface LikelyResponse {
  day: string
  min_probability: number
  min_odds: number
  max_odds: number
  bets: LikelyBet[]
  record: { n: number; won: number; expected: number; roi: number } | null
}

export interface LikelyOption {
  market: string
  selection: string
  bookmaker?: string | null
  odds: number
  probability: number
  player?: string | null
  is_win?: boolean | null
}

// --- Prueba con cuotas reales y CLV ------------------------------------------------

export interface FamilyCheck {
  family: string
  n: number
  won: number
  accuracy: number | null
  implied: number | null
  roi: number | null
  roi_t: number | null
  n_clv: number
  clv: number | null
  clv_t: number | null
  verdict: 'SIN_MUESTRA' | 'SIN_CERTEZA' | 'A_FAVOR' | 'EN_CONTRA'
}

export interface PriceTrialLine {
  match_id: number
  home_team: string
  away_team: string
  league: string
  kickoff_utc: string
  market: string
  selection: string
  bookmaker: string
  odds: number
  probability: number
  expected_value: number
  min_odds: number
  stake: number
  is_win: boolean | null
}

export interface ExtraLine extends PriceTrialLine {
  group: 'Goles' | 'Córners' | 'Faltas'
}

export interface PriceTrialResponse {
  extra_lines: ExtraLine[]
  extra: { label: string; n: number; won: number; roi: number | null }[]
  goal: number
  max_stake: number
  status: 'A_PRUEBA' | 'DETENIDA' | 'COMPLETA'
  measured: number
  lines: PriceTrialLine[]
  following_today: number
  followed_settled: number
  mixed: { label: string; n: number; won: number; roi: number | null }[]
  /** Reglas retiradas: su resultado no se borra. */
  previous: { label: string; n: number; won: number; roi: number | null }[]
  counter: { n: number; won: number; roi: number | null; n_clv: number; clv: number | null }
}

export interface RealOddsCheck {
  min_for_verdict: number
  min_for_validation: number
  families: FamilyCheck[]
  picks: {
    n: number
    roi: number | null
    roi_t: number | null
    n_same: number
    clv_same: number | null
    n_fair: number
    clv_fair: number | null
    clv_fair_t: number | null
  }
}

// --- Contador de las líneas de las tarjetas (modelo y mercado) ---------------------

export interface LineRecord {
  n: number
  won: number
  expected: number | null
  roi: number | null
}

export interface ModelLines {
  model: LineRecord
  market: LineRecord
}

// --- Plan del día (presupuesto diario) ---------------------------------------------

export interface PlanItem {
  kind: 'futbol' | 'nba'
  ref_id: number
  section: string
  league: string
  home: string
  away: string
  kickoff: string
  market: string
  selection: string
  player?: string | null
  bookmaker?: string | null
  odds: number
  probability: number
  implied: number
  ev: number
  validated: boolean
  group?: string | null
  stake: number
  justification: string
  result?: 'WON' | 'LOST' | 'VOID' | null
  min_odds?: number
  real?: { stake: number; odds: number } | null
  /** NBA: cuota de ahora en la misma casa (la de arriba es la de emisión). */
  current_odds?: number | null
  current_odds_at?: string | null
  line_gone?: boolean
}

/** Picks NBA por rango de cuota (GET /api/nba/by-odds). */
export interface OddsRangeLine {
  match_id: number
  home_team: string
  away_team: string
  league: string
  kickoff_utc: string
  status: string
  final_score: string | null
  market: string
  selection: string
  player?: string | null
  bookmaker: string
  odds: number
  odds_at: string | null
  /** Precio justo de las casas (sin margen); en las alternativas de jugador, anclado a su línea principal. */
  probability: number
  expected_value: number
  break_even_odds: number
  is_win: boolean | null
  estimated: boolean
  /** Pasa la regla de los picks con precio justo directo: ventaja real. */
  eligible: boolean
}

export interface OddsRangeResponse {
  kind: 'team' | 'player'
  odds_min: number
  odds_max: number
  lines: OddsRangeLine[]
  with_edge: number
  total: number
}

export interface PlanDayRecord {
  day: string
  stake: number
  profit: number
  won: number
  lost: number
  pending: number
}

export interface DayPlan {
  day: string
  budget: number
  day_budget: number
  prudent: boolean
  frozen: boolean
  items: PlanItem[]
  total_stake: number
  potential_return: number
  expected_profit: number
  risk: string
  profit: number | null
  month: { profit: number; staked: number; roi: number | null; days: number; stop_loss: number }
  draft_items: PlanItem[]
  odds_age_hours: number | null
  recovery: { deficit: number; days_at_today_rate: number | null } | null
  yesterday: PlanDayRecord | null
  history: PlanDayRecord[]
}
