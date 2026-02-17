"""Analytics service layer.

Bridges async FastAPI handlers to the sync analytics calculators
by running them in a thread executor.
"""

import asyncio
from datetime import date
from functools import partial

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.analytics.expected_stats import ExpectedStatsCalculator
from src.analytics.pitch_arsenal import PitchArsenalAnalyzer
from src.analytics.wpa import WPACalculator
from src.db.engine import SyncSessionLocal
from src.db.models.player import Player
from src.db.models.team import Team
from src.db.models.team_daily_stats import TeamDailyStats
from src.services.cache import CacheTTL, cached


def _run_sync(func, *args, **kwargs):
    """Run a sync function that needs its own sync session."""
    with SyncSessionLocal() as session:
        return func(session, *args, **kwargs)


@cached("regression_candidates", ttl=CacheTTL.EXPECTED_STATS)
async def get_regression_candidates(
    db: AsyncSession,
    season_year: int,
    threshold: float = 0.030,
    min_pa: int = 100,
) -> dict:
    loop = asyncio.get_event_loop()

    def _compute(session, sy, th, mp):
        calc = ExpectedStatsCalculator(session)
        return calc.get_regression_candidates(sy, th, mp)

    result = await loop.run_in_executor(
        None, partial(_run_sync, _compute, season_year, threshold, min_pa)
    )
    return {
        "season_year": season_year,
        "threshold": threshold,
        "overperformers": result["overperformers"],
        "underperformers": result["underperformers"],
    }


@cached("pitch_arsenal", ttl=CacheTTL.PITCH_ARSENAL)
async def get_pitch_arsenal(
    db: AsyncSession,
    player_id: int,
    season_year: int,
) -> dict | None:
    loop = asyncio.get_event_loop()

    def _compute(session, pid, sy):
        analyzer = PitchArsenalAnalyzer(session)
        return analyzer.get_pitcher_arsenal(pid, sy)

    pitches = await loop.run_in_executor(
        None, partial(_run_sync, _compute, player_id, season_year)
    )
    if not pitches:
        return None
    return {
        "player_id": player_id,
        "season_year": season_year,
        "pitches": pitches,
    }


@cached("arsenal_leaderboard", ttl=CacheTTL.PITCH_ARSENAL)
async def get_arsenal_leaderboard(
    db: AsyncSession,
    season_year: int,
    pitch_type: str,
    sort_by: str = "whiff_pct",
    min_pitches: int = 100,
    limit: int = 25,
) -> list[dict]:
    loop = asyncio.get_event_loop()

    def _compute(session, sy, pt, sb, mp, lim):
        analyzer = PitchArsenalAnalyzer(session)
        results = analyzer.get_arsenal_leaderboard(sy, pt, sb, mp, lim)
        # Resolve player names
        player_ids = [r["player_id"] for r in results]
        if player_ids:
            players = (
                session.query(Player.id, Player.full_name)
                .filter(Player.id.in_(player_ids))
                .all()
            )
            name_map = {p.id: p.full_name for p in players}
            for r in results:
                r["player_name"] = name_map.get(r["player_id"], f"Player #{r['player_id']}")
        return results

    return await loop.run_in_executor(
        None,
        partial(
            _run_sync, _compute, season_year, pitch_type, sort_by, min_pitches, limit
        ),
    )


