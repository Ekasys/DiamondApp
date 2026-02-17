"""Fetch data from MLB Stats API (schedules, rosters, lineups)."""

from datetime import date, datetime

import statsapi

from src.db.engine import SyncSessionLocal
from src.db.models.game import Game
from src.db.models.player import Player
from src.db.models.team import Team


def _parse_league(league_dict: dict) -> str:
    """Derive 'AL' or 'NL' from the MLB API league object."""
    # MLB API league IDs: 103 = AL, 104 = NL
    league_id = league_dict.get("id")
    if league_id == 103:
        return "AL"
    if league_id == 104:
        return "NL"
    # Fallback: parse from name
    name = league_dict.get("name", "")
    if "American" in name:
        return "AL"
    if "National" in name:
        return "NL"
    return ""


def fetch_and_store_teams() -> int:
    """Fetch all MLB teams and store/update in the database. Returns count of teams."""
    teams_data = statsapi.get("teams", {"sportIds": 1})
    count = 0
    with SyncSessionLocal() as session:
        for t in teams_data.get("teams", []):
            league = _parse_league(t.get("league", {}))
            division = t.get("division", {}).get("name", "").split()[-1]
            existing = session.query(Team).filter_by(mlb_id=t["id"]).first()
            if existing:
                existing.name = t["name"]
                existing.abbreviation = t.get("abbreviation", "")
                existing.league = league
                existing.division = division
                existing.is_active = t.get("active", True)
            else:
                team = Team(
                    mlb_id=t["id"],
                    name=t["name"],
                    abbreviation=t.get("abbreviation", ""),
                    league=league,
                    division=division,
                    ballpark_name=t.get("venue", {}).get("name"),
                    is_active=t.get("active", True),
                )
                session.add(team)
            count += 1
        session.commit()
    return count


def fetch_roster(team_mlb_id: int) -> list[dict]:
    """Fetch the 40-man roster for a team."""
    try:
        roster = statsapi.roster(team_mlb_id, rosterType="40Man")
        # The roster function returns a formatted string; use the API directly
        data = statsapi.get("team_roster", {"teamId": team_mlb_id, "rosterType": "40Man"})
        return data.get("roster", [])
    except Exception:
        return []


def fetch_and_store_players(team_mlb_id: int) -> int:
    """Fetch roster for a team and store/update players. Returns count."""
    roster_data = fetch_roster(team_mlb_id)
    count = 0
    with SyncSessionLocal() as session:
        team = session.query(Team).filter_by(mlb_id=team_mlb_id).first()
        if not team:
            return 0
        for entry in roster_data:
            person = entry.get("person", {})
            position = entry.get("position", {})
            mlb_id = person.get("id")
            if not mlb_id:
                continue
            existing = session.query(Player).filter_by(mlb_id=mlb_id).first()
            if existing:
                existing.full_name = person.get("fullName", "")
                existing.position = position.get("abbreviation", "")
                existing.team_id = team.id
                existing.is_active = True
            else:
                player = Player(
                    mlb_id=mlb_id,
                    full_name=person.get("fullName", ""),
                    position=position.get("abbreviation", ""),
                    bats=person.get("batSide", {}).get("code"),
                    throws=person.get("pitchHand", {}).get("code"),
                    team_id=team.id,
                    is_active=True,
                )
                birth_str = person.get("birthDate")
                if birth_str:
                    try:
                        player.birth_date = datetime.strptime(birth_str, "%Y-%m-%d").date()
                    except ValueError:
                        pass
                session.add(player)
            count += 1
        session.commit()
    return count


def fetch_schedule(start_date: date, end_date: date) -> list[dict]:
    """Fetch game schedule between two dates."""
    sched = statsapi.schedule(
        start_date=start_date.strftime("%Y-%m-%d"),
        end_date=end_date.strftime("%Y-%m-%d"),
    )
    return sched


def _resolve_player_id(session, name: str | None, _cache: dict = {}) -> int | None:
    """Resolve a player name to a Player.id, with caching."""
    if not name:
        return None
    if name in _cache:
        return _cache[name]
    player = session.query(Player).filter(Player.full_name == name).first()
    pid = player.id if player else None
    _cache[name] = pid
    return pid


def fetch_and_store_games(start_date: date, end_date: date) -> int:
    """Fetch games for a date range and store/update. Returns count."""
    games = fetch_schedule(start_date, end_date)
    count = 0
    with SyncSessionLocal() as session:
        for g in games:
            game_pk = g.get("game_id")
            if not game_pk:
                continue
            existing = session.query(Game).filter_by(mlb_game_pk=game_pk).first()
            game_date = datetime.strptime(g["game_date"], "%Y-%m-%d").date()

            # Look up team IDs
            home_team = session.query(Team).filter_by(mlb_id=g.get("home_id")).first()
            away_team = session.query(Team).filter_by(mlb_id=g.get("away_id")).first()
            if not home_team or not away_team:
                continue

            status_map = {
                "Final": "final",
                "In Progress": "in_progress",
                "Pre-Game": "scheduled",
                "Scheduled": "scheduled",
                "Warmup": "scheduled",
            }
            status = status_map.get(g.get("status", ""), "scheduled")

            # Resolve pitcher names to player IDs
            home_sp_id = _resolve_player_id(session, g.get("home_probable_pitcher"))
            away_sp_id = _resolve_player_id(session, g.get("away_probable_pitcher"))
            win_id = _resolve_player_id(session, g.get("winning_pitcher"))
            loss_id = _resolve_player_id(session, g.get("losing_pitcher"))
            save_id = _resolve_player_id(session, g.get("save_pitcher"))

            if existing:
                existing.home_score = g.get("home_score")
                existing.away_score = g.get("away_score")
                existing.status = status
                existing.venue_name = g.get("venue_name")
                # Update starters and decision pitchers if not already set
                if home_sp_id and not existing.home_starter_id:
                    existing.home_starter_id = home_sp_id
                if away_sp_id and not existing.away_starter_id:
                    existing.away_starter_id = away_sp_id
                if win_id:
                    existing.winning_pitcher_id = win_id
                if loss_id:
                    existing.losing_pitcher_id = loss_id
                if save_id:
                    existing.save_pitcher_id = save_id
            else:
                game = Game(
                    mlb_game_pk=game_pk,
                    season_year=game_date.year,
                    game_date=game_date,
                    game_type="R" if g.get("game_type") == "R" else "P",
                    home_team_id=home_team.id,
                    away_team_id=away_team.id,
                    venue_name=g.get("venue_name"),
                    home_score=g.get("home_score"),
                    away_score=g.get("away_score"),
                    status=status,
                    home_starter_id=home_sp_id,
                    away_starter_id=away_sp_id,
                    winning_pitcher_id=win_id,
                    losing_pitcher_id=loss_id,
                    save_pitcher_id=save_id,
                )
                session.add(game)
            count += 1
        session.commit()
    return count


def fetch_probable_pitchers(game_date: date) -> list[dict]:
    """Fetch probable pitchers for games on a given date."""
    sched = statsapi.schedule(date=game_date.strftime("%Y-%m-%d"))
    results = []
    for g in sched:
        results.append({
            "game_pk": g.get("game_id"),
            "home_probable_pitcher": g.get("home_probable_pitcher"),
            "away_probable_pitcher": g.get("away_probable_pitcher"),
        })
    return results
