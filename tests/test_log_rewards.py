import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from touken.log_rewards import log_rewards
from touken.telemetry import TelemetryStore


class LogRewardsTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = TelemetryStore(Path(temp.name) / "test.db")
        self.addCleanup(self.store.close)
        env = patch.dict("os.environ", MAAMARU_RUN_ID="a", MAAMARU_SCRIPT="workflow")
        env.start()
        self.addCleanup(env.stop)

    def test_confirmed_changes_and_round_deltas_only(self):
        record = self.store.record_event
        for delta in [800, -700]:
            record("resource.change", dict(attribution="confirmed", resource="木炭", delta=delta))
        record("resource.change", dict(attribution="unknown", resource="木炭", delta=555))
        record("hanafuda.run_completed", dict(tama=345, tama_total=5555))
        record("hanafuda.run_completed", dict(tama_total=6000))
        record("sortie.experience", dict(effective=500))
        with patch.dict("os.environ", MAAMARU_RUN_ID="b"):
            record("hanafuda.run_completed", dict(tama=200))
        result = log_rewards(self.store, ["a", "a", ""])
        self.assertEqual(list(result), ["a"])
        self.assertEqual({i["label"]: i["amount"] for i in result["a"]},
                         {"木炭": 100, "玉": 345, "有效经验": 500})

    def test_jp_raid_only_adds_confirmed_gains(self):
        for data in (dict(shells=240, shells_total=480), dict(shells=248, shells_total=728),
                     dict(shells_total=728)):
            self.store.record_event("raid.round_completed", data)
        self.assertEqual(log_rewards(self.store, ["a"]), {})
        items = log_rewards(self.store, ["a"], server="jp")["a"]
        self.assertEqual([(i["label"], i["amount"]) for i in items], [("御岁魂", 488)])

    def test_jp_raid_experience_and_first_get_without_counting_observations(self):
        event = dict(first_get=["明石国行"], training=dict(status="confirmed", effective=3600,
                     newly_seen=[{"name": "五虎退"}]))
        self.store.record_event("raid.round_completed", event)
        self.store.record_event("raid.round_completed", event)
        self.store.record_event("raid.round_interrupted", event)
        self.store.record_event("raid.round_completed", {"training": {"status": "unmatched", "effective": 7}})
        self.assertEqual(log_rewards(self.store, ["a"]), {})
        items = log_rewards(self.store, ["a"], server="jp")["a"]
        self.assertEqual([(i["label"], i["amount"]) for i in items],
                         [("有效经验", 7200), ("图鉴 +1 · 明石国行", 1)])

    def test_forge_is_not_a_drop(self):
        record = self.store.record_event
        record("forge.collected", dict(name="甲"))
        for source in ["forge", "inbox", "battle.drop", "sortie.drop"]:
            record("sword.obtained", dict(name="甲", source=source, sword_id=49))
        items = log_rewards(self.store, ["a"])["a"]
        self.assertEqual([(i["label"], i["portrait"], i["amount"]) for i in items],
                         [("出炉 甲", None, 1), ("掉落 甲", 49, 2)])
