from datetime import datetime, timezone, timedelta
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base, League, Match, Team
from ml.serving.predict import compute_pre_match_features
from ml.training.build_dataset import build_dataset
from ml.training.train_classifier import FEATURE_COLUMNS


@pytest.fixture
def sqlite_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    # Create basic league and teams
    league = League(id=1, name="Premier League", country="England", tier=1)
    t1 = Team(id=1, name="Arsenal", league_id=1)
    t2 = Team(id=2, name="Chelsea", league_id=1)
    t3 = Team(id=3, name="Liverpool", league_id=1)
    t4 = Team(id=4, name="Man City", league_id=1)
    session.add_all([league, t1, t2, t3, t4])
    session.commit()

    base_time = datetime(2024, 8, 1, 15, 0, tzinfo=timezone.utc)
    matches = [
        Match(
            id=1, league_id=1, season=2024,
            home_team_id=1, away_team_id=2,
            kickoff_utc=base_time + timedelta(days=1),
            status="FINISHED", home_goals=2, away_goals=1,
            home_xg=1.8, away_xg=0.9,
        ),
        Match(
            id=2, league_id=1, season=2024,
            home_team_id=3, away_team_id=4,
            kickoff_utc=base_time + timedelta(days=2),
            status="FINISHED", home_goals=0, away_goals=0,
            home_xg=0.4, away_xg=0.6,
        ),
        Match(
            id=3, league_id=1, season=2024,
            home_team_id=1, away_team_id=3,
            kickoff_utc=base_time + timedelta(days=7),
            status="FINISHED", home_goals=1, away_goals=1,
            home_xg=1.2, away_xg=1.1,
        ),
        Match(
            id=4, league_id=1, season=2024,
            home_team_id=2, away_team_id=4,
            kickoff_utc=base_time + timedelta(days=8),
            status="FINISHED", home_goals=3, away_goals=2,
            home_xg=2.5, away_xg=1.7,
        ),
        Match(
            id=5, league_id=1, season=2024,
            home_team_id=1, away_team_id=4,
            kickoff_utc=base_time + timedelta(days=14),
            status="SCHEDULED", home_goals=None, away_goals=None,
        ),
    ]
    session.add_all(matches)
    session.commit()

    try:
        yield session
    finally:
        session.close()


def test_build_dataset_vs_compute_pre_match_features_parity(sqlite_session):
    # Genera el dataset como lo hace build_dataset
    df = build_dataset(sqlite_session)
    assert len(df) == 4

    # Verifica para el partido 3 (segundo partido de Arsenal y Liverpool)
    match_3 = sqlite_session.get(Match, 3)
    features_match_3 = compute_pre_match_features(sqlite_session, match_3)

    row_3 = df[df["match_date"] == match_3.kickoff_utc].iloc[0]

    for col in FEATURE_COLUMNS:
        assert col in features_match_3, f"Falta columna {col} en compute_pre_match_features"
        val_build = float(row_3[col])
        val_pred = float(features_match_3[col])
        assert val_pred == pytest.approx(val_build, abs=1e-7), (
            f"Discrepancia en {col}: build_dataset={val_build} vs compute_pre_match_features={val_pred}"
        )

    # Verifica para el partido 4 (Chelsea vs Man City)
    match_4 = sqlite_session.get(Match, 4)
    features_match_4 = compute_pre_match_features(sqlite_session, match_4)
    row_4 = df[df["match_date"] == match_4.kickoff_utc].iloc[0]

    for col in FEATURE_COLUMNS:
        val_build = float(row_4[col])
        val_pred = float(features_match_4[col])
        assert val_pred == pytest.approx(val_build, abs=1e-7), (
            f"Discrepancia en {col}: build_dataset={val_build} vs compute_pre_match_features={val_pred}"
        )
