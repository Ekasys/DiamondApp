import logging
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.repositories import prediction_repo
from src.dependencies import get_db
from src.services import (
    alerts_service,
    analytics_service,
    explain_service,
    game_service,
    matchup_service,
    player_service,
    team_service,
)

logger = logging.getLogger(__name__)

router = APIRouter()
templates = Jinja2Templates(directory="templates")

# ---------------------------------------------------------------------------
# Jinja2 globals — available in every template automatically
# ---------------------------------------------------------------------------
templates.env.globals["player_headshot_url"] = (
    lambda mlb_id: f"https://img.mlbstatic.com/mlb-photos/image/upload/d_people:generic:headshot:67:current.png/w_213,q_auto:best/v1/people/{mlb_id}/headshot/67/current"
)
templates.env.globals["team_logo_url"] = (
    lambda mlb_id: f"https://www.mlbstatic.com/team-logos/team-cap-on-dark/{mlb_id}.svg"
)
# Dynamic current year so templates never hardcode year ranges
templates.env.globals["current_year"] = date.today().year


def _default_season(season_year: int | None) -> int:
    """Return the given season_year, or fall back to the current year."""
    return season_year if season_year is not None else date.today().year


def _date_context(d: date) -> dict:
    """Build common date-navigation context for game listing pages."""
    return {
        "date": d,
        "prev_date": (d - timedelta(days=1)).isoformat(),
        "next_date": (d + timedelta(days=1)).isoformat(),
    }


@router.get("/", response_class=HTMLResponse)
async def home(request: Request, db: AsyncSession = Depends(get_db)):
    """Home page: today's games with predictions."""
    try:
        today = date.today()
        games = await game_service.get_games_for_date(db, today)
        return templates.TemplateResponse(
            "pages/home.html",
            {"request": request, "games": games, **_date_context(today)},
        )
    except Exception:
        logger.exception("Error loading home page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/games/date/{game_date}", response_class=HTMLResponse)
async def games_by_date(
    request: Request,
    game_date: date,
    db: AsyncSession = Depends(get_db),
):
    """Games for a specific date."""
    try:
        games = await game_service.get_games_for_date(db, game_date)
        return templates.TemplateResponse(
            "pages/home.html",
            {"request": request, "games": games, **_date_context(game_date)},
        )
    except Exception:
        logger.exception("Error loading games by date")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/games/{game_id}", response_class=HTMLResponse)
async def game_detail(request: Request, game_id: int, db: AsyncSession = Depends(get_db)):
    """Game detail page."""
    try:
        game = await game_service.get_game_detail(db, game_id)
        if not game:
            return templates.TemplateResponse(
                "pages/404.html", {"request": request}, status_code=404
            )
        return templates.TemplateResponse(
            "pages/game_detail.html",
            {"request": request, "game": game},
        )
    except Exception:
        logger.exception("Error loading game detail")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/games/{game_id}/wpa", response_class=HTMLResponse)
async def game_wpa_page(request: Request, game_id: int, db: AsyncSession = Depends(get_db)):
    """Game WPA breakdown page."""
    try:
        game = await game_service.get_game_detail(db, game_id)
        if not game:
            return templates.TemplateResponse(
                "pages/404.html", {"request": request}, status_code=404
            )
        wpa_data = await analytics_service.get_game_wpa(db, game_id)
        leaders = await analytics_service.get_game_wpa_leaders(db, game_id)
        return templates.TemplateResponse(
            "pages/game_wpa.html",
            {
                "request": request,
                "game": game,
                "wpa_plays": wpa_data["plays"],
                "leaders": leaders,
            },
        )
    except Exception:
        logger.exception("Error loading game WPA page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/games/{game_id}/boxscore", response_class=HTMLResponse)
async def game_boxscore(request: Request, game_id: int, db: AsyncSession = Depends(get_db)):
    """HTMX partial: box score for a game."""
    try:
        box = await analytics_service.get_box_score(db, game_id)
        game = await game_service.get_game_detail(db, game_id)
        if not box or not game:
            return HTMLResponse('<div class="text-center py-8 text-gray-500">No box score data available.</div>')
        return templates.TemplateResponse(
            "partials/box_score.html",
            {"request": request, "box": box, "game": game},
        )
    except Exception:
        logger.exception("Error loading box score")
        return HTMLResponse(
            '<div class="text-center py-8 text-red-400">Error loading box score.</div>',
            status_code=500,
        )


