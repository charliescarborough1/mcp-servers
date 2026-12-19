import unittest

from sleeper_front_office.config import FrontOfficeError
from sleeper_front_office.league import LeagueSettings, Roster, eligible


class LeagueSettingsTests(unittest.TestCase):
    def test_reads_observed_slots_in_order_and_keeps_full_scoring(self):
        source = {
            "name": " A dynasty league ",
            "season": "2026",
            "total_rosters": 11,
            "roster_positions": ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "FLEX", "SUPER_FLEX", "K", "BN", "BN"],
            "scoring_settings": {"rec": 1.0, "pass_int": -2, "fgm_60p": 6},
            "settings": {"num_teams": 12, "reserve_slots": 3, "taxi_slots": 4, "type": 2, "draft_rounds": 4},
        }
        settings = LeagueSettings.parse(source)
        self.assertEqual(settings.name, "A dynasty league")
        self.assertEqual(settings.team_count, 12)
        self.assertEqual(settings.season, "2026")
        self.assertEqual(settings.starting_slots, tuple(source["roster_positions"][:-2]))
        self.assertEqual((settings.bench_slots, settings.ir_slots, settings.taxi_slots), (2, 3, 4))
        self.assertEqual(settings.format_name, "dynasty")
        self.assertEqual(settings.scoring, source["scoring_settings"])
        self.assertEqual(settings.options["draft_rounds"], 4)

    def test_redraft_defaults_storage_slots_and_uses_api_scoring(self):
        settings = LeagueSettings.parse({
            "name": "Redraft", "season": "2026", "total_rosters": 10,
            "roster_positions": ["QB", "DEF", "BN"], "settings": {"type": 0},
            "scoring_settings": {"rec": 0.5, "pass_td": 6, "pass_int": -1},
        })
        self.assertEqual(settings.starting_slots, ("QB", "DEF"))
        self.assertEqual(settings.format_name, "redraft")
        self.assertEqual((settings.ir_slots, settings.taxi_slots), (0, 0))
        self.assertEqual(settings.scoring_summary(), "0.5 PPR, 6 per pass TD, -1 per pass INT")

    def test_rejects_incomplete_settings(self):
        with self.assertRaisesRegex(FrontOfficeError, "league settings"):
            LeagueSettings.parse({"name": "Incomplete", "roster_positions": ["QB"]})

    def test_lineup_keeps_empty_slot_and_separates_ir_taxi_from_bench(self):
        settings = LeagueSettings.parse({
            "name": "Example", "season": 2026, "total_rosters": 10,
            "roster_positions": ["QB", "FLEX", "K", "BN"],
            "settings": {"type": 2}, "scoring_settings": {"rec": 1},
        })
        roster = Roster({
            "starters": ["1", "0"], "players": ["1", "2", "3", "4"],
            "reserve": ["2"], "taxi": ["3"],
        })
        self.assertEqual(roster.lineup(settings), [("QB", "1"), ("FLEX", None), ("K", None)])
        self.assertEqual(roster.bench, ["4"])
        self.assertEqual(roster.placement("2"), "IR")
        self.assertEqual(roster.placement("3"), "taxi")


class EligibilityTests(unittest.TestCase):
    def test_every_starting_slot_in_configured_leagues(self):
        positions = {"QB", "RB", "WR", "TE", "K", "DEF"}
        slots = {position: {position} for position in positions}
        slots["FLEX"] = {"RB", "WR", "TE"}
        slots["SUPER_FLEX"] = {"QB", "RB", "WR", "TE"}
        for slot, allowed in slots.items():
            for position in positions:
                with self.subTest(slot=slot, position=position):
                    self.assertEqual(eligible(slot, [position]), position in allowed)

    def test_multiple_player_positions_and_non_starting_slots(self):
        self.assertTrue(eligible("FLEX", ["QB", "TE"]))
        self.assertTrue(eligible("TE", ["QB", "TE"]))
        self.assertFalse(eligible("SUPER_FLEX", []))
        for slot in ("BN", "IR", "TAXI"):
            with self.subTest(slot=slot):
                self.assertFalse(eligible(slot, [slot, "QB"]))
