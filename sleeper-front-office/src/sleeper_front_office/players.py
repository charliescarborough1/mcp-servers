from dataclasses import dataclass
from difflib import SequenceMatcher
import unicodedata

from .config import FrontOfficeError


def name_key(name: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFKD", name.casefold()) if char.isalnum())


@dataclass(frozen=True)
class Player:
    id: str
    data: dict

    @property
    def name(self) -> str:
        parts = (self.data.get("first_name"), self.data.get("last_name"))
        return self.data.get("full_name") or " ".join(part for part in parts if part) or f"Unknown player ({self.id})"

    @property
    def positions(self) -> list[str]:
        primary = self.data.get("position")
        return self.data.get("fantasy_positions") or ([primary] if primary else [])

    @property
    def injury(self) -> str | None:
        return self.data.get("injury_status")

    def label(self, *, include_injury: bool = True) -> str:
        position = "/".join(self.positions) or "position unavailable"
        team = self.data.get("team") or "no NFL team listed"
        suffix = f", {self.injury}" if include_injury and self.injury else ""
        return f"{self.name} ({position}, {team}{suffix})"


class Players:
    def __init__(self, raw: dict):
        self.raw = raw

    def get(self, player_id: str) -> Player:
        return Player(player_id, self.raw.get(player_id) or {})

    def search(self, name: str) -> list[Player]:
        query = name_key(name)
        if len(query) < 2:
            raise FrontOfficeError("Enter at least two letters or digits from a player's name.")

        scored = []
        for player_id, data in self.raw.items():
            if not isinstance(data, dict):
                continue
            player = Player(player_id, data)
            canonical = name_key(player.name)
            aliases = {canonical, data.get("search_full_name")}
            if query in aliases:
                score = 1.0
            elif query in {data.get("search_last_name"), data.get("search_first_name")}:
                score = 0.95
            elif query in canonical:
                score = 0.90
            elif len(query) >= 4:
                score = 0.89 * SequenceMatcher(None, query, canonical).ratio()
            else:
                continue
            if score >= 0.68:
                rank = (-score, not bool(data.get("active")), player.name.casefold(), player_id)
                scored.append((rank, player))

        if not scored:
            raise FrontOfficeError(f"No Sleeper players match {name!r}. Try a full name or a different spelling.")
        scored.sort(key=lambda entry: entry[0])
        best = -scored[0][0][0]
        threshold = 1.0 if best == 1.0 else best - 0.035
        return [player for rank, player in scored[:5] if -rank[0] >= threshold]
