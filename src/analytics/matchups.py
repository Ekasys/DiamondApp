"""Pitcher-batter matchup analysis with Bayesian shrinkage and K-NN similarity.

When direct matchup sample sizes are small, raw stats are noisy.
This module applies two corrections:

1. **Bayesian shrinkage**: Regress toward league-average or platoon-average
   using a Beta-Binomial prior. The more PAs in the matchup, the more weight
   goes to the observed stats; fewer PAs → more shrinkage to the prior.

2. **K-NN similar pitchers**: For matchups with very few PAs (< threshold),
   find K most similar pitchers (by pitch arsenal profile) and borrow their
   results against the same batter to build a weighted estimate.
"""

import math
from dataclasses import dataclass

from sqlalchemy import Float, Integer, and_, case, cast, func, select
from sqlalchemy.orm import Session

from src.db.models.matchup import PitcherBatterMatchup
from src.db.models.pitch import Pitch
from src.db.models.player import Player
from src.db.models.stats import BattingStatsSeason, PitchingStatsSeason


# ── Constants ──────────────────────────────────────────────────────
LEAGUE_AVG_WOBA = 0.315
LEAGUE_AVG_AVG = 0.248
LEAGUE_AVG_OBP = 0.315
LEAGUE_AVG_SLG = 0.400

# Bayesian prior strength (expressed as "pseudo plate-appearances").
# Higher = more shrinkage toward the prior.
PRIOR_PA = 40

# Platoon adjustment factors (LHP vs RHB advantage, etc.)
PLATOON_ADJ = {
    ("L", "R"): +0.015,   # LHP vs RHB: batter advantage
    ("R", "L"): +0.012,   # RHP vs LHB: batter advantage
    ("L", "L"): -0.015,   # LHP vs LHB: pitcher advantage (same-side)
    ("R", "R"): -0.008,   # RHP vs RHB: slight pitcher advantage
}

# K-NN thresholds
MIN_PA_DIRECT = 10          # Below this, blend K-NN results
KNN_K = 5                   # Number of similar pitchers
KNN_MIN_PITCHES = 200       # Minimum pitches to be in the similarity pool


@dataclass
class ShrunkMatchupStats:
    """Matchup stats after Bayesian shrinkage."""
    pitcher_id: int
    batter_id: int
    pitcher_name: str
    batter_name: str

    # Raw observed
    raw_pa: int
    raw_avg: float | None
    raw_obp: float | None
    raw_slg: float | None
    raw_woba: float | None

    # Shrunk estimates
    shrunk_avg: float
    shrunk_obp: float
    shrunk_slg: float
    shrunk_woba: float

    # Metadata
    shrinkage_weight: float    # 0..1, how much prior is used (1 = all prior)
    platoon_adj: float         # wOBA adjustment from platoon split
    sample_quality: str        # "high", "medium", "low"
    knn_used: bool             # Whether K-NN was blended in