@cached("team_trends", ttl=CacheTTL.TEAM_TRENDS)
async def get_all_team_trends(
    db: AsyncSession,
    as_of_date: date,
) -> list[dict]:
    """Get team trends from pre-computed TeamDailyStats, joined with team names."""
    stmt = (
        select(TeamDailyStats, Team.name)
        .join(Team, Team.id == TeamDailyStats.team_id)
        .where(TeamDailyStats.game_date == as_of_date)
        .order_by(Team.name)
    )
    result = await db.execute(stmt)
    rows = result.all()

    if not rows:
        # Try most recent date before as_of_date
        latest_stmt = (
            select(TeamDailyStats.game_date)
            .where(TeamDailyStats.game_date <= as_of_date)
            .order_by(TeamDailyStats.game_date.desc())
            .limit(1)
        )
        latest_result = await db.execute(latest_stmt)
        latest_date = latest_result.scalar_one_or_none()
        if latest_date:
            stmt = (
                select(TeamDailyStats, Team.name)
                .join(Team, Team.id == TeamDailyStats.team_id)
                .where(TeamDailyStats.game_date == latest_date)
                .order_by(Team.name)
            )
            result = await db.execute(stmt)
            rows = result.all()

    return [
        {
            "team_id": tds.team_id,
            "team_name": name,
            "wins_last_10": tds.wins_last_10,
            "losses_last_10": tds.losses_last_10,
            "streak_type": tds.streak_type,
            "streak_count": tds.streak_count,
            "run_diff_last_10": tds.run_diff_last_10,
            "home_record_wins": tds.home_record_wins,
            "home_record_losses": tds.home_record_losses,
            "away_record_wins": tds.away_record_wins,
            "away_record_losses": tds.away_record_losses,
            "division_wins": tds.division_wins,
            "division_losses": tds.division_losses,
            "avg_runs_scored_last_30": tds.avg_runs_scored_last_30,
            "avg_runs_allowed_last_30": tds.avg_runs_allowed_last_30,
        }
        for tds, name in rows
    ]


