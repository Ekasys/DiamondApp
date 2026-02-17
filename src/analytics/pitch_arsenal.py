"""Pitch arsenal analysis per pitcher.

Breaks down a pitcher's repertoire by pitch type with velocity, spin,
movement, usage, and effectiveness metrics.
"""

from sqlalchemy import Float, Integer, case, cast, func, select
from sqlalchemy.orm import Session

from src.db.models.pitch import Pitch


class PitchArsenalAnalyzer:
    """Analyze a pitcher's pitch arsenal from Statcast data."""

    def __init__(self, session: Session):
        self.session = session

    def get_pitcher_arsenal(
        self, pitcher_id: int, season_year: int
    ) -> list[dict]:
        """Get per-pitch-type breakdown for a pitcher in a season.

        Returns list of dicts sorted by usage% desc, each containing:
        - pitch_type, pitch_count, usage_pct
        - avg_velocity, max_velocity
        - avg_spin_rate
        - avg_pfx_x, avg_pfx_z (horizontal/vertical movement)
        - whiff_pct (swinging strikes / total swings)
        - xwoba_against (expected wOBA on contact)
        """
        total_pitches_subq = (
            select(func.count().label("total"))
            .where(Pitch.pitcher_id == pitcher_id)
            .where(Pitch.season_year == season_year)
            .where(Pitch.pitch_type.isnot(None))
            .scalar_subquery()
        )

        # Whiff: swinging strike descriptions
        swinging_strike_descs = (
            "swinging_strike",
            "swinging_strike_blocked",
            "foul_tip",
        )
        swing_descs = swinging_strike_descs + (
            "foul",
            "foul_bunt",
            "hit_into_play",
            "hit_into_play_no_out",
            "hit_into_play_score",
        )

        stmt = (
            select(
                Pitch.pitch_type,
                func.count().label("pitch_count"),
                (
                    cast(func.count(), Float) / cast(total_pitches_subq, Float) * 100
                ).label("usage_pct"),
                func.avg(Pitch.release_speed).label("avg_velocity"),
                func.max(Pitch.release_speed).label("max_velocity"),
                func.avg(Pitch.release_spin_rate).label("avg_spin_rate"),
                func.avg(Pitch.pfx_x).label("avg_pfx_x"),
                func.avg(Pitch.pfx_z).label("avg_pfx_z"),
                # Whiff%
                func.sum(
                    case(
                        (Pitch.description.in_(swinging_strike_descs), 1),
                        else_=0,
                    )
                ).label("whiffs"),
                func.sum(
                    case(
                        (Pitch.description.in_(swing_descs), 1),
                        else_=0,
                    )
                ).label("swings"),
                # xwOBA against (on contact events only)
                func.avg(
                    case(
                        (
                            Pitch.estimated_woba.isnot(None),
                            Pitch.estimated_woba,
                        )
                    )
                ).label("xwoba_against"),
            )
            .where(Pitch.pitcher_id == pitcher_id)
            .where(Pitch.season_year == season_year)
            .where(Pitch.pitch_type.isnot(None))
            .group_by(Pitch.pitch_type)
            .order_by(func.count().desc())
        )

        rows = self.session.execute(stmt).all()

        results = []
        for row in rows:
            whiff_pct = (
                round(row.whiffs / row.swings * 100, 1)
                if row.swings and row.swings > 0
                else None
            )
            results.append(
                {
                    "pitch_type": row.pitch_type,
                    "pitch_type_name": PITCH_TYPE_NAMES.get(
                        row.pitch_type, row.pitch_type
                    ),
                    "pitch_count": row.pitch_count,
                    "usage_pct": round(row.usage_pct, 1) if row.usage_pct else 0,
                    "avg_velocity": (
                        round(row.avg_velocity, 1) if row.avg_velocity else None
                    ),
                    "max_velocity": (
                        round(row.max_velocity, 1) if row.max_velocity else None
                    ),
                    "avg_spin_rate": (
                        round(row.avg_spin_rate) if row.avg_spin_rate else None
                    ),
                    "avg_pfx_x": (
                        round(row.avg_pfx_x, 1) if row.avg_pfx_x else None
                    ),
                    "avg_pfx_z": (
                        round(row.avg_pfx_z, 1) if row.avg_pfx_z else None
                    ),
                    "whiff_pct": whiff_pct,
                    "xwoba_against": (
                        round(row.xwoba_against, 3) if row.xwoba_against else None
                    ),
                }
            )

        return results

    def get_arsenal_leaderboard(
        self,
        season_year: int,
        pitch_type: str,
        sort_by: str = "whiff_pct",
        min_pitches: int = 100,
        limit: int = 25,
    ) -> list[dict]:
        """Get leaderboard for a specific pitch type across all pitchers.

        Useful for finding the best slider, best changeup, etc.
        """
        swinging_strike_descs = (
            "swinging_strike",
            "swinging_strike_blocked",
            "foul_tip",
        )
        swing_descs = swinging_strike_descs + (
            "foul",
            "foul_bunt",
            "hit_into_play",
            "hit_into_play_no_out",
            "hit_into_play_score",
        )

        stmt = (
            select(
                Pitch.pitcher_id.label("player_id"),
                func.count().label("pitch_count"),
                func.avg(Pitch.release_speed).label("avg_velocity"),
                func.avg(Pitch.release_spin_rate).label("avg_spin_rate"),
                func.sum(
                    case(
                        (Pitch.description.in_(swinging_strike_descs), 1),
                        else_=0,
                    )
                ).label("whiffs"),
                func.sum(
                    case(
                        (Pitch.description.in_(swing_descs), 1),
                        else_=0,
                    )
                ).label("swings"),
                func.avg(
                    case(
                        (
                            Pitch.estimated_woba.isnot(None),
                            Pitch.estimated_woba,
                        )
                    )
                ).label("xwoba_against"),
            )
            .where(Pitch.season_year == season_year)
            .where(Pitch.pitch_type == pitch_type)
            .group_by(Pitch.pitcher_id)
            .having(func.count() >= min_pitches)
        )

        rows = self.session.execute(stmt).all()

        results = []
        for row in rows:
            whiff_pct = (
                round(row.whiffs / row.swings * 100, 1)
                if row.swings and row.swings > 0
                else None
            )
            results.append(
                {
                    "player_id": row.player_id,
                    "pitch_count": row.pitch_count,
                    "avg_velocity": (
                        round(row.avg_velocity, 1) if row.avg_velocity else None
                    ),
                    "avg_spin_rate": (
                        round(row.avg_spin_rate) if row.avg_spin_rate else None
                    ),
                    "whiff_pct": whiff_pct,
                    "xwoba_against": (
                        round(row.xwoba_against, 3) if row.xwoba_against else None
                    ),
                }
            )

        # Sort by requested metric
        sort_key = sort_by
        if sort_by == "whiff_pct":
            results.sort(key=lambda x: x.get("whiff_pct") or 0, reverse=True)
        elif sort_by == "xwoba_against":
            results.sort(key=lambda x: x.get("xwoba_against") or 1.0)
        elif sort_by == "avg_velocity":
            results.sort(
                key=lambda x: x.get("avg_velocity") or 0, reverse=True
            )

        return results[:limit]


# Statcast pitch type abbreviation -> display name
PITCH_TYPE_NAMES = {
    "FF": "4-Seam Fastball",
    "SI": "Sinker",
    "FC": "Cutter",
    "SL": "Slider",
    "ST": "Sweeper",
    "SV": "Slurve",
    "CU": "Curveball",
    "KC": "Knuckle Curve",
    "CH": "Changeup",
    "FS": "Splitter",
    "KN": "Knuckleball",
    "EP": "Eephus",
    "CS": "Slow Curve",
    "SC": "Screwball",
    "FA": "Fastball",
    "PO": "Pitchout",
    "IN": "Intentional Ball",
    "AB": "Auto Ball",
}
