"""Win Probability Added (WPA) calculation.

Builds a win expectancy matrix from historical game data, then uses it
to compute per-PA WPA values for game breakdowns and leaderboards.
"""

import logging
from collections import defaultdict
from datetime import date

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from src.db.models.game import Game
from src.db.models.pitch import Pitch
from src.db.models.player import Player
from src.db.models.win_expectancy import WinExpectancyMatrix

logger = logging.getLogger(__name__)


class WPACalculator:
    """Build win expectancy matrices and compute WPA."""

    # Clamp run differential to avoid sparse matrix cells
    MAX_RUN_DIFF = 10

    def __init__(self, session: Session):
        self.session = session
        self._matrix_cache: dict[tuple, float] | None = None

    def build_win_expectancy_matrix(
        self,
        start_year: int = 2015,
        end_year: int = 2024,
    ) -> int:
        """Build win expectancy lookup from historical play-by-play data.

        For each game situation (inning, half, outs, base state, run diff),
        computes the fraction of times the home team won from that state.

        Uses pitch-level data since each pitch has inning/outs/event context,
        and we reconstruct game states from at-bat-ending events.

        Returns number of matrix entries created.
        """
        logger.info(
            "Building win expectancy matrix from %d-%d", start_year, end_year
        )

        # Aggregate by game situation: for each at-bat-ending pitch,
        # record the game state and whether the home team ultimately won.
        # We need game outcomes for this.
        situations: dict[tuple, list[bool]] = defaultdict(list)

        # Process year by year to manage memory
        for year in range(start_year, end_year + 1):
            logger.info("Processing year %d for WE matrix", year)
            self._process_year_for_matrix(year, situations)

        # Delete existing matrix entries for this date range
        self.session.query(WinExpectancyMatrix).filter(
            WinExpectancyMatrix.source_start_year == start_year,
            WinExpectancyMatrix.source_end_year == end_year,
        ).delete()

        # Store results
        entries_created = 0
        for state_key, outcomes in situations.items():
            if len(outcomes) < 10:  # skip sparse cells
                continue

            inning, half, outs, r1b, r2b, r3b, run_diff = state_key
            win_pct = sum(outcomes) / len(outcomes)

            entry = WinExpectancyMatrix(
                inning=inning,
                half=half,
                outs=outs,
                runner_on_1b=r1b,
                runner_on_2b=r2b,
                runner_on_3b=r3b,
                run_differential=run_diff,
                win_probability=round(win_pct, 4),
                sample_size=len(outcomes),
                source_start_year=start_year,
                source_end_year=end_year,
            )
            self.session.add(entry)
            entries_created += 1

        self.session.commit()
        logger.info("Created %d win expectancy matrix entries", entries_created)
        return entries_created

    def _process_year_for_matrix(
        self,
        year: int,
        situations: dict[tuple, list[bool]],
    ) -> None:
        """Process one season of games to populate the situations dict."""
        # Get all final games for the year
        games = (
            self.session.query(Game)
            .filter(Game.season_year == year, Game.status == "final")
            .all()
        )

        game_outcomes: dict[int, bool] = {}
        for g in games:
            if g.home_score is not None and g.away_score is not None:
                game_outcomes[g.id] = g.home_score > g.away_score

        if not game_outcomes:
            return

        # Get at-bat-ending pitches for these games
        game_ids = list(game_outcomes.keys())

        # Process in chunks to avoid huge queries
        chunk_size = 500
        for i in range(0, len(game_ids), chunk_size):
            chunk_ids = game_ids[i : i + chunk_size]

            pitches = (
                self.session.query(Pitch)
                .filter(
                    Pitch.game_id.in_(chunk_ids),
                    Pitch.events.isnot(None),
                )
                .order_by(Pitch.game_id, Pitch.at_bat_number)
                .all()
            )

            # Track base state per game as we process at-bats
            # We approximate: we know inning, half, and can track outs
            # For simplicity, use runners on base from play-by-play reconstruction
            # Since we don't have explicit runner data on pitches, we track
            # outs and assume base state from event types
            current_game_id = None
            outs_in_inning = 0
            run_diff = 0
            runners = [False, False, False]  # 1b, 2b, 3b

            for pitch in pitches:
                if pitch.game_id != current_game_id:
                    current_game_id = pitch.game_id
                    outs_in_inning = 0
                    run_diff = 0
                    runners = [False, False, False]

                home_won = game_outcomes.get(pitch.game_id, False)

                # Clamp run differential
                clamped_diff = max(
                    -self.MAX_RUN_DIFF,
                    min(self.MAX_RUN_DIFF, run_diff),
                )

                # Record this game state
                inning = min(pitch.inning, 9)  # clamp extras to 9
                half = pitch.top_bottom[:3].lower()  # "Top" -> "top", "Bot" -> "bot"
                state = (
                    inning,
                    half,
                    min(outs_in_inning, 2),
                    runners[0],
                    runners[1],
                    runners[2],
                    clamped_diff,
                )
                situations[state].append(home_won)

                # Update state based on event
                event = pitch.events
                if event in ("strikeout", "strikeout_double_play"):
                    outs_in_inning += 1
                elif event in (
                    "field_out",
                    "flyout",
                    "groundout",
                    "lineout",
                    "pop_out",
                    "force_out",
                    "sac_fly",
                    "sac_bunt",
                    "fielders_choice_out",
                ):
                    outs_in_inning += 1
                    runners = [False, False, False]
                elif event in ("double_play", "grounded_into_double_play"):
                    outs_in_inning += 2
                    runners = [False, False, False]
                elif event == "triple_play":
                    outs_in_inning += 3
                    runners = [False, False, False]
                elif event == "single":
                    runners = [True, runners[0], runners[1]]
                elif event == "double":
                    runners = [False, True, runners[0]]
                elif event == "triple":
                    runners = [False, False, True]
                elif event in ("home_run",):
                    scored = 1 + sum(runners)
                    if half == "bot":
                        run_diff += scored
                    else:
                        run_diff -= scored
                    runners = [False, False, False]
                elif event in ("walk", "hit_by_pitch", "intent_walk"):
                    if runners[0]:
                        if runners[1]:
                            if runners[2]:
                                # bases loaded walk
                                if half == "bot":
                                    run_diff += 1
                                else:
                                    run_diff -= 1
                            runners[2] = True
                        runners[1] = True
                    runners[0] = True

                # Reset on half-inning change (3 outs)
                if outs_in_inning >= 3:
                    outs_in_inning = 0
                    runners = [False, False, False]

    def load_matrix(self) -> dict[tuple, float]:
        """Load the win expectancy matrix into memory for fast lookups."""
        if self._matrix_cache is not None:
            return self._matrix_cache

        rows = self.session.query(WinExpectancyMatrix).all()
        self._matrix_cache = {}
        for row in rows:
            key = (
                row.inning,
                row.half,
                row.outs,
                row.runner_on_1b,
                row.runner_on_2b,
                row.runner_on_3b,
                row.run_differential,
            )
            self._matrix_cache[key] = row.win_probability

        logger.info("Loaded %d win expectancy entries", len(self._matrix_cache))
        return self._matrix_cache

    def get_win_probability(
        self,
        inning: int,
        half: str,
        outs: int,
        runner_on_1b: bool,
        runner_on_2b: bool,
        runner_on_3b: bool,
        run_differential: int,
    ) -> float:
        """Look up win probability for a game state.

        Falls back to 0.5 if the exact state isn't in the matrix.
        """
        matrix = self.load_matrix()
        clamped_diff = max(
            -self.MAX_RUN_DIFF, min(self.MAX_RUN_DIFF, run_differential)
        )
        clamped_inning = min(inning, 9)

        key = (
            clamped_inning,
            half,
            outs,
            runner_on_1b,
            runner_on_2b,
            runner_on_3b,
            clamped_diff,
        )

        if key in matrix:
            return matrix[key]

        # Fallback: try without runners (most populated cells)
        fallback_key = (
            clamped_inning,
            half,
            outs,
            False,
            False,
            False,
            clamped_diff,
        )
        if fallback_key in matrix:
            return matrix[fallback_key]

        # Default
        return 0.5

    def compute_game_wpa(self, game_id: int) -> list[dict]:
        """Compute WPA for each at-bat in a game.

        Returns list of dicts with at_bat_number, batter_id, pitcher_id,
        event, win_prob_before, win_prob_after, wpa.
        """
        matrix = self.load_matrix()

        pitches = (
            self.session.query(Pitch)
            .filter(Pitch.game_id == game_id, Pitch.events.isnot(None))
            .order_by(Pitch.at_bat_number)
            .all()
        )

        if not pitches:
            return []

        game = self.session.get(Game, game_id)
        if not game:
            return []

        results = []
        outs_in_inning = 0
        run_diff = 0
        runners = [False, False, False]

        for i, pitch in enumerate(pitches):
            inning = min(pitch.inning, 9)
            half = pitch.top_bottom[:3].lower()
            clamped_diff = max(
                -self.MAX_RUN_DIFF, min(self.MAX_RUN_DIFF, run_diff)
            )

            wp_before = self.get_win_probability(
                inning,
                half,
                min(outs_in_inning, 2),
                runners[0],
                runners[1],
                runners[2],
                clamped_diff,
            )

            # Simulate the event to get the after-state
            new_outs = outs_in_inning
            new_diff = run_diff
            new_runners = list(runners)

            event = pitch.events
            if event in ("strikeout", "strikeout_double_play"):
                new_outs += 1
            elif event in (
                "field_out", "flyout", "groundout", "lineout",
                "pop_out", "force_out", "sac_fly", "sac_bunt",
                "fielders_choice_out",
            ):
                new_outs += 1
                new_runners = [False, False, False]
            elif event in ("double_play", "grounded_into_double_play"):
                new_outs += 2
                new_runners = [False, False, False]
            elif event == "triple_play":
                new_outs += 3
                new_runners = [False, False, False]
            elif event == "single":
                new_runners = [True, runners[0], runners[1]]
            elif event == "double":
                new_runners = [False, True, runners[0]]
            elif event == "triple":
                new_runners = [False, False, True]
            elif event == "home_run":
                scored = 1 + sum(runners)
                if half == "bot":
                    new_diff += scored
                else:
                    new_diff -= scored
                new_runners = [False, False, False]
            elif event in ("walk", "hit_by_pitch", "intent_walk"):
                if new_runners[0]:
                    if new_runners[1]:
                        if new_runners[2]:
                            if half == "bot":
                                new_diff += 1
                            else:
                                new_diff -= 1
                        new_runners[2] = True
                    new_runners[1] = True
                new_runners[0] = True

            half_changed = new_outs >= 3
            if half_changed:
                new_outs = 0
                new_runners = [False, False, False]

            # Determine next half/inning for after-state
            next_inning = inning
            next_half = half
            if half_changed:
                if half == "top":
                    next_half = "bot"
                else:
                    next_half = "top"
                    next_inning = min(inning + 1, 9)

            new_clamped_diff = max(
                -self.MAX_RUN_DIFF, min(self.MAX_RUN_DIFF, new_diff)
            )

            wp_after = self.get_win_probability(
                next_inning,
                next_half,
                min(new_outs, 2),
                new_runners[0],
                new_runners[1],
                new_runners[2],
                new_clamped_diff,
            )

            wpa = wp_after - wp_before

            results.append(
                {
                    "at_bat_number": pitch.at_bat_number,
                    "inning": pitch.inning,
                    "half": pitch.top_bottom,
                    "batter_id": pitch.batter_id,
                    "pitcher_id": pitch.pitcher_id,
                    "event": event,
                    "win_prob_before": round(wp_before, 4),
                    "win_prob_after": round(wp_after, 4),
                    "wpa": round(wpa, 4),
                }
            )

            # Advance state
            outs_in_inning = new_outs
            run_diff = new_diff
            runners = new_runners

        return results

    def get_game_wpa_leaders(
        self, game_id: int
    ) -> dict[str, list[dict]]:
        """Get WPA leaders (positive and negative) for a game.

        Returns dict with 'positive' and 'negative' lists,
        aggregated by batter.
        """
        play_wpa = self.compute_game_wpa(game_id)
        if not play_wpa:
            return {"positive": [], "negative": []}

        # Aggregate WPA by batter
        batter_wpa: dict[int, float] = defaultdict(float)
        for play in play_wpa:
            batter_wpa[play["batter_id"]] += play["wpa"]

        # Resolve player names
        player_ids = list(batter_wpa.keys())
        player_names: dict[int, str] = {}
        if player_ids:
            players = (
                self.session.query(Player.id, Player.full_name)
                .filter(Player.id.in_(player_ids))
                .all()
            )
            player_names = {p.id: p.full_name for p in players}

        sorted_batters = sorted(
            batter_wpa.items(), key=lambda x: x[1], reverse=True
        )

        positive = [
            {
                "player_id": pid,
                "player_name": player_names.get(pid, f"Player #{pid}"),
                "wpa": round(wpa, 4),
            }
            for pid, wpa in sorted_batters
            if wpa > 0
        ]
        negative = [
            {
                "player_id": pid,
                "player_name": player_names.get(pid, f"Player #{pid}"),
                "wpa": round(wpa, 4),
            }
            for pid, wpa in sorted_batters
            if wpa < 0
        ]

        return {"positive": positive, "negative": negative[::-1]}
