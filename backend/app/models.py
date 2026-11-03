from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    JSON,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class League(Base):
    __tablename__ = "leagues"

    id: Mapped[int] = mapped_column(primary_key=True)
    api_league_id: Mapped[int | None] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(80))
    tier: Mapped[int] = mapped_column(SmallInteger, default=1)

    teams: Mapped[list["Team"]] = relationship(back_populates="league")


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(primary_key=True)
    api_team_id: Mapped[int | None] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(String(120))
    league_id: Mapped[int | None] = mapped_column(ForeignKey("leagues.id"))
    country: Mapped[str | None] = mapped_column(String(80))
    elo_rating: Mapped[float] = mapped_column(Numeric(7, 2), default=1500.0)
    elo_updated_at: Mapped[datetime | None]

    league: Mapped["League"] = relationship(back_populates="teams")


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (CheckConstraint("home_team_id <> away_team_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    api_match_id: Mapped[int | None] = mapped_column(unique=True)
    league_id: Mapped[int] = mapped_column(ForeignKey("leagues.id"))
    season: Mapped[str] = mapped_column(String(9))
    round: Mapped[str | None] = mapped_column(String(50))
    kickoff_utc: Mapped[datetime]
    home_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    away_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    status: Mapped[str] = mapped_column(String(20), default="SCHEDULED")
    home_goals: Mapped[int | None] = mapped_column(SmallInteger)
    away_goals: Mapped[int | None] = mapped_column(SmallInteger)
    home_xg: Mapped[float | None] = mapped_column(Numeric(4, 2))
    away_xg: Mapped[float | None] = mapped_column(Numeric(4, 2))
    # Estadísticas del partido para liquidar mercados de conteo (córners,
    # tiros, tiros a puerta, tarjetas, faltas). Las trae settle_predictions
    # de /fixtures/statistics solo para partidos con picks de esos mercados.
    home_corners: Mapped[int | None] = mapped_column(SmallInteger)
    away_corners: Mapped[int | None] = mapped_column(SmallInteger)
    home_shots: Mapped[int | None] = mapped_column(SmallInteger)
    away_shots: Mapped[int | None] = mapped_column(SmallInteger)
    home_shots_on_target: Mapped[int | None] = mapped_column(SmallInteger)
    away_shots_on_target: Mapped[int | None] = mapped_column(SmallInteger)
    home_yellow: Mapped[int | None] = mapped_column(SmallInteger)
    away_yellow: Mapped[int | None] = mapped_column(SmallInteger)
    home_red: Mapped[int | None] = mapped_column(SmallInteger)
    away_red: Mapped[int | None] = mapped_column(SmallInteger)
    home_fouls: Mapped[int | None] = mapped_column(SmallInteger)
    away_fouls: Mapped[int | None] = mapped_column(SmallInteger)
    # Última vez que se pidieron resultado + estadísticas por ID. Evita volver a
    # pagar la petición por partidos cuya API no publica estadísticas.
    stats_fetched_at: Mapped[datetime | None]
    referee: Mapped[str | None] = mapped_column(String(120))
    venue: Mapped[str | None] = mapped_column(String(120))
    ext_prob_home: Mapped[float | None] = mapped_column(Numeric(6, 4))
    ext_prob_draw: Mapped[float | None] = mapped_column(Numeric(6, 4))
    ext_prob_away: Mapped[float | None] = mapped_column(Numeric(6, 4))

    league: Mapped["League"] = relationship()
    home_team: Mapped["Team"] = relationship(foreign_keys=[home_team_id])
    away_team: Mapped["Team"] = relationship(foreign_keys=[away_team_id])
    stats: Mapped[list["TeamMatchStats"]] = relationship(back_populates="match")
    odds: Mapped[list["Odds"]] = relationship(back_populates="match")
    predictions: Mapped[list["Prediction"]] = relationship(back_populates="match")

    def stat_totals(self) -> dict[str, int | None]:
        """Totales del partido por estadística, con None donde falten datos.
        Tarjetas = amarillas + 2×rojas (convención de las casas y del modelo)."""
        def total(h, a):
            return None if h is None or a is None else h + a
        cards = None
        if None not in (self.home_yellow, self.away_yellow, self.home_red, self.away_red):
            cards = self.home_yellow + self.away_yellow + 2 * (self.home_red + self.away_red)
        return {
            "corners": total(self.home_corners, self.away_corners),
            "shots": total(self.home_shots, self.away_shots),
            "shots_on_target": total(self.home_shots_on_target, self.away_shots_on_target),
            "cards": cards,
            "fouls": total(self.home_fouls, self.away_fouls),
        }


class TeamMatchStats(Base):
    __tablename__ = "team_match_stats"
    __table_args__ = (UniqueConstraint("match_id", "team_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    is_home: Mapped[bool]
    shots: Mapped[int | None] = mapped_column(SmallInteger)
    shots_on_target: Mapped[int | None] = mapped_column(SmallInteger)
    possession_pct: Mapped[float | None] = mapped_column(Numeric(4, 1))
    corners: Mapped[int | None] = mapped_column(SmallInteger)
    xg: Mapped[float | None] = mapped_column(Numeric(4, 2))
    xga: Mapped[float | None] = mapped_column(Numeric(4, 2))
    injuries_count: Mapped[int] = mapped_column(SmallInteger, default=0)
    key_players_out: Mapped[int] = mapped_column(SmallInteger, default=0)

    match: Mapped["Match"] = relationship(back_populates="stats")


class Odds(Base):
    __tablename__ = "odds"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    bookmaker: Mapped[str] = mapped_column(String(60))
    market: Mapped[str] = mapped_column(String(30))
    selection: Mapped[str] = mapped_column(String(20))
    odds_value: Mapped[float] = mapped_column(Numeric(6, 3))
    snapshot_type: Mapped[str] = mapped_column(String(10))  # OPENING | LIVE | CLOSING
    recorded_at: Mapped[datetime]

    match: Mapped["Match"] = relationship(back_populates="odds")


class EloHistory(Base):
    __tablename__ = "elo_history"
    __table_args__ = (UniqueConstraint("team_id", "match_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"))
    elo_before: Mapped[float] = mapped_column(Numeric(7, 2))
    elo_after: Mapped[float] = mapped_column(Numeric(7, 2))
    opponent_elo: Mapped[float] = mapped_column(Numeric(7, 2))
    is_home: Mapped[bool]


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        UniqueConstraint("match_id", "model_version", "market", "selection"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    model_version: Mapped[str] = mapped_column(String(40))
    market: Mapped[str] = mapped_column(String(30))
    selection: Mapped[str] = mapped_column(String(20))
    model_probability: Mapped[float] = mapped_column(Numeric(6, 4))
    # Casa de apuestas que ofrecía esta cuota. Sin esto el pick es inaccionable:
    # la cuota es la MEJOR entre varias casas, y el usuario no sabría dónde ir.
    bookmaker: Mapped[str | None] = mapped_column(String(60))
    bookmaker_odds: Mapped[float] = mapped_column(Numeric(6, 3))
    implied_probability: Mapped[float] = mapped_column(Numeric(6, 4))
    expected_value: Mapped[float] = mapped_column(Numeric(6, 4))
    kelly_fraction: Mapped[float | None] = mapped_column(Numeric(6, 4))
    historical_accuracy: Mapped[float | None] = mapped_column(Numeric(5, 4))
    # Foto de la evidencia de habilidad al emitir el pick. La etiqueta de
    # confianza usa historical_skill (= accuracy - base), no accuracy cruda.
    historical_skill: Mapped[float | None] = mapped_column(Numeric(6, 4))
    backtest_n_bets: Mapped[int | None]
    is_pick_of_day: Mapped[bool] = mapped_column(Boolean, default=False)
    generated_at: Mapped[datetime]

    # --- Liquidación (la llena jobs/settle_predictions.py cuando el partido termina) ---
    # Sin esto es imposible responder "¿este sistema realmente gana dinero?":
    # el backtest mide el pasado simulado, esto mide el desempeño real.
    settled_at: Mapped[datetime | None]
    is_win: Mapped[bool | None]
    profit_loss: Mapped[float | None] = mapped_column(Numeric(8, 3))  # a stake plano de 1 unidad
    # Mejor cuota de cierre para la misma selección. CLV = bookmaker_odds / closing_odds - 1.
    closing_odds: Mapped[float | None] = mapped_column(Numeric(6, 3))
    closing_bookmaker: Mapped[str | None] = mapped_column(String(60))

    match: Mapped["Match"] = relationship(back_populates="predictions")


class MarketEvaluation(Base):
    """TODOS los mercados evaluados de cada partido, no solo los picks.

    Existe para responder la pregunta que el backtest contra la tasa base no
    puede: ¿el modelo le gana a la CASA? Con 3-5 picks al día harían falta
    meses; guardando cada mercado con cuota (y liquidándolo) hay cientos de
    comparaciones por semana. `market_fair_probability` es la probabilidad de
    la casa sin su margen (mediana entre casas con ambos lados publicados):
    si el Brier del modelo no baja del Brier de esa columna, el modelo no
    sabe nada que la casa no sepa, y el EV que muestra es ilusión.
    """

    __tablename__ = "market_evaluations"
    __table_args__ = (
        UniqueConstraint("match_id", "model_version", "market", "selection"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    model_version: Mapped[str] = mapped_column(String(40))
    market: Mapped[str] = mapped_column(String(30))
    selection: Mapped[str] = mapped_column(String(20))
    model_probability: Mapped[float] = mapped_column(Numeric(6, 4))
    market_fair_probability: Mapped[float | None] = mapped_column(Numeric(6, 4))
    n_bookmakers: Mapped[int] = mapped_column(SmallInteger, default=0)
    best_odds: Mapped[float] = mapped_column(Numeric(6, 3))
    best_bookmaker: Mapped[str | None] = mapped_column(String(60))
    expected_value: Mapped[float] = mapped_column(Numeric(8, 4))
    validation: Mapped[str] = mapped_column(String(12))   # VALIDADO | SIN_VALIDAR | SIN_VENTAJA
    evaluated_at: Mapped[datetime]
    settled_at: Mapped[datetime | None]
    is_win: Mapped[bool | None]

    match: Mapped["Match"] = relationship()


class BacktestResult(Base):
    __tablename__ = "backtest_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    model_version: Mapped[str] = mapped_column(String(40))
    market: Mapped[str] = mapped_column(String(30))
    season_start: Mapped[str] = mapped_column(String(9))
    season_end: Mapped[str] = mapped_column(String(9))
    n_bets: Mapped[int]
    accuracy: Mapped[float | None] = mapped_column(Numeric(5, 4))
    base_accuracy: Mapped[float | None] = mapped_column(Numeric(5, 4))
    log_loss: Mapped[float | None] = mapped_column(Numeric(8, 5))
    brier_score: Mapped[float | None] = mapped_column(Numeric(8, 5))
    yield_pct: Mapped[float | None] = mapped_column(Numeric(6, 3))
    roi_pct: Mapped[float | None] = mapped_column(Numeric(6, 3))
    max_drawdown_pct: Mapped[float | None] = mapped_column(Numeric(6, 3))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Injury(Base):
    __tablename__ = "injuries"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    player_name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20))
    impact_score: Mapped[int] = mapped_column(SmallInteger, default=1)
    expected_return: Mapped[Date | None] = mapped_column(Date)


# --- NBA ------------------------------------------------------------------------
# Tablas propias: el modelo de fútbol lee `matches` entera (promedios de goles,
# Elo, historial por equipo) y 110 "goles" por equipo la romperían. Los picks y
# las evaluaciones de la NBA repiten las columnas de Prediction y
# MarketEvaluation para que la API y la página las traten igual.

TZ = DateTime(timezone=True)   # TIMESTAMPTZ, como las tablas de fútbol (schema.sql)

class NbaTeam(Base):
    __tablename__ = "nba_teams"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)   # TEAM_ID de nba.com
    abbreviation: Mapped[str] = mapped_column(String(5))
    name: Mapped[str] = mapped_column(String(60))


class NbaGame(Base):
    __tablename__ = "nba_games"
    __table_args__ = (CheckConstraint("home_team_id <> away_team_id"),)

    id: Mapped[str] = mapped_column(String(12), primary_key=True)             # GAME_ID de nba.com
    season: Mapped[str] = mapped_column(String(7), index=True)                 # "2024-25"
    season_type: Mapped[str] = mapped_column(String(10))                       # REGULAR | PLAYIN | PLAYOFFS | PRESEASON | CUP
    game_date: Mapped[date] = mapped_column(Date, index=True)                  # fecha local de EE. UU.
    tipoff_utc: Mapped[datetime | None] = mapped_column(TZ, index=True)
    home_team_id: Mapped[int] = mapped_column(ForeignKey("nba_teams.id"))
    away_team_id: Mapped[int] = mapped_column(ForeignKey("nba_teams.id"))
    status: Mapped[str] = mapped_column(String(12), default="SCHEDULED")       # SCHEDULED | LIVE | FINISHED | POSTPONED
    home_pts: Mapped[int | None] = mapped_column(SmallInteger)
    away_pts: Mapped[int | None] = mapped_column(SmallInteger)
    # Para estimar las posesiones (FGA - OREB + TOV + 0.44·FTA).
    home_fga: Mapped[int | None] = mapped_column(SmallInteger)
    away_fga: Mapped[int | None] = mapped_column(SmallInteger)
    home_fta: Mapped[int | None] = mapped_column(SmallInteger)
    away_fta: Mapped[int | None] = mapped_column(SmallInteger)
    home_oreb: Mapped[int | None] = mapped_column(SmallInteger)
    away_oreb: Mapped[int | None] = mapped_column(SmallInteger)
    home_tov: Mapped[int | None] = mapped_column(SmallInteger)
    away_tov: Mapped[int | None] = mapped_column(SmallInteger)
    espn_event_id: Mapped[str | None] = mapped_column(String(12))
    espn_odds_fetched_at: Mapped[datetime | None] = mapped_column(TZ)
    apisports_game_id: Mapped[int | None]

    home_team: Mapped["NbaTeam"] = relationship(foreign_keys=[home_team_id])
    away_team: Mapped["NbaTeam"] = relationship(foreign_keys=[away_team_id])


class NbaOdds(Base):
    """Cuotas en formato decimal. Mercados: ML (ganador con prórroga),
    SPREAD_<línea del local> (HOME/AWAY) y TOTAL_<línea> (OVER/UNDER)."""
    __tablename__ = "nba_odds"

    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("nba_games.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(12))           # ESPN | APISPORTS
    bookmaker: Mapped[str] = mapped_column(String(60))
    market: Mapped[str] = mapped_column(String(30))
    selection: Mapped[str] = mapped_column(String(10))
    odds_value: Mapped[float] = mapped_column(Numeric(6, 3))
    snapshot: Mapped[str] = mapped_column(String(8))          # OPEN | CLOSE | LIVE
    recorded_at: Mapped[datetime] = mapped_column(TZ)


class NbaPrediction(Base):
    """Picks de la NBA (mismas columnas que Prediction)."""
    __tablename__ = "nba_predictions"
    __table_args__ = (UniqueConstraint("game_id", "model_version", "market", "selection"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("nba_games.id", ondelete="CASCADE"), index=True)
    model_version: Mapped[str] = mapped_column(String(40))
    market: Mapped[str] = mapped_column(String(30))
    selection: Mapped[str] = mapped_column(String(20))
    model_probability: Mapped[float] = mapped_column(Numeric(6, 4))
    bookmaker: Mapped[str | None] = mapped_column(String(60))
    bookmaker_odds: Mapped[float] = mapped_column(Numeric(6, 3))
    implied_probability: Mapped[float] = mapped_column(Numeric(6, 4))
    expected_value: Mapped[float] = mapped_column(Numeric(6, 4))
    kelly_fraction: Mapped[float | None] = mapped_column(Numeric(6, 4))
    historical_accuracy: Mapped[float | None] = mapped_column(Numeric(5, 4))
    historical_skill: Mapped[float | None] = mapped_column(Numeric(6, 4))
    backtest_n_bets: Mapped[int | None]
    is_pick_of_day: Mapped[bool] = mapped_column(Boolean, default=False)
    generated_at: Mapped[datetime] = mapped_column(TZ)
    settled_at: Mapped[datetime | None] = mapped_column(TZ)
    is_win: Mapped[bool | None]
    profit_loss: Mapped[float | None] = mapped_column(Numeric(8, 3))
    closing_odds: Mapped[float | None] = mapped_column(Numeric(6, 3))
    closing_bookmaker: Mapped[str | None] = mapped_column(String(60))

    game: Mapped["NbaGame"] = relationship()


class NbaEvaluation(Base):
    """Todos los mercados evaluados de cada partido (mismas columnas que
    MarketEvaluation): la medición "Modelo vs casa" del apartado NBA."""
    __tablename__ = "nba_evaluations"
    __table_args__ = (UniqueConstraint("game_id", "model_version", "market", "selection"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("nba_games.id", ondelete="CASCADE"), index=True)
    model_version: Mapped[str] = mapped_column(String(40))
    market: Mapped[str] = mapped_column(String(30))
    selection: Mapped[str] = mapped_column(String(20))
    model_probability: Mapped[float] = mapped_column(Numeric(6, 4))
    market_fair_probability: Mapped[float | None] = mapped_column(Numeric(6, 4))
    n_bookmakers: Mapped[int] = mapped_column(SmallInteger, default=0)
    best_odds: Mapped[float] = mapped_column(Numeric(6, 3))
    best_bookmaker: Mapped[str | None] = mapped_column(String(60))
    expected_value: Mapped[float] = mapped_column(Numeric(8, 4))
    validation: Mapped[str] = mapped_column(String(12))
    evaluated_at: Mapped[datetime] = mapped_column(TZ)
    settled_at: Mapped[datetime | None] = mapped_column(TZ)
    is_win: Mapped[bool | None]

    game: Mapped["NbaGame"] = relationship()


class NbaPlayer(Base):
    """Jugador de la NBA (PLAYER_ID de nba.com)."""
    __tablename__ = "nba_players"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(80))
    name_key: Mapped[str] = mapped_column(String(80), index=True)   # normalizado para emparejar con las casas


class NbaPlayerGame(Base):
    """Estadística de un jugador en un partido (registro de stats.nba.com)."""
    __tablename__ = "nba_player_games"

    game_id: Mapped[str] = mapped_column(ForeignKey("nba_games.id", ondelete="CASCADE"), primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("nba_players.id"), primary_key=True, index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("nba_teams.id"))
    minutes: Mapped[float] = mapped_column(Numeric(5, 2))
    pts: Mapped[int] = mapped_column(SmallInteger)
    reb: Mapped[int] = mapped_column(SmallInteger)
    ast: Mapped[int] = mapped_column(SmallInteger)
    fg3m: Mapped[int] = mapped_column(SmallInteger)


class NbaPropOdds(Base):
    """Líneas de jugadores: más/menos de una estadística. `stat`: PTS, REB, AST,
    FG3M o combinados PR, PA, RA, PRA. Los "hitos" (8+ puntos) se guardan como
    OVER de la línea 7.5."""
    __tablename__ = "nba_prop_odds"

    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("nba_games.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(12))            # ESPN | APISPORTS
    bookmaker: Mapped[str] = mapped_column(String(60))
    player_name: Mapped[str] = mapped_column(String(80))
    player_id: Mapped[int | None] = mapped_column(index=True)  # None si no se pudo emparejar
    stat: Mapped[str] = mapped_column(String(5))
    line: Mapped[float] = mapped_column(Numeric(5, 1))
    side: Mapped[str] = mapped_column(String(5))               # OVER | UNDER
    odds_value: Mapped[float] = mapped_column(Numeric(6, 3))
    snapshot: Mapped[str] = mapped_column(String(8))           # OPEN | CLOSE | LIVE
    recorded_at: Mapped[datetime] = mapped_column(TZ)


NBA_TABLES = [NbaTeam.__table__, NbaGame.__table__, NbaOdds.__table__, NbaPrediction.__table__, NbaEvaluation.__table__,
              NbaPlayer.__table__, NbaPlayerGame.__table__, NbaPropOdds.__table__]


# --- Combinada recomendada (modelo de forma reciente, apartado aparte) ----------------

class ComboPick(Base):
    """Combinada del día del modelo de forma (ml/form). Contador propio: no se
    mezcla con los picks ni con las evaluaciones de los demás modelos.
    `issued` = emitida (cuenta y no se rehace); sin emitir es el adelanto de
    mañana, que se rehace en cada actualización."""
    __tablename__ = "combo_picks"
    __table_args__ = (UniqueConstraint("day", "model_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(Date, index=True)   # día local (America/Bogota)
    model_version: Mapped[str] = mapped_column(String(40))
    bookmaker: Mapped[str] = mapped_column(String(60))
    combined_odds: Mapped[float] = mapped_column(Numeric(8, 3))
    probability: Mapped[float] = mapped_column(Numeric(6, 4))
    expected_value: Mapped[float] = mapped_column(Numeric(8, 4))
    issued: Mapped[bool] = mapped_column(Boolean, default=False)
    generated_at: Mapped[datetime] = mapped_column(TZ)
    settled_at: Mapped[datetime | None] = mapped_column(TZ)
    result: Mapped[str | None] = mapped_column(String(6))          # WON | LOST | VOID
    profit_loss: Mapped[float | None] = mapped_column(Numeric(8, 3))

    legs: Mapped[list["ComboLeg"]] = relationship(
        back_populates="combo", cascade="all, delete-orphan", order_by="ComboLeg.position")


class ComboLeg(Base):
    """Una selección de la combinada: un partido de fútbol o una línea de un
    jugador de la NBA. `form` guarda la actualidad que la justificó."""
    __tablename__ = "combo_legs"

    id: Mapped[int] = mapped_column(primary_key=True)
    combo_id: Mapped[int] = mapped_column(ForeignKey("combo_picks.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(SmallInteger)
    sport: Mapped[str] = mapped_column(String(10))                 # FUTBOL | NBA
    match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id", ondelete="SET NULL"), index=True)
    nba_game_id: Mapped[str | None] = mapped_column(ForeignKey("nba_games.id", ondelete="SET NULL"), index=True)
    player_id: Mapped[int | None]
    player_name: Mapped[str | None] = mapped_column(String(80))
    home_team: Mapped[str] = mapped_column(String(120))
    away_team: Mapped[str] = mapped_column(String(120))
    league: Mapped[str] = mapped_column(String(120))
    kickoff_utc: Mapped[datetime] = mapped_column(TZ)
    market: Mapped[str] = mapped_column(String(30))
    selection: Mapped[str] = mapped_column(String(20))
    odds: Mapped[float] = mapped_column(Numeric(6, 3))
    probability: Mapped[float] = mapped_column(Numeric(6, 4))
    form: Mapped[dict | None] = mapped_column(JSON)
    result: Mapped[str | None] = mapped_column(String(6))          # WON | LOST | VOID

    combo: Mapped["ComboPick"] = relationship(back_populates="legs")


COMBO_TABLES = [ComboPick.__table__, ComboLeg.__table__]


class BankPlan(Base):
    """Plan del día (ml/value_betting/bankroll_plan.py): reparto del presupuesto
    diario entre los picks. Se congela al crearse con al menos una apuesta;
    el resultado se calcula con el de cada pick."""
    __tablename__ = "bank_plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(Date, unique=True)   # día local (America/Bogota)
    budget: Mapped[int]
    prudent: Mapped[bool] = mapped_column(Boolean, default=False)
    items: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(TZ)


PLAN_TABLES = [BankPlan.__table__]