@router.get("/games/{game_id}/explain", response_class=HTMLResponse)
async def game_explain_page(request: Request, game_id: int, db: AsyncSession = Depends(get_db)):
    """Prediction explainability page for a game."""
    try:
        game = await game_service.get_game_detail(db, game_id)
        explanation = await explain_service.explain_game(db, game_id)
        return templates.TemplateResponse(
            "pages/explain.html",
            {"request": request, "game": game, "explanation": explanation},
        )
    except Exception:
        logger.exception("Error loading game explain page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/predictions", response_class=HTMLResponse)
async def predictions_page(request: Request, db: AsyncSession = Depends(get_db)):
    """Predictions dashboard page."""
    try:
        today = date.today()
        predictions = await prediction_repo.get_predictions_by_date(db, today)
        return templates.TemplateResponse(
            "pages/predictions.html",
            {"request": request, "predictions": predictions, "date": today},
        )
    except Exception:
        logger.exception("Error loading predictions page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/players/leaders", response_class=HTMLResponse)
async def player_leaders_page(
    request: Request,
    season_year: int = Query(default=None, ge=2015, le=2030),
    stat: str = Query(default="war"),
    tab: str = Query(default="batting"),
    db: AsyncSession = Depends(get_db),
):
    """Player leaderboards page."""
    try:
        season_year = _default_season(season_year)
        batting = await player_service.get_batting_leaders(db, season_year, stat)
        pitching = await player_service.get_pitching_leaders(db, season_year, stat)
        return templates.TemplateResponse(
            "pages/player_leaders.html",
            {
                "request": request,
                "batting": batting,
                "pitching": pitching,
                "season_year": season_year,
                "selected_stat": stat,
                "active_tab": tab,
            },
        )
    except Exception:
        logger.exception("Error loading player leaders page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/players/compare", response_class=HTMLResponse)
async def player_compare(
    request: Request,
    p1: int = Query(default=0),
    p2: int = Query(default=0),
    db: AsyncSession = Depends(get_db),
):
    """Side-by-side player comparison page."""
    try:
        player1 = None
        player2 = None
        proj1 = []
        proj2 = []
        if p1:
            player1 = await player_service.get_player_detail(db, p1)
            proj1 = await prediction_repo.get_player_projections(db, p1)
        if p2:
            player2 = await player_service.get_player_detail(db, p2)
            proj2 = await prediction_repo.get_player_projections(db, p2)
        return templates.TemplateResponse(
            "pages/player_compare.html",
            {
                "request": request,
                "player1": player1,
                "player2": player2,
                "proj1": proj1,
                "proj2": proj2,
            },
        )
    except Exception:
        logger.exception("Error loading player comparison")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/players/{player_id}/spray-chart", response_class=HTMLResponse)
async def player_spray_chart(
    request: Request,
    player_id: int,
    season_year: int = Query(default=None, ge=2015, le=2030),
    db: AsyncSession = Depends(get_db),
):
    """HTMX partial: spray chart data as JSON in a script tag."""
    try:
        season_year = _default_season(season_year)
        data = await analytics_service.get_batted_ball_data(db, player_id, season_year)
        return templates.TemplateResponse(
            "partials/spray_chart.html",
            {"request": request, "data": data, "player_id": player_id},
        )
    except Exception:
        logger.exception("Error loading spray chart")
        return HTMLResponse('<div class="text-center py-4 text-red-400">Error loading chart.</div>')


@router.get("/players/{player_id}/pitch-movement", response_class=HTMLResponse)
async def player_pitch_movement(
    request: Request,
    player_id: int,
    season_year: int = Query(default=None, ge=2015, le=2030),
    db: AsyncSession = Depends(get_db),
):
    """HTMX partial: pitch movement scatter plot."""
    try:
        season_year = _default_season(season_year)
        data = await analytics_service.get_pitch_movement_data(db, player_id, season_year)
        return templates.TemplateResponse(
            "partials/pitch_movement.html",
            {"request": request, "data": data, "player_id": player_id},
        )
    except Exception:
        logger.exception("Error loading pitch movement")
        return HTMLResponse('<div class="text-center py-4 text-red-400">Error loading chart.</div>')


