from .api import SleeperAPI
from .config import Config, FrontOfficeError
from .league import League, LeagueSettings, Roster, eligible
from .players import Player, Players, name_key


BYE_NOTE = "Bye status is unavailable from Sleeper's documented public API."
UNAVAILABLE_INJURIES = {"out", "doubtful", "ir", "pup", "na", "sus", "cov"}


class FrontOffice:
    def __init__(self, config: Config, api: SleeperAPI):
        self.config = config
        self.api = api

    def _alias(self, name: str) -> str:
        alias = name.strip().casefold()
        if alias not in self.config.leagues:
            choices = ", ".join(self.config.leagues)
            raise FrontOfficeError(f"Unknown league {name!r}. Choose {choices}.")
        return alias

    def _user_id(self, *, force: bool = False) -> str:
        user = self.api.user(self.config.username, force=force)
        user_id = user.get("user_id")
        if not user_id:
            raise FrontOfficeError(f"Sleeper did not return a user ID for {self.config.username!r}.")
        return user_id

    def _league(self, alias: str, *, force: bool = False) -> League:
        league_id = self.config.leagues[alias]
        settings = LeagueSettings.parse(self.api.league(league_id, force=force))
        members = self.api.users(league_id, force=force)
        rosters = self.api.rosters(league_id, force=force)
        return League(alias, settings, {user["user_id"]: user for user in members}, [Roster(roster) for roster in rosters])

    def _my_roster(self, league: League, user_id: str) -> Roster:
        roster = league.mine(user_id)
        if roster is None:
            raise FrontOfficeError(f"No roster in {league.alias} is managed by {self.config.username!r}.")
        return roster

    @staticmethod
    def _current_week(league: League, state: dict) -> int | None:
        week = state.get("week")
        if league.settings.season != str(state.get("season")) or state.get("season_type") != "regular":
            return None
        return week if isinstance(week, int) and week > 0 else None

    def _opponent(self, league: League, me: Roster, state: dict) -> str:
        week = self._current_week(league, state)
        if week is None:
            return "current-week opponent unavailable for this league season"
        matchups = self.api.matchups(self.config.leagues[league.alias], week)
        matches = [match for match in matchups if match.get("roster_id") == me.id]
        matchup_ids = {match["matchup_id"] for match in matches if match.get("matchup_id") is not None}
        opponents = {
            match.get("roster_id") for match in matchups
            if match.get("matchup_id") in matchup_ids and match.get("roster_id") != me.id
        }
        names = [league.name(roster) for roster in league.rosters if roster.id in opponents]
        return f"W{week} vs {', '.join(names)}" if names else f"W{week} opponent unavailable in Sleeper"

    @staticmethod
    def _lineup_problems(league: League, roster: Roster, players: Players) -> list[str]:
        problems = []
        for slot, player_id in roster.lineup(league.settings):
            if player_id is None:
                problems.append(f"{slot} empty")
                continue
            player = players.get(player_id)
            if (player.injury or "").casefold() in UNAVAILABLE_INJURIES:
                problems.append(f"{slot} {player.label()}")
            elif player.positions and not eligible(slot, player.positions):
                problems.append(f"{slot} {player.label()} position mismatch")
        return problems

    def my_teams(self) -> str:
        state = self.api.state()
        user_id = self._user_id()
        players = Players(self.api.players())
        lines = [
            f"NFL {state.get('season', 'season unavailable')} · {state.get('season_type', 'phase unavailable')} "
            f"· week {state.get('week', 'unavailable')} · {self.config.username}",
        ]
        for alias in self.config.leagues:
            try:
                league = self._league(alias)
                me = self._my_roster(league, user_id)
            except FrontOfficeError as exc:
                lines.append(f"- {alias}: {exc}")
                continue
            record = "–".join(map(str, me.record)) if me.record is not None else "record unavailable"
            points = f"{me.points_for:.2f} PF" if me.points_for is not None else "PF unavailable"
            try:
                opponent = self._opponent(league, me, state)
            except FrontOfficeError as exc:
                opponent = f"opponent unavailable ({exc})"
            problems = self._lineup_problems(league, me, players)
            lineup = "; ".join(problems) if problems else "no empty, ineligible or unavailable starters flagged"
            lines.append(f"- {alias} · {league.name(me)} · {record} · rank {league.standing(me)} · {points} · {opponent}")
            lines.append(f"  Lineup: {lineup}.")
        lines.append(f"Ranks use win percentage, then points for. {BYE_NOTE}")
        return "\n".join(lines)

    def get_roster(self, league: str, team: str | None = None) -> str:
        view = self._league(self._alias(league))
        roster = self._my_roster(view, self._user_id()) if team is None else view.find_team(team)
        players = Players(self.api.players())
        settings = view.settings
        lines = [
            f"{view.alias} · {settings.name} · {settings.season} season · {view.name(roster)}",
            f"{settings.team_count}-team {settings.format_name} · {settings.scoring_summary()}",
            "Starters",
        ]
        for slot, player_id in roster.lineup(settings):
            player = players.get(player_id).label() if player_id is not None else "Empty"
            lines.append(f"- {slot}: {player}")
        for label, rostered, capacity in (
            ("Bench", roster.bench, settings.bench_slots),
            ("IR", roster.player_ids("reserve"), settings.ir_slots),
            ("Taxi", roster.player_ids("taxi"), settings.taxi_slots),
        ):
            listed = "; ".join(players.get(pid).label() for pid in rostered) or "Empty"
            lines.append(f"{label} ({len(rostered)}/{capacity}): {listed}")
        lines.append(BYE_NOTE)
        return "\n".join(lines)

    def _ownership_data(self) -> tuple[list[League], list[str]]:
        views, errors = [], []
        for alias in self.config.leagues:
            try:
                views.append(self._league(alias))
            except FrontOfficeError as exc:
                errors.append(f"{alias}: {exc}")
        return views, errors

    @staticmethod
    def _ownership(player: Player, views: list[League], user_id: str | None = None) -> str:
        columns = []
        for view in views:
            try:
                rosters = view.rosters
                if user_id is not None:
                    roster = view.mine(user_id)
                    if roster is None:
                        columns.append(f"{view.alias}: your roster unavailable")
                        continue
                    rosters = [roster]
                owners = []
                for roster in rosters:
                    if placement := roster.placement(player.id):
                        owners.append(f"{view.name(roster)} ({placement})")
                fallback = "not on your roster" if user_id is not None else "unrostered"
                columns.append(f"{view.alias}: {', '.join(owners) if owners else fallback}")
            except FrontOfficeError as exc:
                columns.append(f"{view.alias}: {exc}")
        return " · ".join(columns) or "Ownership unavailable"

    def player_lookup(self, name: str) -> str:
        return self._lookup(name, mine_only=False)

    def where_do_i_own(self, name: str) -> str:
        return self._lookup(name, mine_only=True)

    def _lookup(self, name: str, *, mine_only: bool) -> str:
        players = Players(self.api.players()).search(name)
        user_id = self._user_id() if mine_only else None
        views, errors = self._ownership_data()
        lines = []
        if len(players) > 1:
            lines.append(f"Possible matches for {name!r}:")
        elif name_key(players[0].name) != name_key(name):
            lines.append(f"Closest match for {name!r}:")
        for player in players:
            label = player.label(include_injury=False)
            if not mine_only:
                data = player.data
                age, experience = data.get("age"), data.get("years_exp")
                age_text = age if age is not None else "unavailable"
                experience_text = f"{experience} years" if experience is not None else "unavailable"
                label += f" · age {age_text} · experience {experience_text} · injury {player.injury or 'none listed'}"
            lines.append(label)
            lines.append(self._ownership(player, views, user_id))
        lines.extend(errors)
        return "\n".join(lines)

    def refresh(self, league: str | None = None) -> str:
        aliases = [self._alias(league)] if league is not None else list(self.config.leagues)
        state = self.api.state(force=True)
        self._user_id(force=True)
        lines = [f"Refreshed NFL state and Sleeper profile for {self.config.username}."]
        for alias in aliases:
            try:
                view = self._league(alias, force=True)
                week = self._current_week(view, state)
                if week is not None:
                    self.api.matchups(self.config.leagues[alias], week, force=True)
                matchups = f" and week {week} matchups" if week is not None else ""
                lines.append(f"- {alias}: refreshed settings, users, rosters{matchups}.")
            except FrontOfficeError as exc:
                lines.append(f"- {alias}: refresh incomplete. {exc}")
        try:
            self.api.players()
            lines.append("Player directory is available under Sleeper's 24-hour cache policy.")
        except FrontOfficeError as exc:
            lines.append(f"Player directory: {exc}")
        return "\n".join(lines)
