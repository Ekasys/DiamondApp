"""Team trend detection using rolling windows.

Computes rolling 10-game and 30-game windows for team performance,
including streaks, home/away splits, and division records.
"""

from datetime import date, datetime, timezone

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from src.db.models.game import Game
from src.db.models.team import Team
from src.db.models.team_daily_stats import TeamDailyStats


class TeamTrendCalculator:
    """Compute daily team trend snapshots from game results."""

    def __init__(self, session: Session):
        self.session = session

    def compute_team_daily_stats(
        self, team_id: int, as_of_date: date
    ) -> dict:
        """Compute rolling stats for a team as of a given date.

        Returns dict matching TeamDailyStats fields.
        """
        stats = {
            "team_id": team_id,
            "game_date": as_of_date,
        }

        # Get last 10 finished games
        last_10 = self._get_recent_games(team_id, as_of_date, limit=10)
        w10, l10, rd10 = self._compute_record(last_10, team_id)
        stats["wins_last_10"] = w10
        stats["losses_last_10"] = l10
        stats["run_diff_last_10"] = rd10

        # Streak
        streak_type, streak_count = self._compute_streak(team_id, as_of_date)
        stats["streak_type"] = streak_type
        stats["streak_count"] = streak_count

        # Home/away splits for current season
        season_year = as_of_date.year
        home_w, home_l = self._compute_split_record(
            team_id, season_year, as_of_date, split="home"
        )
        away_w, away_l = self._compute_split_record(
            team_id, season_year, as_of_date, split="away"
        )
        stats["home_record_wins"] = home_w
        stats["home_record_losses"] = home_l
        stats["away_record_wins"] = away_w
        stats["away_record_losses"] = away_l

        # Division record
        div_w, div_l = self._compute_division_record(
            team_id, season_year, as_of_date
        )
        stats["division_wins"] = div_w
        stats["division_losses"] = div_l

        # Last 30 games: avg runs scored/allowed
        last_30 = self._get_recent_games(team_id, as_of_date, limit=30)
        avg_scored, avg_allowed = self._compute_run_averages(last_30, team_id)
        stats["avg_runs_scored_last_30"] = avg_scored
        stats["avg_runs_allowed_last_30"] = avg_allowed

        stats["computed_at"] = datetime.now(timezone.utc)

        return stats

    def update_all_teams(self, as_of_date: date) -> int:
        """Compute and upsert daily stats for all active teams.

        Returns number of teams updated.
        """
        teams = (
            self.session.query(Team)
            .filter(Team.is_active.is_(True))
            .all()
        )
        count = 0

        for team in teams:
            stats = self.compute_team_daily_stats(team.id, as_of_date)

            existing = (
                self.session.query(TeamDailyStats)
                .filter_by(team_id=team.id, game_date=as_of_date)
                .first()
            )

            if existing:
                for key, value in stats.items():
                    if key not in ("team_id", "game_date"):
                        setattr(existing, key, value)
            else:
                self.session.add(TeamDailyStats(**stats))

            count += 1

        self.session.commit()
        return count

    def _get_recent_games(
        self, team_id: int, as_of_date: date, limit: int = 10
    ) -> list[Game]:
        stmt = (
            select(Game)
            .where(
                or_(
                    Game.home_team_id == team_id,
                    Game.away_team_id == team_id,
                ),
                Game.status == "final",
                Game.game_date <= as_of_date,
            )
            .order_by(Game.game_date.desc())
            .limit(limit)
        )
        return list(self.session.execute(stmt).scalars().all())

    def _compute_record(
        self, games: list[Game], team_id: int
    ) -> tuple[int, int, int]:
        wins = 0
        losses = 0
        run_diff = 0

        for g in games:
            if g.home_score is None or g.away_score is None:
                continue
            is_home = g.home_team_id == team_id
            team_score = g.home_score if is_home else g.away_score
            opp_score = g.away_score if is_home else g.home_score
            run_diff += team_score - opp_score

            if team_score > opp_score:
                wins += 1
            else:
                losses += 1

        return wins, losses, run_diff

    def _compute_streak(
        self, team_id: int, as_of_date: date
    ) -> tuple[str | None, int]:
        games = self._get_recent_games(team_id, as_of_date, limit=30)
        if not games:
            return None, 0

        streak_type = None
        streak_count = 0

        for g in games:
            if g.home_score is None or g.away_score is None:
                continue
            is_home = g.home_team_id == team_id
            team_score = g.home_score if is_home else g.away_score
            opp_score = g.away_score if is_home else g.home_score
            won = team_score > opp_score
            current = "W" if won else "L"

            if streak_type is None:
                streak_type = current
                streak_count = 1
            elif current == streak_type:
                streak_count += 1
            else:
                break

        return streak_type, streak_count

    def _compute_split_record(
        self,
        team_id: int,
        season_year: int,
        as_of_date: date,
        split: str,
    ) -> tuple[int, int]:
        if split == "home":
            team_filter = Game.home_team_id == team_id
        else:
            team_filter = Game.away_team_id == team_id

        stmt = (
            select(Game)
            .where(
                team_filter,
                Game.status == "final",
                Game.season_year == season_year,
                Game.game_date <= as_of_date,
            )
        )
        games = list(self.session.execute(stmt).scalars().all())

        wins = 0
        losses = 0
        for g in games:
            if g.home_score is None or g.away_score is None:
                continue
            is_home = g.home_team_id == team_id
            team_score = g.home_score if is_home else g.away_score
            opp_score = g.away_score if is_home else g.home_score
            if team_score > opp_score:
                wins += 1
            else:
                losses += 1

        return wins, losses

    def _compute_division_record(
        self, team_id: int, season_year: int, as_of_date: date
    ) -> tuple[int, int]:
        team = self.session.get(Team, team_id)
        if not team:
            return 0, 0

        # Get teams in same division
        div_teams = (
            self.session.query(Team.id)
            .filter(
                Team.division == team.division,
                Team.league == team.league,
                Team.id != team_id,
                Team.is_active.is_(True),
            )
            .all()
        )
        div_team_ids = {t.id for t in div_teams}
        if not div_team_ids:
            return 0, 0

        # Games against division opponents
        stmt = (
            select(Game)
            .where(
                or_(
                    and_(
                        Game.home_team_id == team_id,
                        Game.away_team_id.in_(div_team_ids),
                    ),
                    and_(
                        Game.away_team_id == team_id,
                        Game.home_team_id.in_(div_team_ids),
                    ),
                ),
                Game.status == "final",
                Game.season_year == season_year,
                Game.game_date <= as_of_date,
            )
        )
        games = list(self.session.execute(stmt).scalars().all())

        wins = 0
        losses = 0
        for g in games:
            is_home = g.home_team_id == team_id
            team_score = g.home_score if is_home else g.away_score
            opp_score = g.away_score if is_home else g.home_score
            if team_score is None or opp_score is None:
                continue
            if team_score > opp_score:
                wins += 1
            else:
                losses += 1

        return wins, losses

    def _compute_run_averages(
        self, games: list[Game], team_id: int
    ) -> tuple[float | None, float | None]:
        if not games:
            return None, None

        scored = []
        allowed = []
        for g in games:
            if g.home_score is None or g.away_score is None:
                continue
            is_home = g.home_team_id == team_id
            scored.append(g.home_score if is_home else g.away_score)
            allowed.append(g.away_score if is_home else g.home_score)

        if not scored:
            return None, None

        return (
            round(sum(scored) / len(scored), 2),
            round(sum(allowed) / len(allowed), 2),
        )