@router.get("/players/search", response_class=HTMLResponse)
async def player_search_page(
    request: Request,
    q: str = Query(default=""),
    db: AsyncSession = Depends(get_db),
):
    """Player search results page."""
    try:
        players = []
        if q:
            players = await player_service.search_players(db, q)
        return templates.TemplateResponse(
            "pages/player_search.html",
            {"request": request, "players": players, "query": q},
        )
    except Exception:
        logger.exception("Error loading player search page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/players/{player_id}", response_class=HTMLResponse)
async def player_profile(request: Request, player_id: int, db: AsyncSession = Depends(get_db)):
    """Player profile page."""
    try:
        player = await player_service.get_player_detail(db, player_id)
        if not player:
            return templates.TemplateResponse(
                "pages/404.html", {"request": request}, status_code=404
            )
        projections = await prediction_repo.get_player_projections(db, player_id)
        return templates.TemplateResponse(
            "pages/player_profile.html",
            {"request": request, "player": player, "projections": projections},
        )
    except Exception:
        logger.exception("Error loading player profile")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/teams", response_class=HTMLResponse)
async def teams_list(request: Request, db: AsyncSession = Depends(get_db)):
    """Teams listing page."""
    try:
        teams = await team_service.get_all_teams(db)
        return templates.TemplateResponse(
            "pages/teams.html",
            {"request": request, "teams": teams},
        )
    except Exception:
        logger.exception("Error loading teams list")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/teams/{team_id}", response_class=HTMLResponse)
async def team_profile(request: Request, team_id: int, db: AsyncSession = Depends(get_db)):
    """Team profile page."""
    try:
        team = await team_service.get_team_detail(db, team_id)
        if not team:
            return templates.TemplateResponse(
                "pages/404.html", {"request": request}, status_code=404
            )
        roster = await player_service.get_players_by_team(db, team_id)
        return templates.TemplateResponse(
            "pages/team_profile.html",
            {"request": request, "team": team, "roster": roster},
        )
    except Exception:
        logger.exception("Error loading team profile")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/standings", response_class=HTMLResponse)
async def standings_page(request: Request, db: AsyncSession = Depends(get_db)):
    """MLB Standings page."""
    try:
        standings = await analytics_service.get_standings(db)
        return templates.TemplateResponse(
            "pages/standings.html",
            {"request": request, "standings": standings},
        )
    except Exception:
        logger.exception("Error loading standings page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/analytics/accuracy", response_class=HTMLResponse)
async def prediction_accuracy_page(
    request: Request,
    season_year: int = Query(default=None, ge=2015, le=2030),
    db: AsyncSession = Depends(get_db),
):
    """Prediction accuracy tracker page."""
    try:
        if season_year is None:
            # Default to the most recent year that has resolved predictions
            from sqlalchemy import func as sqlfunc, select as sqlselect
            from src.db.models.prediction import Prediction
            from src.db.models.game import Game as GameModel

            max_year_stmt = (
                sqlselect(sqlfunc.max(GameModel.season_year))
                .join(Prediction, Prediction.game_id == GameModel.id)
                .where(Prediction.actual_outcome.isnot(None))
            )
            result = await db.execute(max_year_stmt)
            latest = result.scalar_one_or_none()
            season_year = latest if latest else date.today().year

        accuracy = await analytics_service.get_prediction_accuracy(db, season_year)
        return templates.TemplateResponse(
            "pages/prediction_accuracy.html",
            {"request": request, "accuracy": accuracy, "season_year": season_year},
        )
    except Exception:
        logger.exception("Error loading prediction accuracy page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/schedule", response_class=HTMLResponse)