class MatchupAnalyzer:
    """Analyze pitcher-batter matchups with statistical stabilization."""

    def __init__(self, session: Session):
        self.session = session

    # ── Public API ─────────────────────────────────────────────────

    def get_matchup(
        self,
        pitcher_id: int,
        batter_id: int,
        season_year: int,
    ) -> ShrunkMatchupStats | None:
        """Get stabilized matchup stats for a specific pitcher vs batter."""
        # Fetch raw matchup
        matchup = (
            self.session.query(PitcherBatterMatchup)
            .filter_by(
                pitcher_id=pitcher_id,
                batter_id=batter_id,
                season_year=season_year,
            )
            .first()
        )

        # Fetch pitcher/batter info for platoon
        pitcher = self.session.query(Player).filter_by(id=pitcher_id).first()
        batter = self.session.query(Player).filter_by(id=batter_id).first()
        if not pitcher or not batter:
            return None

        p_throws = pitcher.throws or "R"
        b_bats = batter.bats or "R"
        if b_bats == "S":  # switch hitter
            b_bats = "L" if p_throws == "R" else "R"

        platoon_key = (p_throws, b_bats)
        platoon_adj = PLATOON_ADJ.get(platoon_key, 0.0)

        # Determine prior (league avg + platoon)
        prior_woba = LEAGUE_AVG_WOBA + platoon_adj
        prior_avg = LEAGUE_AVG_AVG + (platoon_adj * 0.6)
        prior_obp = LEAGUE_AVG_OBP + (platoon_adj * 0.8)
        prior_slg = LEAGUE_AVG_SLG + (platoon_adj * 1.2)

        if matchup and matchup.pa and matchup.pa > 0:
            raw_pa = matchup.pa
            raw_avg = matchup.avg
            raw_obp = matchup.obp
            raw_slg = matchup.slg
            raw_woba = matchup.woba
        else:
            raw_pa = 0
            raw_avg = None
            raw_obp = None
            raw_slg = None
            raw_woba = None

        # Bayesian shrinkage: weight = PA / (PA + PRIOR_PA)
        obs_weight = raw_pa / (raw_pa + PRIOR_PA)
        prior_weight = 1.0 - obs_weight

        def shrink(observed, prior):
            if observed is not None:
                return obs_weight * observed + prior_weight * prior
            return prior

        shrunk_woba = shrink(raw_woba, prior_woba)
        shrunk_avg = shrink(raw_avg, prior_avg)
        shrunk_obp = shrink(raw_obp, prior_obp)
        shrunk_slg = shrink(raw_slg, prior_slg)

        # K-NN blending for very small samples
        knn_used = False
        if raw_pa < MIN_PA_DIRECT:
            knn_estimate = self._knn_matchup_estimate(
                pitcher_id, batter_id, season_year, p_throws
            )
            if knn_estimate is not None:
                knn_used = True
                # Blend: give KNN weight proportional to how little direct data we have
                knn_weight = max(0.0, 1.0 - (raw_pa / MIN_PA_DIRECT)) * 0.5
                shrunk_woba = (1 - knn_weight) * shrunk_woba + knn_weight * knn_estimate
                shrunk_avg = min(shrunk_avg, shrunk_woba * 0.85)  # keep consistent

        # Classify sample quality
        if raw_pa >= 30:
            quality = "high"
        elif raw_pa >= 10:
            quality = "medium"
        else:
            quality = "low"

        return ShrunkMatchupStats(
            pitcher_id=pitcher_id,
            batter_id=batter_id,
            pitcher_name=pitcher.full_name,
            batter_name=batter.full_name,
            raw_pa=raw_pa,
            raw_avg=round(raw_avg, 3) if raw_avg is not None else None,
            raw_obp=round(raw_obp, 3) if raw_obp is not None else None,
            raw_slg=round(raw_slg, 3) if raw_slg is not None else None,
            raw_woba=round(raw_woba, 3) if raw_woba is not None else None,
            shrunk_avg=round(shrunk_avg, 3),
            shrunk_obp=round(shrunk_obp, 3),
            shrunk_slg=round(shrunk_slg, 3),
            shrunk_woba=round(shrunk_woba, 3),
            shrinkage_weight=round(prior_weight, 3),
            platoon_adj=round(platoon_adj, 3),
            sample_quality=quality,
            knn_used=knn_used,
        )

    def get_lineup_matchups(
        self,
        pitcher_id: int,
        batter_ids: list[int],
        season_year: int,
    ) -> list[ShrunkMatchupStats]:
        """Get stabilized matchup stats for a pitcher vs an entire lineup."""
        results = []
        for batter_id in batter_ids:
            m = self.get_matchup(pitcher_id, batter_id, season_year)
            if m:
                results.append(m)
        return results

    def get_pitcher_matchup_summary(
        self,
        pitcher_id: int,
        season_year: int,
        min_pa: int = 5,
    ) -> dict:
        """Get summary of all batter matchups for a pitcher, grouped by quality.

        Returns dict with 'favorable', 'neutral', 'unfavorable' matchup lists,
        where classification is based on shrunk_woba relative to league avg.
        """
        matchups = (
            self.session.query(PitcherBatterMatchup)
            .filter_by(pitcher_id=pitcher_id, season_year=season_year)
            .filter(PitcherBatterMatchup.pa >= min_pa)
            .all()
        )

        favorable = []
        neutral = []
        unfavorable = []

        for m in matchups:
            stabilized = self.get_matchup(pitcher_id, m.batter_id, season_year)
            if not stabilized:
                continue

            entry = {
                "batter_id": stabilized.batter_id,
                "batter_name": stabilized.batter_name,
                "pa": stabilized.raw_pa,
                "shrunk_woba": stabilized.shrunk_woba,
                "raw_woba": stabilized.raw_woba,
                "sample_quality": stabilized.sample_quality,
            }

            if stabilized.shrunk_woba < LEAGUE_AVG_WOBA - 0.020:
                favorable.append(entry)
            elif stabilized.shrunk_woba > LEAGUE_AVG_WOBA + 0.020:
                unfavorable.append(entry)
            else:
                neutral.append(entry)

        favorable.sort(key=lambda x: x["shrunk_woba"])
        unfavorable.sort(key=lambda x: x["shrunk_woba"], reverse=True)

        return {
            "pitcher_id": pitcher_id,
            "favorable": favorable,
            "neutral": neutral,
            "unfavorable": unfavorable,
            "total_matchups": len(favorable) + len(neutral) + len(unfavorable),
        }

    # ── K-NN Similar Pitchers ──────────────────────────────────────

    def _get_pitcher_arsenal_profile(
        self, pitcher_id: int, season_year: int
    ) -> dict | None:
        """Build a normalized arsenal profile vector for a pitcher.

        Profile features: per-pitch-type usage%, avg_velocity, avg_spin.
        """
        stmt = (
            select(
                Pitch.pitch_type,
                func.count().label("cnt"),
                func.avg(Pitch.release_speed).label("avg_velo"),
                func.avg(Pitch.release_spin_rate).label("avg_spin"),
            )
            .where(Pitch.pitcher_id == pitcher_id)
            .where(Pitch.season_year == season_year)
            .where(Pitch.pitch_type.isnot(None))
            .group_by(Pitch.pitch_type)
        )
        rows = self.session.execute(stmt).all()
        if not rows:
            return None

        total = sum(r.cnt for r in rows)
        if total < KNN_MIN_PITCHES:
            return None

        profile = {}
        for row in rows:
            pt = row.pitch_type
            profile[f"{pt}_usage"] = row.cnt / total
            profile[f"{pt}_velo"] = (row.avg_velo or 90.0) / 100.0  # normalize
            profile[f"{pt}_spin"] = (row.avg_spin or 2200) / 3000.0  # normalize

        return profile

    def _profile_distance(self, p1: dict, p2: dict) -> float:
        """Euclidean distance between two pitcher profiles."""
        all_keys = set(p1.keys()) | set(p2.keys())
        dist_sq = 0.0
        for k in all_keys:
            v1 = p1.get(k, 0.0)
            v2 = p2.get(k, 0.0)
            dist_sq += (v1 - v2) ** 2
        return math.sqrt(dist_sq)

    def _knn_matchup_estimate(
        self,
        pitcher_id: int,
        batter_id: int,
        season_year: int,
        p_throws: str,
    ) -> float | None:
        """Estimate matchup wOBA using K similar pitchers' results vs same batter.

        Only considers pitchers who throw from the same side.
        """
        target_profile = self._get_pitcher_arsenal_profile(pitcher_id, season_year)
        if not target_profile:
            return None

        # Get all pitchers who faced this batter (same side)
        candidate_matchups = (
            self.session.query(PitcherBatterMatchup)
            .join(Player, Player.id == PitcherBatterMatchup.pitcher_id)
            .filter(
                PitcherBatterMatchup.batter_id == batter_id,
                PitcherBatterMatchup.season_year == season_year,
                PitcherBatterMatchup.pitcher_id != pitcher_id,
                PitcherBatterMatchup.pa >= 3,
                Player.throws == p_throws,
            )
            .all()
        )

        if not candidate_matchups:
            return None

        # Score each by profile similarity
        scored = []
        for cm in candidate_matchups:
            prof = self._get_pitcher_arsenal_profile(cm.pitcher_id, season_year)
            if not prof:
                continue
            dist = self._profile_distance(target_profile, prof)
            if cm.woba is not None:
                scored.append((dist, cm.woba, cm.pa))

        if len(scored) < 2:
            return None

        scored.sort(key=lambda x: x[0])
        top_k = scored[:KNN_K]

        # Weighted average: closer pitchers and more PAs get more weight
        total_weight = 0.0
        weighted_sum = 0.0
        for dist, woba, pa in top_k:
            w = pa / (1.0 + dist * 10.0)  # distance penalty
            weighted_sum += w * woba
            total_weight += w

        if total_weight == 0:
            return None

        return weighted_sum / total_weight