async def get_team_trend(
    db: AsyncSession,
    team_id: int,
    as_of_date: date,
) -> dict | None:
    stmt = (
        select(TeamDailyStats, Team.name)
        .join(Team, Team.id == TeamDailyStats.team_id)
        .where(TeamDailyStats.team_id == team_id)
        .where(TeamDailyStats.game_date <= as_of_date)
        .order_by(TeamDailyStats.game_date.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    row = result.first()
    if not row:
        return None

    tds, name = row
    return {
        "team_id": tds.team_id,
        "team_name": name,
        "wins_last_10": tds.wins_last_10,
        "losses_last_10": tds.losses_last_10,
        "streak_type": tds.streak_type,
        "streak_count": tds.streak_count,
        "run_diff_last_10": tds.run_diff_last_10,
        "home_record_wins": tds.home_record_wins,
        "home_record_losses": tds.home_record_losses,
        "away_record_wins": tds.away_record_wins,
        "away_record_losses": tds.away_record_losses,
        "division_wins": tds.division_wins,
        "division_losses": tds.division_losses,
        "avg_runs_scored_last_30": tds.avg_runs_scored_last_30,
        "avg_runs_allowed_last_30": tds.avg_runs_allowed_last_30,
    }


@cached("game_wpa", ttl=CacheTTL.WPA)
async def get_game_wpa(
    db: AsyncSession,
    game_id: int,
) -> dict:
    loop = asyncio.get_event_loop()

    def _compute(session, gid):
        calc = WPACalculator(session)
        return calc.compute_game_wpa(gid)

    plays = await loop.run_in_executor(
        None, partial(_run_sync, _compute, game_id)
    )
    return {"game_id": game_id, "plays": plays}


@cached("game_wpa_leaders", ttl=CacheTTL.WPA)
async def get_game_wpa_leaders(
    db: AsyncSession,
    game_id: int,
) -> dict:
    loop = asyncio.get_event_loop()

    def _compute(session, gid):
        calc = WPACalculator(session)
        return calc.get_game_wpa_leaders(gid)

    result = await loop.run_in_executor(
        None, partial(_run_sync, _compute, game_id)
    )
    return {
        "game_id": game_id,
        "positive": result["positive"],
        "negative": result["negative"],
    }


@cached("box_score", ttl=CacheTTL.WPA)
async def get_box_score(db: AsyncSession, game_id: int) -> dict | None:
    """Build a box score from pitch-level data."""
    from src.db.models.pitch import Pitch
    from src.db.models.game import Game
    from collections import defaultdict

    loop = asyncio.get_event_loop()

    def _compute(session, gid):
        game = session.query(Game).filter(Game.id == gid).first()
        if not game or game.status != "final":
            return None

        # Get all at-bat-ending pitches (events is not None)
        pitches = (
            session.query(Pitch)
            .filter(Pitch.game_id == gid, Pitch.events.isnot(None))
            .order_by(Pitch.inning, Pitch.at_bat_number)
            .all()
        )

        if not pitches:
            return None

        # Build inning-by-inning scoring
        innings = defaultdict(lambda: {"away": 0, "home": 0})

        # Build batter stats
        batter_stats = defaultdict(lambda: {
            "name": "", "ab": 0, "r": 0, "h": 0, "rbi": 0, "bb": 0, "so": 0, "side": ""
        })

        hit_events = {"single", "double", "triple", "home_run"}
        walk_events = {"walk", "hit_by_pitch", "intent_walk"}
        strikeout_events = {"strikeout", "strikeout_double_play"}

        for p in pitches:
            side = "away" if p.top_bottom == "Top" else "home"
            event = p.events.lower() if p.events else ""

            key = (p.batter_id, side)
            bs = batter_stats[key]
            bs["name"] = ""  # Will resolve later
            bs["side"] = side
            bs["batter_id"] = p.batter_id

            if event in walk_events:
                bs["bb"] += 1
            elif event in strikeout_events:
                bs["ab"] += 1
                bs["so"] += 1
            elif event in {"sac_fly", "sac_bunt", "sac_fly_double_play", "sac_bunt_double_play"}:
                pass  # No AB charged
            else:
                bs["ab"] += 1
                if event in hit_events:
                    bs["h"] += 1

        # Resolve player names
        batter_ids = list(set(k[0] for k in batter_stats.keys()))
        if batter_ids:
            players = (
                session.query(Player.id, Player.full_name)
                .filter(Player.id.in_(batter_ids))
                .all()
            )
            name_map = {pid: name for pid, name in players}
            for key, bs in batter_stats.items():
                bs["name"] = name_map.get(key[0], f"Player #{key[0]}")

        # Sort batters by order of appearance
        away_batters = [bs for (bid, side), bs in batter_stats.items() if side == "away"]
        home_batters = [bs for (bid, side), bs in batter_stats.items() if side == "home"]

        # Build line score from game score (simplified)
        max_inning = max(p.inning for p in pitches) if pitches else 9

        return {
            "away_batters": away_batters,
            "home_batters": home_batters,
            "max_inning": max_inning,
            "home_team_id": game.home_team_id,
            "away_team_id": game.away_team_id,
        }

    result = await loop.run_in_executor(
        None, partial(_run_sync, _compute, game_id)
    )
    return result


@cached("batted_ball_data", ttl=CacheTTL.PITCH_ARSENAL)
async def get_batted_ball_data(db: AsyncSession, player_id: int, season_year: int) -> list[dict]:
    """Get batted ball data for spray chart visualization."""
    from src.db.models.pitch import Pitch

    loop = asyncio.get_event_loop()

    def _compute(session, pid, sy):
        pitches = (
            session.query(Pitch)
            .filter(
                Pitch.batter_id == pid,
                Pitch.season_year == sy,
                Pitch.launch_speed.isnot(None),
                Pitch.launch_angle.isnot(None),
            )
            .all()
        )

        results = []
        for p in pitches:
            results.append({
                "launch_speed": round(p.launch_speed, 1) if p.launch_speed else None,
                "launch_angle": round(p.launch_angle, 1) if p.launch_angle else None,
                "hit_distance": round(p.hit_distance, 0) if p.hit_distance else None,
                "event": p.events or "unknown",
                "is_barrel": bool(p.is_barrel),
            })
        return results

    return await loop.run_in_executor(
        None, partial(_run_sync, _compute, player_id, season_year)
    )


@cached("pitch_movement_data", ttl=CacheTTL.PITCH_ARSENAL)
async def get_pitch_movement_data(db: AsyncSession, player_id: int, season_year: int) -> list[dict]:
    """Get pitch movement data for scatter plot visualization."""
    from src.db.models.pitch import Pitch

    loop = asyncio.get_event_loop()

    def _compute(session, pid, sy):
        pitches = (
            session.query(Pitch)
            .filter(
                Pitch.pitcher_id == pid,
                Pitch.season_year == sy,
                Pitch.pfx_x.isnot(None),
                Pitch.pfx_z.isnot(None),
                Pitch.pitch_type.isnot(None),
            )
            .all()
        )

        results = []
        for p in pitches:
            results.append({
                "pfx_x": round(p.pfx_x, 1),
                "pfx_z": round(p.pfx_z, 1),
                "pitch_type": p.pitch_type,
                "velocity": round(p.release_speed, 1) if p.release_speed else None,
                "spin": int(p.release_spin_rate) if p.release_spin_rate else None,
            })
        return results

    return await loop.run_in_executor(
        None, partial(_run_sync, _compute, player_id, season_year)
    )


@cached("prediction_accuracy", ttl=CacheTTL.EXPECTED_STATS)
async def get_prediction_accuracy(db: AsyncSession, season_year: int | None = None) -> dict:
    """Compute prediction model accuracy metrics."""
    from src.db.models.prediction import Prediction
    from src.db.models.game import Game

    stmt = (
        select(Prediction)
        .join(Game, Game.id == Prediction.game_id)
        .where(Prediction.actual_outcome.isnot(None))
    )
    if season_year:
        stmt = stmt.where(Game.season_year == season_year)
    stmt = stmt.order_by(Prediction.predicted_at)

    result = await db.execute(stmt)
    predictions = list(result.scalars().all())

    if not predictions:
        return {"total": 0, "correct": 0, "accuracy": 0, "brier_score": 0, "calibration": [], "recent": []}

    total = len(predictions)
    correct = 0
    brier_sum = 0.0

    # Calibration buckets (10 bins from 0-100%)
    cal_buckets = {i: {"predicted_sum": 0.0, "actual_sum": 0, "count": 0} for i in range(10)}

    # Recent results (last 20)
    recent = []

    for pred in predictions:
        prob = pred.home_win_probability
        actual_home_win = 1 if pred.actual_outcome == "home_win" else 0

        # Correct if predicted prob > 0.5 and home won, or < 0.5 and away won
        predicted_home = prob >= 0.5
        was_correct = (predicted_home and actual_home_win) or (not predicted_home and not actual_home_win)
        if was_correct:
            correct += 1

        # Brier score component
        brier_sum += (prob - actual_home_win) ** 2

        # Calibration bucket
        bucket = min(int(prob * 10), 9)
        cal_buckets[bucket]["predicted_sum"] += prob
        cal_buckets[bucket]["actual_sum"] += actual_home_win
        cal_buckets[bucket]["count"] += 1

    # Build calibration data
    calibration = []
    for i in range(10):
        b = cal_buckets[i]
        if b["count"] > 0:
            calibration.append({
                "bin_label": f"{i*10}-{(i+1)*10}%",
                "bin_center": (i * 10 + 5),
                "predicted_avg": round(b["predicted_sum"] / b["count"] * 100, 1),
                "actual_avg": round(b["actual_sum"] / b["count"] * 100, 1),
                "count": b["count"],
            })

    # Recent 20 predictions
    for pred in predictions[-20:]:
        recent.append({
            "game_id": pred.game_id,
            "home_prob": round(pred.home_win_probability * 100, 1),
            "outcome": pred.actual_outcome,
            "correct": (pred.home_win_probability >= 0.5 and pred.actual_outcome == "home_win") or
                       (pred.home_win_probability < 0.5 and pred.actual_outcome == "away_win"),
            "confidence": round(pred.confidence_score * 100, 1) if pred.confidence_score else None,
            "predicted_at": pred.predicted_at.strftime("%b %d") if pred.predicted_at else "",
        })
    recent.reverse()

    return {
        "total": total,
        "correct": correct,
        "accuracy": round(correct / total * 100, 1) if total else 0,
        "brier_score": round(brier_sum / total, 4) if total else 0,
        "calibration": calibration,
        "recent": recent,
    }


async def get_standings(db: AsyncSession, season_year: int | None = None) -> dict:
    """Compute MLB standings from TeamDailyStats.

    Returns an ordered dict keyed by division name (e.g. "AL East") with
    teams sorted by winning percentage descending and games-back computed.
    """
    # Subquery to find latest date per team
    latest_sub = (
        select(
            TeamDailyStats.team_id,
            func.max(TeamDailyStats.game_date).label("max_date"),
        )
        .group_by(TeamDailyStats.team_id)
        .subquery()
    )

    stmt = (
        select(
            TeamDailyStats,
            Team.name,
            Team.abbreviation,
            Team.league,
            Team.division,
            Team.mlb_id,
        )
        .join(Team, Team.id == TeamDailyStats.team_id)
        .join(
            latest_sub,
            (TeamDailyStats.team_id == latest_sub.c.team_id)
            & (TeamDailyStats.game_date == latest_sub.c.max_date),
        )
        .order_by(Team.league, Team.division, Team.name)
    )

    result = await db.execute(stmt)
    rows = result.all()

    divisions: dict[str, dict] = {}
    for tds, name, abbrev, league, division, mlb_id in rows:
        w = (tds.home_record_wins or 0) + (tds.away_record_wins or 0)
        l = (tds.home_record_losses or 0) + (tds.away_record_losses or 0)
        pct = w / (w + l) if (w + l) > 0 else 0.0

        div_key = f"{league} {division}"
        if div_key not in divisions:
            divisions[div_key] = {"league": league, "division": division, "teams": []}

        divisions[div_key]["teams"].append(
            {
                "team_id": tds.team_id,
                "mlb_id": mlb_id,
                "name": name,
                "abbreviation": abbrev,
                "wins": w,
                "losses": l,
                "pct": pct,
                "home_record": f"{tds.home_record_wins or 0}-{tds.home_record_losses or 0}",
                "away_record": f"{tds.away_record_wins or 0}-{tds.away_record_losses or 0}",
                "div_record": f"{tds.division_wins or 0}-{tds.division_losses or 0}",
                "last_10": f"{tds.wins_last_10 or 0}-{tds.losses_last_10 or 0}",
                "streak": (
                    f"{tds.streak_type or '-'}{tds.streak_count or 0}"
                    if tds.streak_type
                    else "-"
                ),
                "run_diff": (
                    (tds.home_record_wins or 0)
                    + (tds.away_record_wins or 0)
                    - (tds.home_record_losses or 0)
                    - (tds.away_record_losses or 0)
                ),
                "rs_per_game": tds.avg_runs_scored_last_30,
                "ra_per_game": tds.avg_runs_allowed_last_30,
            }
        )

    # Sort teams within each division by pct desc, then compute games back
    for div_key, div_data in divisions.items():
        div_data["teams"].sort(key=lambda t: t["pct"], reverse=True)
        if div_data["teams"]:
            leader_w = div_data["teams"][0]["wins"]
            leader_l = div_data["teams"][0]["losses"]
            for team in div_data["teams"]:
                gb = ((leader_w - team["wins"]) + (team["losses"] - leader_l)) / 2
                team["games_back"] = "-" if gb == 0 else f"{gb:.1f}"

    # Order: AL East, AL Central, AL West, NL East, NL Central, NL West
    div_order = [
        "AL East",
        "AL Central",
        "AL West",
        "NL East",
        "NL Central",
        "NL West",
    ]
    ordered: dict[str, dict] = {}
    for dk in div_order:
        if dk in divisions:
            ordered[dk] = divisions[dk]
    # Add any remaining divisions not in the standard order
    for dk in divisions:
        if dk not in ordered:
            ordered[dk] = divisions[dk]

    return ordered