async def schedule_page(
    request: Request,
    start: date | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Weekly schedule view."""
    try:
        if start is None:
            today = date.today()
            # Start from Monday of current week
            start = today - timedelta(days=today.weekday())

        schedule = await game_service.get_weekly_schedule(db, start)
        prev_week = (start - timedelta(days=7)).isoformat()
        next_week = (start + timedelta(days=7)).isoformat()

        return templates.TemplateResponse(
            "pages/schedule.html",
            {
                "request": request,
                "schedule": schedule,
                "prev_week": prev_week,
                "next_week": next_week,
            },
        )
    except Exception:
        logger.exception("Error loading schedule page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/teams/{team_id}/schedule", response_class=HTMLResponse)
async def team_schedule(
    request: Request,
    team_id: int,
    db: AsyncSession = Depends(get_db),
):
    """HTMX partial: upcoming games for a team."""
    try:
        today = date.today()
        start = today - timedelta(days=7)
        end = today + timedelta(days=14)
        games = await game_service.get_team_schedule(db, team_id, start, end)
        return templates.TemplateResponse(
            "partials/team_schedule.html",
            {"request": request, "games": games, "team_id": team_id, "today": today},
        )
    except Exception:
        logger.exception("Error loading team schedule")
        return HTMLResponse(
            '<div class="text-center py-8 text-red-400">Error loading schedule.</div>',
            status_code=500,
        )


# --- Analytics pages ---


@router.get("/analytics", response_class=HTMLResponse)
async def analytics_hub(request: Request):
    """Analytics hub page."""
    try:
        return templates.TemplateResponse(
            "pages/analytics.html",
            {"request": request},
        )
    except Exception:
        logger.exception("Error loading analytics hub")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/analytics/expected-stats", response_class=HTMLResponse)
async def expected_stats_page(
    request: Request,
    season_year: int = Query(default=None, ge=2015, le=2030),
    db: AsyncSession = Depends(get_db),
):
    """Expected stats regression candidates page."""
    try:
        if season_year is None:
            # Default to the most recent year that has xwOBA data
            from sqlalchemy import func as sqlfunc, select as sqlselect
            from src.db.models.stats import BattingStatsSeason as BSS

            max_year_stmt = (
                sqlselect(sqlfunc.max(BSS.season_year))
                .where(BSS.xwoba.isnot(None))
            )
            result = await db.execute(max_year_stmt)
            latest = result.scalar_one_or_none()
            season_year = latest if latest else date.today().year

        candidates = await analytics_service.get_regression_candidates(
            db, season_year
        )
        return templates.TemplateResponse(
            "pages/expected_stats.html",
            {"request": request, "candidates": candidates, "season_year": season_year},
        )
    except Exception:
        logger.exception("Error loading expected stats page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/analytics/team-trends", response_class=HTMLResponse)
async def team_trends_page(request: Request, db: AsyncSession = Depends(get_db)):
    """Team trends page."""
    try:
        today = date.today()
        trends = await analytics_service.get_all_team_trends(db, today)
        return templates.TemplateResponse(
            "pages/team_trends.html",
            {"request": request, "trends": trends},
        )
    except Exception:
        logger.exception("Error loading team trends page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/analytics/pitch-arsenal", response_class=HTMLResponse)
async def pitch_arsenal_page(request: Request):
    """Pitch arsenal search page."""
    try:
        return templates.TemplateResponse(
            "pages/pitch_arsenal.html",
            {"request": request, "arsenal": None},
        )
    except Exception:
        logger.exception("Error loading pitch arsenal page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/analytics/pitch-arsenal/results", response_class=HTMLResponse)
async def pitch_arsenal_results(
    request: Request,
    player_id: str = Query(...),
    season_year: int = Query(default=None, ge=2015, le=2030),
    db: AsyncSession = Depends(get_db),
):
    """HTMX partial: pitch arsenal results table."""
    try:
        season_year = _default_season(season_year)
        # Accept either a numeric player ID or a player name search
        resolved_id: int | None = None
        try:
            resolved_id = int(player_id)
        except ValueError:
            # Treat as a name search — find the first matching player
            matches = await player_service.search_players(db, player_id.strip(), limit=1)
            if matches:
                resolved_id = matches[0].id

        if resolved_id is None:
            return HTMLResponse(
                '<div class="text-center py-8 text-gray-500">'
                "No player found matching that name. Try a different search or use a player ID."
                "</div>"
            )

        arsenal = await analytics_service.get_pitch_arsenal(db, resolved_id, season_year)
        if not arsenal:
            return HTMLResponse(
                '<div class="text-center py-8 text-gray-500">No pitch data found for this player/season.</div>'
            )
        return templates.TemplateResponse(
            "partials/arsenal_table.html",
            {"request": request, "arsenal": arsenal, "season_year": season_year},
        )
    except Exception:
        logger.exception("Error loading arsenal results")
        return HTMLResponse(
            '<div class="text-center py-8 text-red-400">An error occurred. Please try again.</div>',
            status_code=500,
        )


@router.get("/analytics/pitch-arsenal/leaderboard", response_class=HTMLResponse)
async def pitch_arsenal_leaderboard(
    request: Request,
    pitch_type: str = Query(default="FF"),
    sort_by: str = Query(default="whiff_pct"),
    season_year: int = Query(default=None, ge=2015, le=2030),
    db: AsyncSession = Depends(get_db),
):
    """HTMX partial: pitch type leaderboard table."""
    try:
        season_year = _default_season(season_year)
        leaders = await analytics_service.get_arsenal_leaderboard(
            db, season_year, pitch_type, sort_by
        )
        return templates.TemplateResponse(
            "partials/arsenal_leaderboard.html",
            {
                "request": request,
                "leaders": leaders,
                "pitch_type": pitch_type,
                "sort_by": sort_by,
                "season_year": season_year,
            },
        )
    except Exception:
        logger.exception("Error loading arsenal leaderboard")
        return HTMLResponse(
            '<div class="text-center py-8 text-red-400">An error occurred loading the leaderboard.</div>',
            status_code=500,
        )


# --- Phase 4: Matchups, Alerts ---


@router.get("/analytics/matchups", response_class=HTMLResponse)
async def matchups_page(request: Request):
    """Matchup analysis page."""
    try:
        return templates.TemplateResponse(
            "pages/matchups.html",
            {"request": request, "matchup": None},
        )
    except Exception:
        logger.exception("Error loading matchups page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )


@router.get("/analytics/matchups/result", response_class=HTMLResponse)
async def matchup_result(
    request: Request,
    pitcher_id: str = Query(...),
    batter_id: str = Query(...),
    season_year: int = Query(default=None, ge=2015, le=2030),
    db: AsyncSession = Depends(get_db),
):
    """HTMX partial: matchup analysis result."""
    try:
        season_year = _default_season(season_year)
        resolved_pitcher: int | None = None
        resolved_batter: int | None = None

        try:
            resolved_pitcher = int(pitcher_id)
        except ValueError:
            matches = await player_service.search_players(db, pitcher_id.strip(), limit=1)
            if matches:
                resolved_pitcher = matches[0].id

        try:
            resolved_batter = int(batter_id)
        except ValueError:
            matches = await player_service.search_players(db, batter_id.strip(), limit=1)
            if matches:
                resolved_batter = matches[0].id

        if not resolved_pitcher or not resolved_batter:
            missing = []
            if not resolved_pitcher:
                missing.append("pitcher")
            if not resolved_batter:
                missing.append("batter")
            return HTMLResponse(
                f'<div class="text-center py-8 text-gray-500">'
                f'Could not find {" or ".join(missing)}. Try a different name or use a player ID.'
                f"</div>"
            )

        matchup = await matchup_service.get_matchup(db, resolved_pitcher, resolved_batter, season_year)
        if not matchup:
            return HTMLResponse(
                '<div class="text-center py-8 text-gray-500">No matchup data found.</div>'
            )
        return templates.TemplateResponse(
            "partials/matchup_card.html",
            {"request": request, "matchup": matchup},
        )
    except Exception:
        logger.exception("Error loading matchup result")
        return HTMLResponse(
            '<div class="text-center py-8 text-red-400">An error occurred. Please try again.</div>',
            status_code=500,
        )


@router.get("/analytics/alerts", response_class=HTMLResponse)
async def alerts_page(
    request: Request,
    season_year: int = Query(default=None, ge=2015, le=2030),
    severity: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Regression alerts page."""
    try:
        season_year = _default_season(season_year)
        summary = await alerts_service.get_alerts(
            db, season_year, severity_filter=severity
        )
        return templates.TemplateResponse(
            "pages/alerts.html",
            {
                "request": request,
                "summary": summary,
                "season_year": season_year,
                "severity_filter": severity,
            },
        )
    except Exception:
        logger.exception("Error loading alerts page")
        return templates.TemplateResponse(
            "pages/error.html", {"request": request}, status_code=500
        )
