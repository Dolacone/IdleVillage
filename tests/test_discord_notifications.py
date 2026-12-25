"""
test_discord_notifications.py — Tests for settlement event emission and notification formatting.
"""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import disnake
from support import ALL_TEST_ENV, DatabaseTestCase
from database.schema import get_connection


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class TestSettlementEventEmission(DatabaseTestCase):
    """Tests that settlement functions return correct event lists."""

    TEST_USER = "user_notify_1"

    async def _setup_player(
        self, action="gathering", action_target=None, completion_time=None, last_update_time=None
    ):
        now = _now()
        if completion_time is None:
            completion_time = now - timedelta(minutes=1)
        if last_update_time is None:
            last_update_time = now - timedelta(minutes=31)

        ap_full_time = now - timedelta(minutes=1)
        async with get_connection() as db:
            await db.execute(
                """INSERT OR REPLACE INTO players
                   (user_id, action, action_target, completion_time, last_update_time,
                    ap_full_time, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    self.TEST_USER,
                    action,
                    action_target,
                    completion_time.isoformat(),
                    last_update_time.isoformat(),
                    ap_full_time.isoformat(),
                    now.isoformat(),
                    now.isoformat(),
                ),
            )
            await db.commit()

    async def test_settle_complete_cycles_returns_list(self):
        """settle_complete_cycles always returns a list."""
        from core.settlement import settle_complete_cycles
        await self._setup_player()
        result = await settle_complete_cycles(self.TEST_USER, _now())
        self.assertIsInstance(result, list)

    async def test_settle_complete_cycles_no_action_returns_empty(self):
        """settle_complete_cycles with no action returns empty list."""
        from core.settlement import settle_complete_cycles
        now = _now()
        async with get_connection() as db:
            await db.execute(
                """INSERT OR REPLACE INTO players
                   (user_id, action, ap_full_time, created_at, updated_at)
                   VALUES (?, NULL, ?, ?, ?)""",
                (self.TEST_USER, now.isoformat(), now.isoformat(), now.isoformat()),
            )
            await db.commit()
        result = await settle_complete_cycles(self.TEST_USER, now)
        self.assertEqual(result, [])

    async def test_settle_burst_returns_tuple(self):
        """settle_burst returns (bool, list) tuple."""
        from core.settlement import settle_burst
        await self._setup_player()
        result = await settle_burst(self.TEST_USER, _now())
        self.assertIsInstance(result, tuple)
        self.assertEqual(len(result), 2)
        success, events = result
        self.assertIsInstance(success, bool)
        self.assertIsInstance(events, list)

    async def test_settle_burst_no_ap_returns_false_empty(self):
        """settle_burst with 0 AP returns (False, [])."""
        from core.settlement import settle_burst
        ap_cap = int(ALL_TEST_ENV["AP_CAP"])
        recovery_mins = int(ALL_TEST_ENV["AP_RECOVERY_MINUTES"])
        now = _now()
        # ap_full_time far enough in the future to have 0 current AP
        ap_full_time = now + timedelta(minutes=(ap_cap + 1) * recovery_mins)
        async with get_connection() as db:
            await db.execute(
                """INSERT OR REPLACE INTO players
                   (user_id, action, completion_time, last_update_time,
                    ap_full_time, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (
                    self.TEST_USER,
                    "gathering",
                    (now + timedelta(minutes=30)).isoformat(),
                    (now - timedelta(minutes=1)).isoformat(),
                    ap_full_time.isoformat(),
                    now.isoformat(),
                    now.isoformat(),
                ),
            )
            await db.commit()
        success, events = await settle_burst(self.TEST_USER, now)
        self.assertFalse(success)
        self.assertEqual(events, [])

    async def test_settle_burst_with_ap_returns_true_list(self):
        """settle_burst with AP returns (True, list[dict])."""
        from core.settlement import settle_burst
        await self._setup_player()
        success, events = await settle_burst(self.TEST_USER, _now())
        self.assertTrue(success)
        self.assertIsInstance(events, list)

    async def test_normal_stage_clear_emits_no_stage_clear_events(self):
        """Clearing a non-upgrade stage emits neither stage_clear nor upgrade_stage_clear."""
        from core.settlement import settle_complete_cycles

        base = int(ALL_TEST_ENV["BASE_OUTPUT"])
        async with get_connection() as db:
            await db.execute(
                """UPDATE stage_state SET stages_cleared=1,
                   current_stage_type='gathering',
                   current_stage_progress=0, current_stage_target=?,
                   stage_started_at=? WHERE id=1""",
                (base, _now().isoformat()),
            )
            await db.commit()

        await self._setup_player(action="gathering")
        events = await settle_complete_cycles(self.TEST_USER, _now())
        async with get_connection() as db:
            async with db.execute("SELECT stages_cleared FROM stage_state WHERE id=1") as cur:
                cleared = (await cur.fetchone())[0]
        self.assertEqual(cleared, 2)
        types = [e["type"] for e in events]
        self.assertNotIn("stage_clear", types)
        self.assertNotIn("upgrade_stage_clear", types)

    async def test_upgrade_stage_clear_emits_only_upgrade_event(self):
        """Clearing the upgrade stage emits upgrade_stage_clear with next-stage fields and no stage_clear."""
        from core.settlement import settle_complete_cycles

        base = int(ALL_TEST_ENV["BASE_OUTPUT"])
        async with get_connection() as db:
            await db.execute(
                """UPDATE stage_state SET stages_cleared=4,
                   current_stage_type='gathering',
                   current_stage_progress=0, current_stage_target=?,
                   stage_started_at=? WHERE id=1""",
                (base, _now().isoformat()),
            )
            await db.commit()

        await self._setup_player(action="gathering")
        events = await settle_complete_cycles(self.TEST_USER, _now())
        types = [e["type"] for e in events]
        self.assertNotIn("stage_clear", types)
        self.assertEqual(types.count("upgrade_stage_clear"), 1)
        ev = next(e for e in events if e["type"] == "upgrade_stage_clear")
        self.assertIn("next_stage_type", ev)
        self.assertIn("next_target", ev)

    async def test_upgrade_stage_clear_event_at_5th_stage(self):
        """upgrade_stage_clear event is emitted when stages_cleared becomes a multiple of 5."""
        from core.settlement import settle_complete_cycles

        base = int(ALL_TEST_ENV["BASE_OUTPUT"])
        async with get_connection() as db:
            # Set stages_cleared to 4 — next clear makes it 5 (upgrade stage)
            await db.execute(
                """UPDATE stage_state SET stages_cleared=4,
                   current_stage_type='gathering',
                   current_stage_progress=0, current_stage_target=?,
                   stage_started_at=? WHERE id=1""",
                (base, _now().isoformat()),
            )
            await db.commit()

        await self._setup_player(action="gathering")
        events = await settle_complete_cycles(self.TEST_USER, _now())
        types = [e["type"] for e in events]
        self.assertIn("upgrade_stage_clear", types)

    async def test_upgrade_stage_clear_has_cap_fields(self):
        """upgrade_stage_clear event includes old_cap and new_cap."""
        from core.settlement import settle_complete_cycles

        base = int(ALL_TEST_ENV["BASE_OUTPUT"])
        async with get_connection() as db:
            await db.execute(
                """UPDATE stage_state SET stages_cleared=4,
                   current_stage_type='gathering',
                   current_stage_progress=0, current_stage_target=?,
                   stage_started_at=? WHERE id=1""",
                (base, _now().isoformat()),
            )
            await db.commit()

        await self._setup_player(action="gathering")
        events = await settle_complete_cycles(self.TEST_USER, _now())
        ev = next(e for e in events if e["type"] == "upgrade_stage_clear")
        self.assertEqual(ev["old_cap"], 1)
        self.assertEqual(ev["new_cap"], 2)
        self.assertEqual(ev["round"], 1)

    async def _building_level(self, building_type):
        async with get_connection() as db:
            async with db.execute(
                "SELECT level FROM buildings WHERE building_type=?", (building_type,)
            ) as cur:
                return (await cur.fetchone())[0]

    async def _assert_building_cycle_levels_up_silently(self, action, action_target, building_type):
        from core.settlement import settle_complete_cycles

        xp_per = int(ALL_TEST_ENV["BUILDING_XP_PER_LEVEL"])
        async with get_connection() as db:
            await db.execute(
                "UPDATE buildings SET level=0, xp_progress=? WHERE building_type=?",
                (xp_per - 1, building_type),
            )
            await db.commit()

        await self._setup_player(action=action, action_target=action_target)
        events = await settle_complete_cycles(self.TEST_USER, _now())
        self.assertNotIn("building_upgrade", [e["type"] for e in events])
        self.assertEqual(await self._building_level(building_type), 1)

    async def test_building_cycle_level_up_emits_no_building_upgrade(self):
        await self._assert_building_cycle_levels_up_silently(
            "building", "gathering_field", "gathering_field"
        )

    async def test_research_cycle_level_up_emits_no_building_upgrade(self):
        await self._assert_building_cycle_levels_up_silently(
            "research", None, "research_lab"
        )

    async def test_upgrade_stage_clear_levels_up_buildings_without_building_upgrade(self):
        """Raising the level cap on an upgrade-stage clear still levels buildings, with no building_upgrade event."""
        from core.settlement import settle_complete_cycles

        base = int(ALL_TEST_ENV["BASE_OUTPUT"])
        xp_per = int(ALL_TEST_ENV["BUILDING_XP_PER_LEVEL"])
        async with get_connection() as db:
            await db.execute(
                """UPDATE stage_state SET stages_cleared=4,
                   current_stage_type='gathering',
                   current_stage_progress=0, current_stage_target=?,
                   stage_started_at=? WHERE id=1""",
                (base, _now().isoformat()),
            )
            await db.execute(
                "UPDATE buildings SET level=1, xp_progress=? WHERE building_type='gathering_field'",
                (2 * xp_per,),
            )
            await db.commit()

        await self._setup_player(action="gathering")
        events = await settle_complete_cycles(self.TEST_USER, _now())
        types = [e["type"] for e in events]
        self.assertIn("upgrade_stage_clear", types)
        self.assertNotIn("building_upgrade", types)
        self.assertEqual(await self._building_level("gathering_field"), 2)

    async def test_overtime_event_emitted_when_stage_overdue(self):
        """overtime event is emitted when stage is overdue and overtime_notified is 0."""
        from core.settlement import settle_complete_cycles

        base = int(ALL_TEST_ENV["BASE_OUTPUT"])
        overtime_secs = int(ALL_TEST_ENV["STAGE_OVERTIME_SECONDS"])
        now = _now()
        # Set stage started far in the past (overtime threshold exceeded)
        started_at = now - timedelta(seconds=overtime_secs + 1000)
        # Set target high so cycle does NOT clear the stage
        async with get_connection() as db:
            await db.execute(
                """UPDATE stage_state SET current_stage_type='gathering',
                   current_stage_progress=0, current_stage_target=999999,
                   stage_started_at=?, overtime_notified=0 WHERE id=1""",
                (started_at.isoformat(),),
            )
            await db.commit()

        await self._setup_player(action="gathering")
        events = await settle_complete_cycles(self.TEST_USER, now)
        types = [e["type"] for e in events]
        self.assertIn("overtime", types)

    async def test_overtime_event_not_emitted_when_already_notified(self):
        """overtime event is NOT emitted when overtime_notified is already 1."""
        from core.settlement import settle_complete_cycles

        overtime_secs = int(ALL_TEST_ENV["STAGE_OVERTIME_SECONDS"])
        now = _now()
        started_at = now - timedelta(seconds=overtime_secs + 1000)
        async with get_connection() as db:
            await db.execute(
                """UPDATE stage_state SET current_stage_type='gathering',
                   current_stage_progress=0, current_stage_target=999999,
                   stage_started_at=?, overtime_notified=1 WHERE id=1""",
                (started_at.isoformat(),),
            )
            await db.commit()

        await self._setup_player(action="gathering")
        events = await settle_complete_cycles(self.TEST_USER, now)
        types = [e["type"] for e in events]
        self.assertNotIn("overtime", types)

    async def test_no_events_when_stage_not_cleared_and_no_overtime(self):
        """No events emitted for a normal cycle that doesn't clear a stage or exceed overtime."""
        from core.settlement import settle_complete_cycles

        now = _now()
        async with get_connection() as db:
            # Very high target so stage won't clear
            await db.execute(
                """UPDATE stage_state SET current_stage_type='gathering',
                   current_stage_progress=0, current_stage_target=999999,
                   stage_started_at=?, overtime_notified=0 WHERE id=1""",
                (now.isoformat(),),  # just started — not overtime
            )
            await db.commit()

        await self._setup_player(action="gathering")
        events = await settle_complete_cycles(self.TEST_USER, now)
        self.assertEqual(events, [])


class TestNotificationFormatting(unittest.TestCase):
    """Tests for _format_event message template formatting."""

    def setUp(self):
        # Ensure env vars are set for config helpers
        for k, v in ALL_TEST_ENV.items():
            os.environ.setdefault(k, str(v))

    def test_format_upgrade_stage_clear(self):
        from core.notification import _format_event
        ev = {
            "type": "upgrade_stage_clear",
            "round": 2,
            "old_cap": 2,
            "new_cap": 3,
            "next_stage_type": "gathering",
            "next_target": 500,
        }
        text = _format_event(ev)
        self.assertIn("2", text)
        self.assertIn("Lv2", text)
        self.assertIn("Lv3", text)

    def test_format_overtime(self):
        from core.notification import _format_event
        ev = {
            "type": "overtime",
            "stages_cleared": 4,
            "progress": 100,
            "target": 500,
        }
        text = _format_event(ev)
        self.assertIn("100", text)
        self.assertIn("500", text)

    def test_format_gear_success(self):
        from core.notification import _format_event
        ev = {
            "type": "gear_success",
            "user_display_name": "Alice",
            "gear_type": "gathering",
            "current_level": 1,
            "target_level": 2,
            "failure_count": 3,
        }
        text = _format_event(ev)
        self.assertIn("Alice", text)
        self.assertIn("標準升級成功 :tada:", text)
        self.assertIn("Lv1 -> Lv2", text)
        self.assertIn("總失敗次數：3", text)

    def test_format_gear_fail(self):
        from core.notification import _format_event
        ev = {
            "type": "gear_fail",
            "user_display_name": "Bob",
            "gear_type": "combat",
            "current_level": 1,
            "target_level": 2,
            "failure_count": 3,
        }
        text = _format_event(ev)
        self.assertIn("Bob", text)
        self.assertIn("標準升級失敗 :boom:", text)
        self.assertIn("Lv1 -> Lv2", text)
        self.assertIn("總失敗次數：3", text)

    def test_format_trial_start(self):
        from core.notification import _format_event
        ev = {
            "type": "trial_start",
            "resource_type": "wood",
            "target": 150000,
            "reward_pool": 1500,
            "deadline_unix": 1234567890,
        }
        text = _format_event(ev)
        self.assertNotIn("<@", text)
        self.assertIn("花費 150,000 個 🪵木頭", text)
        self.assertIn("目標：全服玩家共同累積 150,000 點行動產出", text)
        self.assertIn("<t:1234567890:R>", text)
        self.assertEqual(
            text.split("\n")[-1],
            "達成後共 1,500 個 🌟萬能素材：25% 由參與者平均分配，75% 依貢獻度分配",
        )

    def test_format_trial_messages_read_equal_share_percent_at_call_time(self):
        from core.notification import _format_event
        start = {
            "type": "trial_start",
            "resource_type": "wood",
            "target": 150000,
            "reward_pool": 1500,
            "deadline_unix": 1234567890,
        }
        success = {
            "type": "trial_success",
            "target": 5000,
            "total_awarded": 50,
            "participants": [{"user_id": "111", "contribution": 3000, "reward": 25}],
        }
        with patch("managers.trial_manager.TRIAL_REWARD_EQUAL_SHARE_PERCENT", 30):
            start_text = _format_event(start)
            success_text = _format_event(success)
        self.assertEqual(
            start_text.split("\n")[-1],
            "達成後共 1,500 個 🌟萬能素材：30% 由參與者平均分配，70% 依貢獻度分配",
        )
        self.assertEqual(
            success_text.split("\n")[1],
            "共 1 位玩家瓜分了 50 個 🌟萬能素材（30% 平均分配、70% 依貢獻度）：",
        )

    def test_format_trial_success(self):
        from core.notification import _format_event
        ev = {
            "type": "trial_success",
            "target": 5000,
            "resource_type": "food",
            "total_awarded": 50,
            "participants": [
                {"user_id": "111", "contribution": 3000, "reward": 25},
                {"user_id": "222", "contribution": 2000, "reward": 25},
            ],
        }
        text = _format_event(ev, name_map={"111": "Alice", "222": "Bob"})
        self.assertIn("🎉 村莊試煉達成", text)
        self.assertIn("5,000", text)
        self.assertNotIn("食物", text)
        self.assertEqual(
            text.split("\n")[1],
            "共 2 位玩家瓜分了 50 個 🌟萬能素材（25% 平均分配、75% 依貢獻度）：",
        )
        self.assertNotIn("<@", text)
        self.assertIn("貢獻 3,000 (25 素材)：Alice", text)
        self.assertIn("貢獻 2,000 (25 素材)：Bob", text)

    def test_format_trial_success_without_name_map_falls_back_to_user_id(self):
        from core.notification import _format_event
        ev = {
            "type": "trial_success",
            "target": 5000,
            "resource_type": "food",
            "total_awarded": 50,
            "participants": [
                {"user_id": "111", "contribution": 3000, "reward": 25},
            ],
        }
        text = _format_event(ev)
        self.assertNotIn("<@", text)
        self.assertIn("貢獻 3,000 (25 素材)：111", text)

    def test_format_trial_success_truncates_long_participant_list(self):
        from core.notification import _format_event
        participants = [
            {"user_id": f"user_{i}", "contribution": 1, "reward": 1} for i in range(200)
        ]
        ev = {
            "type": "trial_success",
            "target": 1000,
            "resource_type": "food",
            "total_awarded": 200,
            "participants": participants,
        }
        name_map = {f"user_{i}": f"Player{i}" for i in range(200)}
        text = _format_event(ev, name_map=name_map)
        self.assertLessEqual(len(text), 1900 + len("\n（清單過長，部分內容已省略）"))
        self.assertIn("清單過長，部分內容已省略", text)

    def test_format_trial_fail(self):
        from core.notification import _format_event
        ev = {
            "type": "trial_fail",
            "target": 5000,
            "resource_type": "knowledge",
            "progress": 3200,
        }
        text = _format_event(ev)
        self.assertIn("⌛ 村莊試煉逾時失敗", text)
        self.assertNotIn("知識", text)
        self.assertIn("3,200/5,000", text)
        self.assertIn("資源不予退還", text)
        self.assertIn("12 小時內無法開啟新試煉", text)

    def test_format_unknown_event_returns_none(self):
        from core.notification import _format_event
        text = _format_event({"type": "unknown_type"})
        self.assertIsNone(text)

    def test_format_overtime_stage_number_is_next_stage(self):
        """Overtime shows stage number = stages_cleared + 1 (the current stage)."""
        from core.notification import _format_event
        ev = {
            "type": "overtime",
            "stages_cleared": 4,
            "progress": 50,
            "target": 100,
        }
        text = _format_event(ev)
        # Stage 5 is current (4 cleared, working on 5th)
        self.assertIn("5", text)


class TestActionChangeNotificationDispatch(DatabaseTestCase):
    async def test_confirm_action_dispatches_overdue_catchup_events(self):
        from cogs.actions import ActionsCog

        user_id = "123"
        now = _now()
        cycle_end = now - timedelta(minutes=1)
        last_update = now - timedelta(minutes=11)
        base = int(ALL_TEST_ENV["BASE_OUTPUT"])

        async with get_connection() as db:
            await db.execute(
                """UPDATE village_resources SET amount=10000
                   WHERE resource_type IN ('food', 'wood', 'knowledge')"""
            )
            await db.execute(
                """UPDATE stage_state SET stages_cleared=4,
                   current_stage_type='gathering',
                   current_stage_progress=0, current_stage_target=?,
                   stage_started_at=?, overtime_notified=0 WHERE id=1""",
                (base, now.isoformat()),
            )
            await db.execute(
                """INSERT OR REPLACE INTO players
                   (user_id, action, action_target, completion_time, last_update_time,
                    ap_full_time, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    user_id,
                    "gathering",
                    None,
                    cycle_end.isoformat(),
                    last_update.isoformat(),
                    now.isoformat(),
                    last_update.isoformat(),
                    last_update.isoformat(),
                ),
            )
            await db.commit()

        inter = SimpleNamespace(
            guild_id=int(ALL_TEST_ENV["DISCORD_GUILD_ID"]),
            user=SimpleNamespace(id=int(user_id)),
            component=SimpleNamespace(custom_id="confirm_action:combat"),
            response=SimpleNamespace(defer=AsyncMock()),
        )
        cog = ActionsCog(bot=object())

        with patch.object(cog, "_render_main", new=AsyncMock()), \
             patch("cogs.actions.notification.dispatch_events", new=AsyncMock()) as dispatch:
            await cog.on_button_click(inter)

        dispatch.assert_called_once()
        events = dispatch.call_args.args[1]
        self.assertIn("upgrade_stage_clear", [event["type"] for event in events])


class TestGearUpgradeActionDispatch(DatabaseTestCase):
    async def test_success_dispatch_uses_pre_reset_failure_count(self):
        from cogs.actions import ActionsCog

        inter = SimpleNamespace(
            guild_id=int(ALL_TEST_ENV["DISCORD_GUILD_ID"]),
            user=SimpleNamespace(id=123, display_name="Alice"),
            component=SimpleNamespace(custom_id="attempt_upgrade:gathering:normal:1:----"),
            response=SimpleNamespace(defer=AsyncMock()),
        )
        result = {
            "success": True,
            "new_level": 2,
            "current_level": 1,
            "target_level": 2,
            "rate": 0.8,
            "pity_before": 4,
            "pity_after": 0,
        }
        cog = ActionsCog(bot=object())

        with patch("cogs.actions.gear_manager.attempt_upgrade", new=AsyncMock(return_value=result)), \
             patch.object(cog, "_render_gear", new=AsyncMock()), \
             patch("cogs.actions.notification.dispatch_events", new=AsyncMock()) as dispatch:
            await cog.on_button_click(inter)

        dispatch.assert_called_once()
        event = dispatch.call_args.args[1][0]
        self.assertEqual(event["type"], "gear_success")
        self.assertEqual(event["current_level"], 1)
        self.assertEqual(event["target_level"], 2)
        self.assertEqual(event["failure_count"], 4)

    async def test_failure_dispatch_uses_post_failure_count(self):
        from cogs.actions import ActionsCog

        inter = SimpleNamespace(
            guild_id=int(ALL_TEST_ENV["DISCORD_GUILD_ID"]),
            user=SimpleNamespace(id=123, display_name="Bob"),
            component=SimpleNamespace(custom_id="attempt_upgrade:combat:normal:1:----"),
            response=SimpleNamespace(defer=AsyncMock()),
        )
        result = {
            "success": False,
            "new_level": 1,
            "current_level": 1,
            "target_level": 2,
            "rate": 0.5,
            "pity_before": 2,
            "pity_after": 3,
        }
        cog = ActionsCog(bot=object())

        with patch("cogs.actions.gear_manager.attempt_upgrade", new=AsyncMock(return_value=result)), \
             patch.object(cog, "_render_gear", new=AsyncMock()), \
             patch("cogs.actions.notification.dispatch_events", new=AsyncMock()) as dispatch:
            await cog.on_button_click(inter)

        dispatch.assert_called_once()
        event = dispatch.call_args.args[1][0]
        self.assertEqual(event["type"], "gear_fail")
        self.assertEqual(event["current_level"], 1)
        self.assertEqual(event["target_level"], 2)
        self.assertEqual(event["failure_count"], 3)


class TestGearUpgradeBatchExecution(DatabaseTestCase):
    def _inter(self, custom_id):
        return SimpleNamespace(
            guild_id=int(ALL_TEST_ENV["DISCORD_GUILD_ID"]),
            user=SimpleNamespace(id=123, display_name="Alice"),
            component=SimpleNamespace(custom_id=custom_id),
            response=SimpleNamespace(defer=AsyncMock()),
        )

    @staticmethod
    def _res(success, level=1):
        return {
            "success": success, "new_level": level + 1 if success else level, "current_level": level,
            "target_level": level + 1, "rate": 0.5, "pity_before": 2, "pity_after": 0 if success else 3,
            "mode": "normal",
        }

    async def _run(self, custom_id, side_effect):
        from cogs.actions import ActionsCog

        cog = ActionsCog(bot=object())
        manager = AsyncMock(side_effect=side_effect)
        with patch("cogs.actions.gear_manager.attempt_upgrade", new=manager), \
             patch.object(cog, "_render_gear", new=AsyncMock()) as render, \
             patch("cogs.actions.notification.dispatch_events", new=AsyncMock()) as dispatch:
            await cog.on_button_click(self._inter(custom_id))
        return manager, render, dispatch

    async def test_count_n_stops_after_n_attempts(self):
        manager, _, dispatch = await self._run(
            "attempt_upgrade:gathering:normal:5:----", [self._res(True)] * 10
        )
        self.assertEqual(manager.await_count, 5)
        dispatch.assert_called_once()
        event = dispatch.call_args.args[1][0]
        self.assertEqual(event["type"], "gear_batch")
        self.assertEqual(len(event["results"]), 5)

    async def test_failed_upgrade_does_not_stop_loop(self):
        manager, _, dispatch = await self._run(
            "attempt_upgrade:gathering:normal:5:----", [self._res(False)] * 5
        )
        self.assertEqual(manager.await_count, 5)
        results = dispatch.call_args.args[1][0]["results"]
        self.assertEqual([r["success"] for r in results], [False] * 5)
        self.assertEqual(results[0]["failure_count"], 3)

    async def test_inf_stops_when_precondition_fails(self):
        manager, render, dispatch = await self._run(
            "attempt_upgrade:gathering:normal:inf:----",
            [self._res(True), self._res(False), ValueError("Insufficient AP")],
        )
        self.assertEqual(manager.await_count, 3)
        event = dispatch.call_args.args[1][0]
        self.assertEqual(event["type"], "gear_batch")
        self.assertEqual(len(event["results"]), 2)
        shown = render.call_args.kwargs["result"]
        self.assertNotIn("error", shown)
        self.assertFalse(shown["success"])
        self.assertEqual(render.call_args.kwargs["count"], "inf")
        self.assertEqual(render.call_args.kwargs["mode"], "normal")

    async def test_mid_loop_non_value_error_keeps_prior_results(self):
        manager, render, dispatch = await self._run(
            "attempt_upgrade:gathering:risky:20:----",
            [self._res(True), self._res(True, 2), RuntimeError("database is locked")],
        )
        self.assertEqual(manager.await_count, 3)
        dispatch.assert_called_once()
        event = dispatch.call_args.args[1][0]
        self.assertEqual(event["type"], "gear_batch")
        self.assertEqual(event["mode"], "risky")
        self.assertEqual(len(event["results"]), 2)
        self.assertNotIn("error", render.call_args.kwargs["result"])

    async def test_first_attempt_raising_shows_error_and_sends_no_notification(self):
        manager, render, dispatch = await self._run(
            "attempt_upgrade:gathering:normal:10:----", [ValueError("Insufficient AP")]
        )
        self.assertEqual(manager.await_count, 1)
        dispatch.assert_not_called()
        self.assertEqual(render.call_args.kwargs["result"]["error"], "Insufficient AP")

    async def test_count_one_sends_single_line_event(self):
        _, _, dispatch = await self._run("attempt_upgrade:gathering:normal:1:----", [self._res(False)])
        dispatch.assert_called_once()
        self.assertEqual(dispatch.call_args.args[1][0]["type"], "gear_fail")

    async def test_old_and_malformed_ids_are_ignored(self):
        for cid in (
            "attempt_upgrade:gathering:normal",
            "attempt_upgrade:gathering",
            "attempt_upgrade:gathering:normal:none:----",
            "attempt_upgrade:gathering:none:5:----",
            "attempt_upgrade:gathering:normal:7:----",
        ):
            manager, render, dispatch = await self._run(cid, [self._res(True)])
            manager.assert_not_awaited()
            render.assert_not_awaited()
            dispatch.assert_not_called()

    async def test_selects_preserve_the_other_selection(self):
        from cogs.actions import ActionsCog

        cog = ActionsCog(bot=object())
        cases = (
            ("upgrade_mode_select:gathering:10:----", "risky", {"mode": "risky", "count": "10", "ax": "----"}),
            ("upgrade_mode_select:gathering:none:----", "risky", {"mode": "risky", "count": None, "ax": "----"}),
            ("upgrade_count_select:gathering:buffer:----", "20", {"mode": "buffer", "count": "20", "ax": "----"}),
            ("upgrade_count_select:gathering:none:----", "inf", {"mode": None, "count": "inf", "ax": "----"}),
        )
        for cid, value, expected in cases:
            inter = SimpleNamespace(
                guild_id=int(ALL_TEST_ENV["DISCORD_GUILD_ID"]),
                user=SimpleNamespace(id=123),
                component=SimpleNamespace(custom_id=cid),
                values=[value],
                response=SimpleNamespace(defer=AsyncMock()),
            )
            with patch.object(cog, "_render_gear", new=AsyncMock()) as render:
                await cog.on_dropdown(inter)
            render.assert_awaited_once_with(inter, "gathering", **expected)


class TestDashboardUpdate(DatabaseTestCase):
    async def test_update_dashboard_builds_embed_from_database_state(self):
        from core.notification import update_dashboard

        async with get_connection() as db:
            await db.execute(
                "UPDATE village_state SET dashboard_channel_id='123', dashboard_message_id='456' WHERE id=1"
            )
            await db.execute(
                "UPDATE village_resources SET amount=100 WHERE resource_type='food'"
            )
            await db.execute(
                """INSERT OR REPLACE INTO players
                   (user_id, created_at, updated_at, action, ap_full_time)
                   VALUES ('dash-user', ?, ?, 'gathering', ?)""",
                (_now().isoformat(), _now().isoformat(), _now().isoformat()),
            )
            await db.commit()

        message = SimpleNamespace(edit=AsyncMock())
        channel = SimpleNamespace(fetch_message=AsyncMock(return_value=message))
        bot = SimpleNamespace(get_channel=lambda channel_id: channel if channel_id == 123 else None)

        await update_dashboard(bot)

        channel.fetch_message.assert_awaited_once_with(456)
        message.edit.assert_awaited_once()
        embed = message.edit.call_args.kwargs["embed"]
        self.assertIn("公用資源", embed.description)
        self.assertIn("100", embed.description)
        self.assertIn("村民行動", embed.description)

    async def test_update_dashboard_shows_active_trial(self):
        from core.notification import update_dashboard

        async with get_connection() as db:
            await db.execute(
                "UPDATE village_state SET dashboard_channel_id='123', dashboard_message_id='456' WHERE id=1"
            )
            await db.execute(
                """UPDATE trial_state SET
                   is_active=1, resource_type='wood', target=5000, progress=1200,
                   started_at=?, updated_at=?
                   WHERE id=1""",
                (_now().isoformat(), _now().isoformat()),
            )
            await db.commit()

        message = SimpleNamespace(edit=AsyncMock())
        channel = SimpleNamespace(fetch_message=AsyncMock(return_value=message))
        bot = SimpleNamespace(get_channel=lambda channel_id: channel if channel_id == 123 else None)

        await update_dashboard(bot)

        embed = message.edit.call_args.kwargs["embed"]
        self.assertIn("🏆 試煉", embed.description)
        self.assertIn("1,200 / 5,000", embed.description)

    async def test_update_dashboard_clears_deleted_message_reference(self):
        from core import notification

        class FakeNotFound(Exception):
            pass

        async with get_connection() as db:
            await db.execute(
                "UPDATE village_state SET dashboard_channel_id='123', dashboard_message_id='456' WHERE id=1"
            )
            await db.commit()

        channel = SimpleNamespace(fetch_message=AsyncMock(side_effect=FakeNotFound()))
        bot = SimpleNamespace(get_channel=lambda channel_id: channel if channel_id == 123 else None)

        with patch.object(notification.disnake, "NotFound", FakeNotFound), \
             patch.object(notification.logger, "error") as log_error:
            await notification.update_dashboard(bot)

        log_error.assert_not_called()
        row = await self.fetchone(
            "SELECT dashboard_channel_id, dashboard_message_id FROM village_state WHERE id=1"
        )
        self.assertEqual(row, (None, None))


class TestDispatchEventsTrialSuccessNames(DatabaseTestCase):
    """dispatch_events resolves trial_success participant names via guild.fetch_member."""

    async def _set_announcement_channel(self, channel_id="123"):
        async with get_connection() as db:
            await db.execute(
                "UPDATE village_state SET announcement_channel_id=? WHERE id=1", (channel_id,)
            )
            await db.commit()

    async def test_dispatch_events_uses_member_cache_without_network_call(self):
        from core import notification

        await self._set_announcement_channel()

        cached_members = {
            "111": SimpleNamespace(display_name="Alice"),
        }
        guild = SimpleNamespace(
            get_member=lambda uid: cached_members.get(str(uid)),
            fetch_member=AsyncMock(side_effect=AssertionError("should not call fetch_member")),
        )
        channel = SimpleNamespace(send=AsyncMock(), guild=guild)
        bot = SimpleNamespace(get_channel=lambda channel_id: channel if channel_id == 123 else None)

        event = {
            "type": "trial_success",
            "target": 5000,
            "total_awarded": 50,
            "participants": [
                {"user_id": "111", "contribution": 3000, "reward": 25},
            ],
        }

        await notification.dispatch_events(bot, [event])

        guild.fetch_member.assert_not_awaited()
        text = channel.send.call_args.args[0]
        self.assertIn("貢獻 3,000 (25 素材)：Alice", text)

    async def test_dispatch_events_resolves_trial_success_participant_names(self):
        from core import notification

        await self._set_announcement_channel()

        members = {
            "111": SimpleNamespace(display_name="Alice"),
            "222": SimpleNamespace(display_name="Bob"),
        }

        async def fetch_member(uid):
            return members[str(uid)]

        guild = SimpleNamespace(
            get_member=lambda uid: None,
            fetch_member=AsyncMock(side_effect=fetch_member),
        )
        channel = SimpleNamespace(send=AsyncMock(), guild=guild)
        bot = SimpleNamespace(get_channel=lambda channel_id: channel if channel_id == 123 else None)

        event = {
            "type": "trial_success",
            "target": 5000,
            "total_awarded": 50,
            "participants": [
                {"user_id": "111", "contribution": 3000, "reward": 25},
                {"user_id": "222", "contribution": 2000, "reward": 25},
            ],
        }

        await notification.dispatch_events(bot, [event])

        channel.send.assert_awaited_once()
        text = channel.send.call_args.args[0]
        self.assertIn("貢獻 3,000 (25 素材)：Alice", text)
        self.assertIn("貢獻 2,000 (25 素材)：Bob", text)
        self.assertNotIn("<@", text)
        allowed_mentions = channel.send.call_args.kwargs.get("allowed_mentions")
        self.assertFalse(allowed_mentions.everyone)
        self.assertFalse(allowed_mentions.users)
        self.assertFalse(allowed_mentions.roles)

    async def test_dispatch_events_suppresses_mentions_from_malicious_display_name(self):
        from core import notification

        await self._set_announcement_channel()

        guild = SimpleNamespace(
            get_member=lambda uid: None,
            fetch_member=AsyncMock(return_value=SimpleNamespace(display_name="@everyone")),
        )
        channel = SimpleNamespace(send=AsyncMock(), guild=guild)
        bot = SimpleNamespace(get_channel=lambda channel_id: channel if channel_id == 123 else None)

        event = {
            "type": "trial_success",
            "target": 5000,
            "total_awarded": 50,
            "participants": [
                {"user_id": "111", "contribution": 3000, "reward": 25},
            ],
        }

        await notification.dispatch_events(bot, [event])

        allowed_mentions = channel.send.call_args.kwargs.get("allowed_mentions")
        self.assertFalse(allowed_mentions.everyone)
        self.assertFalse(allowed_mentions.users)
        self.assertFalse(allowed_mentions.roles)

    async def test_dispatch_events_trial_success_fetch_member_failure_falls_back_to_user_id(self):
        from core import notification

        await self._set_announcement_channel()

        async def fetch_member(uid):
            if str(uid) == "111":
                raise disnake.NotFound(SimpleNamespace(status=404, reason=""), "Unknown Member")
            return SimpleNamespace(display_name="Bob")

        guild = SimpleNamespace(
            get_member=lambda uid: None,
            fetch_member=AsyncMock(side_effect=fetch_member),
        )
        channel = SimpleNamespace(send=AsyncMock(), guild=guild)
        bot = SimpleNamespace(get_channel=lambda channel_id: channel if channel_id == 123 else None)

        event = {
            "type": "trial_success",
            "target": 5000,
            "total_awarded": 50,
            "participants": [
                {"user_id": "111", "contribution": 3000, "reward": 25},
                {"user_id": "222", "contribution": 2000, "reward": 25},
            ],
        }

        await notification.dispatch_events(bot, [event])

        text = channel.send.call_args.args[0]
        self.assertIn("貢獻 3,000 (25 素材)：111", text)
        self.assertIn("貢獻 2,000 (25 素材)：Bob", text)

    async def test_dispatch_events_trial_success_transport_error_falls_back_without_aborting_batch(self):
        """A non-disnake exception (e.g. a transport error) from fetch_member must not
        abort the whole dispatch_events call for other participants/events."""
        from core import notification

        await self._set_announcement_channel()

        async def fetch_member(uid):
            if str(uid) == "111":
                raise OSError("connection reset")
            return SimpleNamespace(display_name="Bob")

        guild = SimpleNamespace(
            get_member=lambda uid: None,
            fetch_member=AsyncMock(side_effect=fetch_member),
        )
        channel = SimpleNamespace(send=AsyncMock(), guild=guild)
        bot = SimpleNamespace(get_channel=lambda channel_id: channel if channel_id == 123 else None)

        event = {
            "type": "trial_success",
            "target": 5000,
            "total_awarded": 50,
            "participants": [
                {"user_id": "111", "contribution": 3000, "reward": 25},
                {"user_id": "222", "contribution": 2000, "reward": 25},
            ],
        }

        await notification.dispatch_events(bot, [event])

        channel.send.assert_awaited_once()
        text = channel.send.call_args.args[0]
        self.assertIn("貢獻 3,000 (25 素材)：111", text)
        self.assertIn("貢獻 2,000 (25 素材)：Bob", text)

    async def test_dispatch_events_mixed_batch_only_resolves_trial_success_names(self):
        from core import notification

        await self._set_announcement_channel()

        guild = SimpleNamespace(
            get_member=lambda uid: None,
            fetch_member=AsyncMock(side_effect=lambda uid: SimpleNamespace(display_name="Alice")),
        )
        channel = SimpleNamespace(send=AsyncMock(), guild=guild)
        bot = SimpleNamespace(get_channel=lambda channel_id: channel if channel_id == 123 else None)

        events = [
            {
                "type": "overtime",
                "stages_cleared": 4,
                "progress": 100,
                "target": 500,
            },
            {
                "type": "trial_success",
                "target": 5000,
                "total_awarded": 50,
                "participants": [
                    {"user_id": "111", "contribution": 5000, "reward": 50},
                ],
            },
        ]

        await notification.dispatch_events(bot, events)

        guild.fetch_member.assert_awaited_once_with(int("111"))
        self.assertEqual(channel.send.await_count, 2)
        texts = [call.args[0] for call in channel.send.await_args_list]
        self.assertTrue(any("貢獻 5,000 (50 素材)：Alice" in t for t in texts))
        self.assertTrue(any("目前進度：100 / 500" in t for t in texts))


class TestGearUpgradeEventDispatch(unittest.TestCase):
    """Gear upgrade events carry the correct payload fields for notification."""

    def test_gear_success_event_format_includes_all_required_fields(self):
        from core.notification import _format_event
        ev = {
            "type": "gear_success",
            "user_display_name": "Alice",
            "gear_type": "gathering",
            "current_level": 2,
            "target_level": 3,
            "failure_count": 5,
        }
        text = _format_event(ev)
        self.assertIn("標準升級成功 :tada:", text)
        self.assertIn("Lv2 -> Lv3", text)
        self.assertIn("總失敗次數：5", text)

    def test_gear_fail_event_format_includes_all_required_fields(self):
        from core.notification import _format_event
        ev = {
            "type": "gear_fail",
            "user_display_name": "Bob",
            "gear_type": "combat",
            "current_level": 2,
            "target_level": 3,
            "failure_count": 6,
        }
        text = _format_event(ev)
        self.assertIn("標準升級失敗 :boom:", text)
        self.assertIn("Lv2 -> Lv3", text)
        self.assertIn("總失敗次數：6", text)

    def test_gear_success_zero_failure_count(self):
        from core.notification import _format_event
        ev = {
            "type": "gear_success",
            "user_display_name": "Carol",
            "gear_type": "building",
            "current_level": 0,
            "target_level": 1,
            "failure_count": 0,
        }
        text = _format_event(ev)
        self.assertIn("總失敗次數：0", text)
        self.assertIn("Lv0 -> Lv1", text)

    def test_gathering_gear_uses_required_notification_label(self):
        from core.notification import _format_event
        ev = {
            "type": "gear_success",
            "user_display_name": "Alice",
            "gear_type": "gathering",
            "current_level": 1,
            "target_level": 2,
            "failure_count": 0,
        }
        text = _format_event(ev)
        self.assertIn("Alice 的 採集工具 標準升級成功 :tada:", text)

    def test_combat_gear_uses_required_notification_label(self):
        from core.notification import _format_event
        ev = {
            "type": "gear_fail",
            "user_display_name": "Bob",
            "gear_type": "combat",
            "current_level": 1,
            "target_level": 2,
            "failure_count": 3,
        }
        text = _format_event(ev)
        self.assertIn("Bob 的 狩獵工具 標準升級失敗 :boom:", text)


class TestAffixNotificationSign(unittest.TestCase):
    """Affix notifications use the shared four-character labels and always show a + sign, including cycle_time_reduce."""

    def test_cycle_time_reduce_affix_extracted_uses_plus_sign(self):
        from core.notification import _format_event
        ev = {
            "type": "affix_extracted",
            "user_display_name": "Alice",
            "gear_type": "gathering",
            "affix_type": "cycle_time_reduce",
            "value": 5,
        }
        text = _format_event(ev)
        self.assertIn("抽到詞條：週期縮短（+5%）", text)
        self.assertNotIn("-5%", text)

    def test_cycle_time_reduce_affix_cleared_uses_plus_sign(self):
        from core.notification import _format_event
        ev = {
            "type": "affix_cleared",
            "user_display_name": "Bob",
            "gear_type": "gathering",
            "affix_type": "cycle_time_reduce",
            "value": 3,
        }
        text = _format_event(ev)
        self.assertIn("清除詞條：週期縮短（+3%）", text)
        self.assertNotIn("-3%", text)

    def test_positive_affix_still_uses_plus_sign(self):
        from core.notification import _format_event
        ev = {
            "type": "affix_extracted",
            "user_display_name": "Carol",
            "gear_type": "gathering",
            "affix_type": "upgrade_success",
            "value": 5,
        }
        text = _format_event(ev)
        self.assertIn("抽到詞條：強化成功（+5%）", text)

    def test_notification_labels_are_the_renderer_labels(self):
        import core.notification as notification
        from cogs import ui_renderer
        self.assertIs(notification.AFFIX_TYPE_LABELS, ui_renderer.AFFIX_TYPE_LABELS)
        from core.notification import _format_event
        for affix_type, label in ui_renderer.AFFIX_TYPE_LABELS.items():
            text = _format_event({
                "type": "affix_extracted", "user_display_name": "A", "gear_type": "gathering",
                "affix_type": affix_type, "value": 2,
            })
            self.assertIn(f"{label}（+2%）", text)

    def test_auto_affix_success_matches_summary_example(self):
        from core.notification import _format_event
        text = _format_event({
            "type": "affix_auto_extracted", "user_display_name": "Player", "gear_type": "research",
            "affix": {"affix_type": "cycle_time_reduce", "value": 4}, "attempts": 50,
            "material_spent": 250, "material_source": "universal",
        })
        self.assertEqual(text, "Player 的 研究工具 抽到詞條：週期縮短（+4%），抽選次數50 (250萬能素材)")

    def test_auto_affix_exhaustion_and_tool_cost(self):
        from core.notification import _format_event
        text = _format_event({
            "type": "affix_auto_extracted", "user_display_name": "Player", "gear_type": "research",
            "affix": None, "attempts": 50, "material_spent": 50, "material_source": "tool",
        })
        self.assertEqual(text, "Player 的 研究工具 未抽到目標詞條，抽選次數50 (50工具素材)")

    def test_auto_affix_reduce_sign_is_positive(self):
        from core.notification import _format_event
        text = _format_event({
            "type": "affix_auto_extracted", "user_display_name": "Player", "gear_type": "research",
            "affix": {"affix_type": "cycle_time_reduce", "value": 3}, "attempts": 2,
            "material_spent": 2, "material_source": "tool",
        })
        self.assertIn("抽到詞條：週期縮短（+3%）", text)
        self.assertNotIn("-3%", text)


class TestBatchNotifications(DatabaseTestCase):
    def _results(self, n, success=False):
        return [
            {"success": success, "current_level": i, "target_level": i + 1, "failure_count": i}
            for i in range(n)
        ]

    def test_gear_batch_is_one_message_with_header_and_line_per_result(self):
        from core.notification import _format_event
        text = _format_event({
            "type": "gear_batch", "user_display_name": "Player", "gear_type": "research",
            "mode": "normal",
            "results": [
                {"success": True, "current_level": 3, "target_level": 4, "failure_count": 0},
                {"success": False, "current_level": 4, "target_level": 5, "failure_count": 1},
            ],
        })
        self.assertEqual(text.split("\n"), [
            "Player 的 研究工具 標準連續升級",
            "成功 :tada: Lv3 -> Lv4（總失敗次數：0）",
            "失敗 :boom: Lv4 -> Lv5（總失敗次數：1）",
        ])

    def test_gear_batch_failure_line_and_header_differ_per_mode(self):
        from core.notification import _format_event
        expected = {
            "normal": ("標準", "失敗 :boom: Lv1 -> Lv2"),
            "risky": ("鐵齒", "失敗（等級歸零） :skull: Lv1 -> Lv2"),
            "buffer": ("墊檔", "改造加固 :shield: Lv1 -> Lv2"),
        }
        for mode, (label, line) in expected.items():
            text = _format_event({
                "type": "gear_batch", "user_display_name": "P", "gear_type": "combat",
                "mode": mode,
                "results": [{"success": False, "current_level": 1, "target_level": 2, "failure_count": 1}],
            })
            lines = text.split("\n")
            self.assertEqual(lines[0], f"P 的 狩獵工具 {label}連續升級")
            self.assertEqual(lines[1], f"{line}（總失敗次數：1）")

    def test_affix_auto_batch_lines_match_single_event_wording(self):
        from core.notification import _format_event
        text = _format_event({
            "type": "affix_auto_batch", "user_display_name": "Player", "gear_type": "research",
            "material_source": "universal",
            "results": [
                {"affix": {"affix_type": "cycle_time_reduce", "value": 4}, "attempts": 50, "material_spent": 250},
                {"affix": None, "attempts": 50, "material_spent": 250},
            ],
        })
        self.assertEqual(text.split("\n"), [
            "Player 的 研究工具 自動抽取所有空格",
            "抽到詞條：週期縮短（+4%），抽選次數50 (250萬能素材)",
            "未抽到目標詞條，抽選次數50 (250萬能素材)",
        ])

    def test_affix_auto_batch_tool_source_uses_tool_material_label(self):
        from core.notification import _format_event
        text = _format_event({
            "type": "affix_auto_batch", "user_display_name": "P", "gear_type": "research",
            "material_source": "tool",
            "results": [{"affix": None, "attempts": 2, "material_spent": 2}],
        })
        self.assertTrue(text.endswith("未抽到目標詞條，抽選次數2 (2工具素材)"))

    def test_split_message_short_text_is_single_chunk(self):
        from core.notification import _split_message
        text = "a" * 2000
        self.assertEqual(_split_message(text), [text])

    def test_split_message_breaks_at_lines_without_losing_or_reordering(self):
        from core.notification import _split_message
        lines = [f"line {i:04d} " + "x" * 40 for i in range(200)]
        text = "\n".join(lines)
        self.assertGreater(len(text), 2000)
        chunks = _split_message(text)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(c) <= 2000 for c in chunks))
        self.assertEqual([ln for c in chunks for ln in c.split("\n")], lines)

    async def test_dispatch_sends_long_batch_as_multiple_messages_and_short_as_one(self):
        from core import notification
        async with get_connection() as db:
            await db.execute("UPDATE village_state SET announcement_channel_id='123' WHERE id=1")
            await db.commit()
        channel = SimpleNamespace(send=AsyncMock(), guild=SimpleNamespace())
        bot = SimpleNamespace(get_channel=lambda cid: channel if cid == 123 else None)

        def event(n):
            return {
                "type": "gear_batch", "user_display_name": "P", "gear_type": "research",
                "mode": "normal", "results": self._results(n),
            }

        await notification.dispatch_events(bot, [event(5)])
        self.assertEqual(channel.send.await_count, 1)

        channel.send.reset_mock()
        await notification.dispatch_events(bot, [event(120)])
        sent = [c.args[0] for c in channel.send.await_args_list]
        self.assertGreater(len(sent), 1)
        self.assertTrue(all(len(m) <= 2000 for m in sent))
        full = notification._format_event(event(120))
        self.assertEqual("\n".join(sent), full)


class TestNotificationThousandsSeparators(unittest.TestCase):
    """Public notification numbers carry thousands separators; unix and user_id do not."""

    def setUp(self):
        for k, v in ALL_TEST_ENV.items():
            os.environ.setdefault(k, str(v))

    def test_trial_success_exact_lines(self):
        from core.notification import _format_event
        text = _format_event(
            {
                "type": "trial_success",
                "target": 750000,
                "total_awarded": 7505,
                "participants": [{"user_id": "111", "contribution": 156618, "reward": 1331}]
                + [{"user_id": str(i), "contribution": 1, "reward": 1} for i in range(11)],
            },
            name_map={"111": "𝕯𝖔𝖑𝖆"},
        )
        lines = text.split("\n")
        self.assertEqual(lines[0], "🎉 村莊試煉達成！目標 750,000 點行動產出已完成")
        self.assertEqual(lines[1], "共 12 位玩家瓜分了 7,505 個 🌟萬能素材（25% 平均分配、75% 依貢獻度）：")
        self.assertEqual(lines[2], "貢獻 156,618 (1,331 素材)：𝕯𝖔𝖑𝖆")

    def test_trial_start_numbers_and_unix_untouched(self):
        from core.notification import _format_event
        text = _format_event({
            "type": "trial_start", "resource_type": "wood", "target": 750000,
            "reward_pool": 7500, "deadline_unix": 1234567890,
        })
        self.assertIn("花費 750,000 個", text)
        self.assertIn("累積 750,000 點", text)
        self.assertIn("共 7,500 個", text)
        self.assertIn("<t:1234567890:R>", text)

    def test_trial_fail_progress(self):
        from core.notification import _format_event
        text = _format_event({"type": "trial_fail", "target": 750000, "progress": 123456})
        self.assertIn("（進度：123,456/750,000）", text)

    def test_overtime_seconds_and_progress(self):
        from core.notification import _format_event
        text = _format_event(
            {"type": "overtime", "stages_cleared": 5000, "progress": 156618, "target": 750000}
        )
        self.assertIn("第 5,001 關已超過 86,400 秒", text)
        self.assertIn("目前進度：156,618 / 750,000", text)

    def test_upgrade_stage_clear_caps_and_target(self):
        from core.notification import _format_event
        text = _format_event({
            "type": "upgrade_stage_clear", "round": 1000, "old_cap": 1000, "new_cap": 1005,
            "next_stage_type": "gathering", "next_target": 1250000,
        })
        self.assertIn("第 1,000 輪完成", text)
        self.assertIn("Lv1,000 變成 Lv1,005", text)
        self.assertIn("目標需求：1,250,000", text)

    def test_gear_events_level_and_failure_count(self):
        from core.notification import _format_event
        base = {
            "user_display_name": "A", "gear_type": "combat",
            "current_level": 1024, "target_level": 1025, "failure_count": 1203,
        }
        expected = "Lv1,024 -> Lv1,025（總失敗次數：1,203）"
        self.assertIn(expected, _format_event({"type": "gear_success", **base}))
        self.assertIn(expected, _format_event({"type": "gear_fail", **base}))
        batch = _format_event({
            "type": "gear_batch", "user_display_name": "A", "gear_type": "combat",
            "results": [{"success": True, "current_level": 1024, "target_level": 1025, "failure_count": 1203}],
        })
        self.assertIn(expected, batch)

    def test_affix_auto_events_attempts_and_spent(self):
        from core.notification import _format_event
        expected = "抽選次數1,500 (3,000工具素材)"
        single = _format_event({
            "type": "affix_auto_extracted", "user_display_name": "A", "gear_type": "combat",
            "affix": None, "attempts": 1500, "material_spent": 3000, "material_source": "tool",
        })
        batch = _format_event({
            "type": "affix_auto_batch", "user_display_name": "A", "gear_type": "combat",
            "material_source": "tool",
            "results": [{"affix": None, "attempts": 1500, "material_spent": 3000}],
        })
        self.assertIn(expected, single)
        self.assertIn(expected, batch)


if __name__ == "__main__":
    unittest.main()
