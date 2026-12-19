from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from itertools import chain, repeat
from typing import Any

from .config import FrontOfficeError


FLEX_POSITIONS = {
    "FLEX": frozenset({"RB", "WR", "TE"}),
    "SUPER_FLEX": frozenset({"QB", "RB", "WR", "TE"}),
}
NON_STARTING_SLOTS = {"BN", "IR", "TAXI"}
EMPTY_PLAYERS = {None, 0, "0", ""}


@dataclass(frozen=True)
class LeagueSettings:
    name: str
    season: str
    team_count: int
    slots: tuple[str, ...]
    ir_slots: int
    taxi_slots: int
    scoring: dict[str, float]
    options: dict[str, Any]

    @classmethod
    def parse(cls, league: dict) -> "LeagueSettings":
        options = league.get("settings")
        positions = league.get("roster_positions")
        scoring = league.get("scoring_settings")
        if (
            not isinstance(options, dict)
            or not isinstance(scoring, dict)
            or not isinstance(positions, list)
            or not positions
            or any(not isinstance(slot, str) or not slot.strip() for slot in positions)
        ):
            raise FrontOfficeError("Sleeper did not provide valid league settings, scoring or roster slots.")
        slots = tuple(slot.strip().upper() for slot in positions)
        try:
            return cls(
                name=league["name"].strip(),
                season=str(league["season"]),
                team_count=int(options.get("num_teams") or league["total_rosters"]),
                slots=slots,
                ir_slots=int(options.get("reserve_slots", slots.count("IR"))),
                taxi_slots=int(options.get("taxi_slots", slots.count("TAXI"))),
                scoring=scoring,
                options=options,
            )
        except (KeyError, AttributeError, TypeError, ValueError) as exc:
            raise FrontOfficeError("Sleeper returned incomplete league settings.") from exc

    @property
    def starting_slots(self) -> tuple[str, ...]:
        return tuple(slot for slot in self.slots if slot not in NON_STARTING_SLOTS)

    @property
    def bench_slots(self) -> int:
        return self.slots.count("BN")

    @property
    def format_name(self) -> str:
        return {0: "redraft", 1: "keeper", 2: "dynasty"}.get(self.options.get("type"), "format unavailable")

    def scoring_summary(self) -> str:
        terms = []
        for key, label in (
            ("rec", "PPR"),
            ("bonus_rec_rb", "extra points per RB catch"),
            ("bonus_rec_wr", "extra points per WR catch"),
            ("bonus_rec_te", "extra points per TE catch"),
            ("pass_td", "per pass TD"),
            ("pass_int", "per pass INT"),
        ):
            value = self.scoring.get(key)
            if value is not None and (not key.startswith("bonus_") or value):
                terms.append(f"{value:g} {label}")
        return ", ".join(terms) or "scoring summary unavailable"


def eligible(slot: str, positions: list[str] | tuple[str, ...]) -> bool:
    slot = slot.upper()
    if slot in NON_STARTING_SLOTS:
        return False
    allowed = FLEX_POSITIONS.get(slot, (slot,))
    return any(position.upper() in allowed for position in positions)


@dataclass(frozen=True)
class Roster:
    data: dict

    @property
    def id(self) -> int:
        return self.data["roster_id"]

    @property
    def owner(self) -> str | None:
        return self.data.get("owner_id")

    @property
    def managers(self) -> tuple[str, ...]:
        return tuple(user for user in (self.owner, *(self.data.get("co_owners") or [])) if user)

    def player_ids(self, field: str) -> list[str]:
        return list(dict.fromkeys(str(pid) for pid in self.data.get(field) or [] if pid not in EMPTY_PLAYERS))

    def lineup(self, settings: LeagueSettings) -> list[tuple[str, str | None]]:
        starters = self.data.get("starters") or []
        return [
            (slot, None if player_id in EMPTY_PLAYERS else str(player_id))
            for slot, player_id in zip(settings.starting_slots, chain(starters, repeat(None)))
        ]

    @property
    def bench(self) -> list[str]:
        elsewhere = set(self.player_ids("starters") + self.player_ids("reserve") + self.player_ids("taxi"))
        return [player_id for player_id in self.player_ids("players") if player_id not in elsewhere]

    def placement(self, player_id: str) -> str | None:
        for field, label in (("starters", "starter"), ("reserve", "IR"), ("taxi", "taxi"), ("players", "bench")):
            if player_id in self.player_ids(field):
                return label
        return None

    @property
    def record(self) -> tuple[int, int, int] | None:
        stats = self.data.get("settings") or {}
        wins, losses = stats.get("wins"), stats.get("losses")
        if wins is None or losses is None:
            return None
        return int(wins), int(losses), int(stats.get("ties") or 0)

    @property
    def points_for(self) -> Decimal | None:
        stats = self.data.get("settings") or {}
        whole = stats.get("fpts")
        if whole is None:
            return None
        return Decimal(str(whole)) + Decimal(int(stats.get("fpts_decimal") or 0)) / 100

    def standing_key(self) -> tuple[Fraction, Decimal] | None:
        record, points = self.record, self.points_for
        if record is None or points is None:
            return None
        wins, _, ties = record
        games = sum(record)
        return Fraction(2 * wins + ties, 2 * games) if games else Fraction(0), points


@dataclass
class League:
    alias: str
    settings: LeagueSettings
    users: dict[str, dict]
    rosters: list[Roster]

    def name(self, roster: Roster) -> str:
        manager = self.users.get(roster.owner or "", {})
        return (
            (manager.get("metadata") or {}).get("team_name")
            or manager.get("display_name")
            or manager.get("username")
            or f"Roster {roster.id}"
        )

    def mine(self, user_id: str) -> Roster | None:
        owned = [roster for roster in self.rosters if user_id == roster.owner]
        if len(owned) == 1:
            return owned[0]
        managed = [roster for roster in self.rosters if user_id in roster.managers]
        if len(managed) > 1:
            raise FrontOfficeError(f"Your account manages multiple rosters in {self.alias}. Specify a team.")
        return next(iter(managed), None)

    def find_team(self, team: str) -> Roster:
        query = team.strip().casefold()
        if not query:
            raise FrontOfficeError("Enter a team name, manager display name, or roster number.")
        if query.isdecimal():
            for roster in self.rosters:
                if roster.id == int(query):
                    return roster

        options = []
        for roster in self.rosters:
            names = [self.name(roster)]
            for user_id in roster.managers:
                manager = self.users.get(user_id, {})
                names.extend((manager.get("display_name"), manager.get("username")))
            options.append((roster, {name.casefold() for name in names if name}))
        matches = [roster for roster, names in options if query in names]
        if not matches:
            matches = [roster for roster, names in options if any(query in name for name in names)]
        if len(matches) == 1:
            return matches[0]
        if matches:
            choices = ", ".join(f"{self.name(roster)} ({roster.id})" for roster in matches)
            raise FrontOfficeError(f"More than one team matches {team!r} in {self.alias}: {choices}.")
        choices = ", ".join(self.name(roster) for roster in self.rosters)
        raise FrontOfficeError(f"No team matches {team!r} in {self.alias}. Teams: {choices or 'none reported'}.")

    def standing(self, roster: Roster) -> str:
        key = roster.standing_key()
        keys = [other.standing_key() for other in self.rosters]
        if key is None or any(other is None for other in keys):
            return "unavailable"
        place = 1 + sum(other > key for other in keys if other is not None)
        tied = " (tie)" if keys.count(key) > 1 else ""
        return f"{place}/{len(keys)}{tied}"
