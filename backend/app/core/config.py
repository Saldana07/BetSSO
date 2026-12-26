from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://bet_user:bet_pass@localhost:5432/bet_db"
    api_football_key: str = ""
    odds_min: float = 1.50
    odds_max: float = 2.00
    # 1/10 de Kelly con tope de 2 % por apuesta (antes 1/4 y 5 %). Simulación del
    # 30/10 con los picks reales, 200 apuestas: si la verdad es el cierre (lo
    # que dice el CLV), 1/4 Kelly perdía más del 20 % de la banca el 57 % de las
    # veces; 1/10 el 18 %. Si el modelo tuviera razón, 1/10 igual crece (×1.21).
    kelly_multiplier: float = 0.10         # Fracción del Kelly completo
    max_stake_fraction: float = 0.02       # Tope real de fracción de bankroll por apuesta
    kelly_fraction_cap: float = 0.25       # Alias retrocompatible
    # Habilidad mínima (accuracy - tasa base) demostrada en backtest para que
    # un mercado genere picks. 0.0 = al menos no peor que apostar a ciegas.
    # Antes era accuracy cruda >= 0.55, que no es comparable entre mercados y
    # rechazaba la línea de córners con MÁS habilidad.
    min_historical_skill: float = 0.0
    model_version: str = "v1"
    # Picks de Europa: SOLO por precio (la casa del usuario paga más de lo justo
    # según las demás). Ver ml/value_betting/price_lines.py. Cada versión tiene su
    # contador; `*_previous` son reglas viejas: se muestran en su día y se cuentan aparte.
    price_model_version: str = "precio-v2"
    price_previous_versions: tuple[str, ...] = ("precio-v1",)
    price_trial_picks_count: int = 8
    price_min_ev: float = 0.01
    price_min_references: int = 2          # otras casas con la línea completa
    # Muy probables: 60 % o más según las demás casas y pagando al menos lo justo.
    mixed_model_version: str = "mixto-v2"
    mixed_previous_versions: tuple[str, ...] = ("mixto-v1",)
    mixed_picks_count: int = 4
    # Goles, córners y faltas a prueba, casi al precio justo: ver ml/value_betting/extra_lines.py.
    extra_model_version: str = "extra-v2"
    extra_previous_versions: tuple[str, ...] = ("extra-v1",)
    extra_per_family: int = 3
    # Fútbol colombiano: modelo, picks, evaluaciones y contadores propios
    # (apartado aparte en la app; no suma a los contadores de Europa).
    colombia_model_version: str = "col-v1"
    colombia_top_picks_count: int = 3
    # Colombia es la sección de prueba: sus picks siguen al modelo colombiano
    # tal cual (sin mezclar con la casa), para que su contador lo mida a él.
    # Europa usa el peso medido (ml/value_betting/blend.py). Decidido el 25/09.
    colombia_model_only: bool = True
    # NBA: tablas, modelo, picks y contadores propios (apartado aparte; no suma
    # a los de fútbol). Ver ml/nba/.
    nba_model_version: str = "nba-v1"
    nba_top_picks_count: int = 3
    # Líneas de jugadores de la NBA (puntos, rebotes, asistencias...): a prueba,
    # con versión y contador propios, aparte de los mercados de equipo.
    nba_props_model_version: str = "nba-props-v1"
    nba_props_top_picks_count: int = 3
    # Actualización del día automática: una por día de cuota, la primera vez
    # que se abre la página desde esta hora local y hasta la renovación. (La
    # cuota de la API se renueva a las 00:00 UTC = 19:00 en Colombia; eso no
    # se puede cambiar, pero así las consultas del día se gastan por la mañana.)
    local_timezone: str = "America/Bogota"
    auto_update_hour: int = 6
    # Minutos antes de la renovación en que el backend, si quedan consultas y
    # hay partidos jugados sin resultado, los verifica solo (0 = nunca).
    auto_verify_minutes_before_reset: int = 30
    top_picks_count: int = 5  # cuántos "picks del día" se muestran (top N por EV, máx. 1 por partido)

    # --- Guardas de suficiencia de datos (ver README: "apostar a ciegas") ---
    # Sin historial propio, el modelo devuelve la tasa base de la población
    # (ej. P(Over 1.5)=0.746, el promedio global) y cualquier mercado que
    # discrepe parece "+EV". Eso no es ventaja: es ignorancia disfrazada.
    min_team_history_matches: int = 10
    # Un EV real en un mercado eficiente vive entre +2% y +8%. Un EV enorme
    # casi siempre significa que el modelo está mal, no que el mercado lo está.
    max_plausible_ev: float = 0.20
    # Las cuotas son perecederas: calcular EV sobre un precio de hace horas
    # produce una ventaja que ya no se puede tomar.
    max_odds_age_hours: float = 6.0
    # Tope de consultas de cuotas por día de cuota en la actualización del día
    # (hoy + mañana): el 31/10 se fueron 100 de 100 en cuotas (82 partidos) y
    # no quedó nada para verificar resultados. Lo que no entra se prioriza
    # (ml/ingestion/sync_odds.py: Colombia, ligas con mercados de conteo en las
    # casas del usuario, el resto).
    odds_daily_budget: int = 70
    # De ese tope, lo máximo entre la renovación (19:00) y las 6:00: el 21/11 se
    # gastaron las 30 a la 1 a. m. y la actualización del mediodía trajo 0.
    odds_night_budget: int = 20
    # Resultados, partidos del día y verificación: la cuota que no es de cuotas.
    # 100 - 70 = 30 (CLOSING_EVAL_RESERVE en jobs/settle_predictions.py).
    # Plan del día: presupuesto máximo diario de apuestas del usuario (COP).
    daily_budget_cop: int = 30000
    # EV mínimo para que algo cuente como pick. Un +0.7% no es una recomendación:
    # no cubre ni el movimiento normal de la línea. Coincide con el piso de "MEDIA".
    min_pick_ev: float = 0.02
    # Casas donde el usuario puede apostar, separadas por comas (ej. "Betano,Bet365").
    # Vacío = todas. El EV de un pick solo existe en la casa que da esa cuota:
    # si el pick sale de una casa donde no se puede apostar (Bet365 está
    # bloqueada en Colombia), el EV mostrado no es el del usuario. La
    # probabilidad "justa" del mercado se sigue calculando con TODAS las casas.
    allowed_bookmakers: str = ""
    # Casas de REFERENCIA (solo fútbol): el usuario no apuesta ahí, pero sus
    # líneas sirven para encontrar valor en mercados que sus casas no publican
    # (tiros y tiros a puerta solo los trae Bet365). Se usan solo donde no hay
    # cuota de una casa permitida; el pick muestra la cuota mínima para
    # buscarla en Betano.
    reference_bookmakers: str = "Bet365"

    @property
    def allowed_bookmaker_set(self) -> frozenset[str]:
        return frozenset(b.strip().lower() for b in self.allowed_bookmakers.split(",") if b.strip())

    def bookmaker_allowed(self, bookmaker: str | None) -> bool:
        allowed = self.allowed_bookmaker_set
        return not allowed or (bookmaker or "").lower() in allowed

    @property
    def reference_bookmaker_set(self) -> frozenset[str]:
        return frozenset(b.strip().lower() for b in self.reference_bookmakers.split(",") if b.strip())

    def is_reference(self, bookmaker: str | None) -> bool:
        return (not self.bookmaker_allowed(bookmaker)) and (bookmaker or "").lower() in self.reference_bookmaker_set

    def football_bookmaker_ok(self, bookmaker: str | None) -> bool:
        """Fútbol: casas del usuario y, donde ellas no tengan el mercado, las de referencia."""
        return self.bookmaker_allowed(bookmaker) or self.is_reference(bookmaker)


@lru_cache
def get_settings() -> Settings:
    return Settings()
