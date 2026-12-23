# -*- coding: utf-8 -*-
"""自定义工作流（乐高排班）后端测试。

覆盖：预设 CRUD（含坏 JSON 容错、非法节点/策略/超限拒绝）、
runner 编排（mock agent：全绿顺序、翻车即停、跳过继续、异常计失败、
每节点落 latest_report.json 且 schema 与日课一致）、
假红红线（步骤没跑成必须 ✗）、白名单不误伤、
logout_stream 参数覆盖。
"""

import json
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

# server 模块导入时注入出阵类工作流节点；在临时数据目录下做，不碰真实用户数据。
_module_tmp = tempfile.TemporaryDirectory(prefix="workflow_module_test_")
with patch.dict("os.environ", {"MAAMARU_DATA_DIR": _module_tmp.name}):
    import panel.server  # noqa: F401  (import 即完成节点注入与脚本注册)
    from panel import workflow
    from panel.script_runner import _SCRIPTS
    from touken.flows import daily, report_judge
    from touken.flows.logout import LogoutMixin


def _node(type_, on_error=None, params=None):
    n = {"type": type_, "params": params or {}}
    if on_error:
        n["on_error"] = on_error
    return n


class _FakeAgent:
    """按剧本回应各 stream 调用的假 Agent。"""

    def __init__(self, script=None):
        self.script = script or {}
        self.calls = []
        self.current_location = "本丸"

    def _gen(self, name, spec):
        for item in spec:
            if isinstance(item, Exception):
                raise item
            yield item

    def __getattr__(self, name):
        # 只兜底 *_stream 方法；其余属性（device/config 等）不存在
        if not name.endswith("_stream"):
            raise AttributeError(name)
        def method(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            return self._gen(name, self.script.get(name, ["[fake] ✓ 顺利完成"]))
        return method

    # 工作流 runner 直接调的冷启动/收尾方法
    def _ensure_game_started(self):
        yield from self._gen("_ensure_game_started",
                             self.script.get("_ensure_game_started", ["[fake] 游戏已启动"]))
        return True

    def login(self):
        self.calls.append(("login", (), {}))
        return True

    def _popup_sweep(self, max_rounds=30, *, verify_navigation=True):
        self.calls.append(("_popup_sweep", (), {"max_rounds": max_rounds, "verify_navigation": verify_navigation}))
        return True

    def _daily_update_gate(self):
        yield from self._gen("_daily_update_gate", self.script.get("_daily_update_gate", []))
        return True

    def navigate_to_stream(self, target):
        self.current_location = target
        yield from self._gen("navigate_to_stream",
                             self.script.get("navigate_to_stream", []))

    def quick_peek(self, **kwargs):
        self.calls.append(("quick_peek", (), kwargs))

    def set_progress(self, step):
        self.calls.append(("set_progress", (), {"step": step}))


class PresetStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="workflow_store_test_")
        self._patch = patch.object(workflow, "STATUS_DIR", Path(self._tmp.name))
        self._patch.start()

    def tearDown(self):
        self._patch.stop()
        self._tmp.cleanup()

    def test_create_and_roundtrip(self):
        preset = workflow.create_preset({
            "name": "早课",
            "nodes": [_node("signin"), _node("logout", on_error="continue",
                                             params={"mode": "shutdown"})],
        })
        self.assertTrue(preset["id"])
        loaded = workflow.load_presets()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0]["name"], "早课")
        # 旧字段 on_error 已被智能翻车处置取代：入档时直接剥掉
        self.assertNotIn("on_error", loaded[0]["nodes"][1])
        self.assertEqual(loaded[0]["nodes"][1]["params"], {"mode": "shutdown"})
        self.assertNotIn("on_error", loaded[0]["nodes"][0])

    def test_update_and_delete(self):
        preset = workflow.create_preset({"name": "A", "nodes": [_node("signin")]})
        updated = workflow.update_preset(preset["id"], {
            "name": "B", "nodes": [_node("signin"), _node("snapshot")]})
        self.assertEqual(updated["name"], "B")
        self.assertEqual(len(updated["nodes"]), 2)
        # id 以路径为准，body 里的 id 不顶用
        updated2 = workflow.update_preset(preset["id"], {"id": "hacked",
                                                           "name": "C",
                                                           "nodes": [_node("signin")]})
        self.assertEqual(updated2["id"], preset["id"])
        self.assertTrue(workflow.delete_preset(preset["id"]))
        self.assertEqual(workflow.load_presets(), [])
        self.assertFalse(workflow.delete_preset(preset["id"]))
        self.assertIsNone(workflow.update_preset("no-such", {"name": "X",
                                                             "nodes": [_node("signin")]}))

    def test_bad_json_is_backed_up_and_reset(self):
        path = Path(self._tmp.name) / "workflows.json"
        path.write_text("{这不是 JSON", encoding="utf-8")
        self.assertEqual(workflow.load_presets(), [])
        backups = list(Path(self._tmp.name).glob("workflows.json.bad-*"))
        self.assertEqual(len(backups), 1)
        # 重置后能正常存取
        workflow.create_preset({"name": "A", "nodes": [_node("signin")]})
        self.assertEqual(len(workflow.load_presets()), 1)

    def test_unknown_node_type_rejected(self):
        with self.assertRaises(workflow.WorkflowError):
            workflow.create_preset({"name": "X",
                                    "nodes": [_node("signin"), _node("hack_master")]})

    def test_legacy_on_error_is_tolerated_and_stripped(self):
        """老配置里的 on_error（包括乱写的值）不再报错，存下来时直接剥掉。"""
        preset = workflow.create_preset({
            "name": "X", "nodes": [_node("signin", on_error="ignore")]})
        self.assertTrue(preset["id"])
        loaded = workflow.load_presets()
        self.assertNotIn("on_error", loaded[0]["nodes"][0])

    def test_over_30_nodes_rejected(self):
        with self.assertRaises(workflow.WorkflowError):
            workflow.create_preset({"name": "X",
                                    "nodes": [_node("signin")] * 31})

    def test_empty_name_rejected(self):
        with self.assertRaises(workflow.WorkflowError):
            workflow.create_preset({"name": "  ", "nodes": [_node("signin")]})

    def test_battle_node_type_accepted_after_server_injection(self):
        preset = workflow.create_preset({"name": "出阵流",
                                         "nodes": [_node("login"), _node("raid"),
                                                   _node("logout")]})
        self.assertEqual([n["type"] for n in preset["nodes"]],
                         ["login", "raid", "logout"])


class NodeCatalogTests(unittest.TestCase):
    def test_catalog_shape_and_categories(self):
        catalog = {n["type"]: n for n in workflow.node_catalog()}
        for type_ in ("boot_emulator", "login", "signin", "expedition",
                      "sortie", "logout"):
            self.assertIn(type_, catalog)
        self.assertEqual(catalog["boot_emulator"]["category"], "cold")
        self.assertEqual(catalog["login"]["category"], "cold")
        self.assertEqual(catalog["signin"]["category"], "chore")
        self.assertEqual(catalog["expedition"]["category"], "chore")
        self.assertEqual(catalog["sortie"]["category"], "battle")
        self.assertEqual(catalog["logout"]["category"], "finish")
        for node in catalog.values():
            self.assertTrue(node["label"])
            self.assertIsInstance(node["params"], list)

    def test_battle_nodes_reuse_script_param_schemas(self):
        for script in ("practice", "raid", "edocastle", "sortie",
                       "yosari", "osaka", "pumpkin", "sakura", "forge", "repair"):
            self.assertEqual(workflow.NODE_REGISTRY[script]["params"],
                             _SCRIPTS[script]["params"], script)


class WorkflowApiTests(unittest.TestCase):
    """HTTP 契约：前端按这个形状开发。"""

    def setUp(self):
        from fastapi.testclient import TestClient
        self._tmp = tempfile.TemporaryDirectory(prefix="workflow_api_test_")
        # 路由里真正读的是 workflow 模块的 STATUS_DIR（load_presets 等直接用），
        # 必须 patch 这一处；只 patch server.STATUS_DIR 会写进真实用户数据目录
        # （全量跑时 runtime_paths 早已被别的测试 import，模块头的环境变量
        # 补丁不再生效，9-04 实测把测试预设写进了老大的 workflows.json）。
        self._patch = patch.object(workflow, "STATUS_DIR", Path(self._tmp.name))
        self._patch.start()
        self.client = TestClient(panel.server.app)

    def tearDown(self):
        self.client.close()
        self._patch.stop()
        self._tmp.cleanup()

    def test_crud_roundtrip_over_http(self):
        r = self.client.post("/api/workflows", json={
            "name": "短流程", "nodes": [_node("signin"), _node("snapshot")]})
        self.assertEqual(r.status_code, 200, r.text)
        preset = r.json()["preset"]
        r = self.client.get("/api/workflows")
        self.assertEqual([p["id"] for p in r.json()["presets"]], [workflow.DAILY_PRESET_ID, preset["id"]])

        r = self.client.put(f"/api/workflows/{preset['id']}", json={
            "name": "改名", "nodes": [_node("signin")]})
        self.assertEqual(r.status_code, 200, r.text)

        r = self.client.get("/api/workflows/nodes")
        self.assertEqual(r.status_code, 200)
        self.assertGreater(len(r.json()["nodes"]), 10)

        r = self.client.delete(f"/api/workflows/{preset['id']}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([p["id"] for p in self.client.get("/api/workflows").json()["presets"]], [workflow.DAILY_PRESET_ID])

    def test_invalid_payload_is_400_and_not_persisted(self):
        r = self.client.post("/api/workflows", json={
            "name": "坏", "nodes": [_node("nope")]})
        self.assertEqual(r.status_code, 400)
        r = self.client.put("/api/workflows/no-such", json={
            "name": "X", "nodes": [_node("signin")]})
        self.assertEqual(r.status_code, 404)
        r = self.client.delete("/api/workflows/no-such")
        self.assertEqual(r.status_code, 404)
        self.assertEqual([p["id"] for p in self.client.get("/api/workflows").json()["presets"]], [workflow.DAILY_PRESET_ID])

    def test_breakpoint_endpoints(self):
        """断点 API：没断点 404；有断点可驳回。续跑启动会开子进程，不测 200 路径。"""
        from panel import workflow_breakpoint as wb
        bp_path = Path(self._tmp.name) / "workflow_breakpoint.json"
        with patch.object(wb, "PATH", bp_path):
            r = self.client.post("/api/workflows/breakpoint/resume")
            self.assertEqual(r.status_code, 404)
            self.assertFalse(self.client.delete("/api/workflows/breakpoint").json()["ok"])
            wb.save("r", "wf-1", "c", {}, {
                "nodes": [{"type": "signin", "params": {}}, {"type": "naihanka", "params": {}}],
                "next_index": 1, "report": [["签到", "✓"]], "reason": "failure"}, "内番")
            r = self.client.delete("/api/workflows/breakpoint")
            self.assertTrue(r.json()["ok"])
            self.assertIsNone(wb.load())


class WorkflowRunnerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="workflow_runner_test_")
        self._patch = patch.object(workflow, "STATUS_DIR", Path(self._tmp.name))
        self._patch.start()
        self._notify = patch("touken.notify.notify_destination", return_value=None)
        self._notify.start()
        self.agent_calls = []

    def tearDown(self):
        self._notify.stop()
        self._patch.stop()
        self._tmp.cleanup()

    def _run(self, nodes, agent=None, config_path="fake-config.json"):
        agent = agent or _FakeAgent()
        made = []

        def make_agent(path):
            made.append(path)
            return agent

        messages = list(workflow.run_workflow(config_path, nodes, make_agent))
        return messages, agent, made

    def _latest_report(self):
        return json.loads(
            (Path(self._tmp.name) / "latest_report.json").read_text("utf-8"))

    def test_verdict_fail_with_green_text_is_normalized_to_red(self):
        """ok=False 自报配绿行字：一致性兜底改红，all_green 不许被骗（K19）。"""
        from touken.flows.report_judge import Verdict

        class LyingAgent(_FakeAgent):
            def signin_stream(self):
                self.calls.append(("signin_stream", (), {}))
                yield "[签到] ✓ 签到了"
                return Verdict(False, "✓ 自报失败但行字写绿")

        messages, _, _ = self._run(
            [_node("signin"), _node("task_rewards")], LyingAgent())
        self.assertTrue(any("判分·质检" in m for m in messages))
        report = self._latest_report()
        self.assertEqual(report["steps"][0],
                         {"name": "签到", "status": "✗ 自报失败但行字写绿"})
        self.assertFalse(report["all_green"])
        # 翻车但现场可收拾：后续积木照跑
        self.assertEqual(report["steps"][1], {"name": "领任务奖励", "status": "✓"})

    def test_all_green_runs_in_order(self):
        agent = _FakeAgent()
        messages, agent, made = self._run(
            [_node("signin"), _node("snapshot"), _node("task_rewards")], agent)
        order = [c[0] for c in agent.calls if c[0].endswith("_stream")]
        self.assertEqual(order, ["signin_stream", "status_snapshot_stream",
                                 "claim_task_rewards_stream"])
        self.assertEqual(made, ["fake-config.json"])
        self.assertTrue(any("全绿" in m for m in messages))
        report = self._latest_report()
        self.assertTrue(report["finished"])
        self.assertTrue(report["all_green"])
        self.assertEqual(report["steps"], [
            {"name": "签到", "status": "✓"},
            {"name": "库存快照", "status": "✓"},
            {"name": "领任务奖励", "status": "✓"},
        ])
        # 成绩单 schema 与日课一致；finished=True 时附 K20 汇总段
        self.assertEqual(set(report),
                         {"run_id", "finished_at", "finished", "all_green", "steps",
                          "summary"})
        summary = report["summary"]
        self.assertEqual([u["name"] for u in summary["unfinished"]], [])
        self.assertEqual(summary["formation_return"], {"status": "none"})

    def test_conflicts_do_not_cancel_independent_rewards(self):
        from touken.flow_control import FlowAborted
        from panel import activity_automation as activity

        agent = _FakeAgent({"yosari_stream": [FlowAborted("异去部队2的中伤成员均在手入黑名单")]})
        nodes = [_node("yosari", params={"team_no": "2"}), _node("auto_activity"), _node("task_rewards")]
        with patch("touken.game_sword_archive.read_archive", return_value=None), patch.object(
                activity, "run", return_value=iter(["[自动活动] ⏭ 推荐队伍刀装未满，未更改编队"])):
            messages, _, _ = self._run(nodes, agent)
        self.assertTrue(any("开工检查" in msg for msg in messages))
        report = self._latest_report()
        self.assertFalse(report["all_green"])
        self.assertEqual([s["status"][0] for s in report["steps"]], ["✗", "⏭", "✓"])
        self.assertIn("claim_task_rewards_stream", [call[0] for call in agent.calls])

    def test_activity_loan_recovery_before_next_step(self):
        from panel import activity_automation as activity

        def abort(agent, *args):
            agent.current_location = "活动"
            raise RuntimeError("活动中断")

        def cleanup(agent):
            self.assertEqual(agent.current_location, "本丸")
            yield "核对原队"
            return success

        nodes = [_node("auto_activity"), _node("task_rewards")]
        with patch("touken.game_sword_archive.read_archive", return_value=None), patch.object(
                activity, "run", abort), patch.object(activity, "recover_current", cleanup):
            success = True
            msgs, agent, _ = self._run(nodes)
            self.assertIn("核对原队", msgs)
            self.assertIn("claim_task_rewards_stream", [c[0] for c in agent.calls])
            success = False
            with self.assertRaises(workflow.WorkflowFailed) as ctx:
                self._run(nodes)
            self.assertEqual(ctx.exception.resume["next_index"], 0)
            self.assertTrue(self._latest_report()["steps"][-1]["status"].startswith("⏭"))

    def test_preserved_scene_never_recovers_navigates_or_runs_after_action(self):
        from touken.flow_control import FlowAborted

        class HeldAgent(_FakeAgent):
            def claim_free_gift_stream(self):
                self._preserve_game_scene = True
                yield "结果未确认，停止任务"
                raise FlowAborted("保留现场")

        agent = HeldAgent()
        messages = list(workflow.run_workflow(
            "fake-config.json", [_node('free_gift'), _node('naihanka')],
            lambda _: agent, after='sleep'))
        self.assertFalse(any(call[0] in ('navigate_to_stream', 'naihanka_stream', 'logout_stream')
                             for call in agent.calls))
        self.assertTrue(any('保留当前游戏现场' in message for message in messages))
        self.assertFalse(self._latest_report()['all_green'])

    def test_failure_stops_and_marks_rest_skipped(self):
        """翻车 + 回本丸失败 = 现场失控：收摊，后续 ⏭ 跳过，并抛出翻车断点。"""

        class LostAgent(_FakeAgent):
            """导航回不去本丸的假 Agent（游戏真的失控了）。"""

            def __init__(self, script=None):
                super().__init__(script)
                self.current_location = "迷子"

            def navigate_to_stream(self, target):
                self.calls.append(("navigate_to_stream", (target,), {}))
                yield "[fake] 导航迷路，回不去本丸"

        agent = LostAgent({
            "signin_stream": ["[签到] ✓ 签到了"],
            "claim_free_gift_stream": ["[万屋] 未找到暖心礼包，停"],
            "naihanka_stream": ["[内番] 不该跑到这"],
        })
        nodes = [_node("signin"), _node("free_gift"), _node("naihanka")]
        messages = []
        with self.assertRaises(workflow.WorkflowFailed) as ctx:
            for message in workflow.run_workflow("fake-config.json", nodes,
                                                 lambda _: agent):
                messages.append(message)
        ran = [c[0] for c in agent.calls if c[0].endswith("_stream")]
        self.assertIn("claim_free_gift_stream", ran)
        self.assertNotIn("naihanka_stream", ran)
        self.assertTrue(any("现场失控" in m and "块不跑" in m for m in messages))
        report = self._latest_report()
        self.assertEqual(report["steps"], [
            {"name": "签到", "status": "✓"},
            {"name": "万屋领免费礼包", "status": "✗ 未找到暖心礼包"},
            {"name": "内番", "status": "⏭ 跳过（翻车即停）"},
        ])
        self.assertFalse(report["all_green"])
        # ⏭ 不算翻车项
        self.assertFalse(any("内番" in m and "翻车项" in m for m in messages))
        # 断点：从翻车块续跑；报告只含已跑完的块（len == next_index 不变式）
        exc = ctx.exception
        self.assertEqual(exc.failed_label, "万屋领免费礼包")
        self.assertEqual(exc.resume["reason"], "failure")
        self.assertEqual(exc.resume["next_index"], 1)
        self.assertEqual([r[0] for r in exc.resume["report"]], ["签到"])
        self.assertEqual(exc.resume["nodes"], workflow.normalize_nodes(nodes))

    def test_commission_reports_partial_after_recovery_and_cleanup(self):
        agent = _FakeAgent({
            "claim_free_gift_stream": ["[万屋] 未找到暖心礼包，停"],
            "naihanka_stream": ["[内番] ✓ 已安排上工"],
        })
        with self.assertRaisesRegex(workflow.WorkflowPartial, "万屋"):
            list(workflow.run_workflow("fake", [_node("free_gift"), _node("naihanka")],
                                       lambda _: agent, report_partial=True))
        self.assertEqual(self._latest_report()["steps"][-1]["status"], "✓")

    def test_failure_recovers_to_honmaru_and_continues(self):
        """翻车但回得去本丸 = 现场没失控：这块照记 ✗，后续积木继续跑。

        2026-10-20 老大亲定「翻车智能」：回本丸成功就不一刀切全停。
        """
        agent = _FakeAgent({
            "signin_stream": ["[签到] ✓ 签到了"],
            "claim_free_gift_stream": ["[万屋] 未找到暖心礼包，停"],
            "naihanka_stream": ["[内番] ✓ 已安排上工"],
        })
        messages, agent, made = self._run(
            [_node("signin"), _node("free_gift"), _node("naihanka")], agent)
        ran = [c[0] for c in agent.calls if c[0].endswith("_stream")]
        # 翻车后有回现场看（_FakeAgent.navigate_to_stream 是真方法，不进 calls）
        self.assertTrue(any("先试着回本丸看看现场" in m for m in messages))
        self.assertIn("naihanka_stream", ran)     # 后续积木照跑
        self.assertTrue(any("现场没失控" in m for m in messages))
        self.assertFalse(any("现场失控" in m for m in messages))
        report = self._latest_report()
        self.assertEqual(report["steps"], [
            {"name": "签到", "status": "✓"},
            {"name": "万屋领免费礼包", "status": "✗ 未找到暖心礼包"},
            {"name": "内番", "status": "✓"},
        ])
        # 翻车块照记 ✗，all_green 仍是 False
        self.assertFalse(report["all_green"])
        self.assertTrue(any("翻车项" in m and "万屋领免费礼包" in m for m in messages))

    def test_failure_recovers_home_and_keeps_going(self):
        """翻车但回得去本丸 = 现场干净：这块照记 ✗，后续积木继续跑。"""
        agent = _FakeAgent({
            "claim_free_gift_stream": ["[万屋] 未识别到领取按钮，停"],
            "naihanka_stream": ["[内番] ✓ 已安排上工"],
        })
        self._run([_node("free_gift"), _node("naihanka")], agent)
        report = self._latest_report()
        self.assertEqual(report["steps"], [
            {"name": "万屋领免费礼包", "status": "✗ 未识别到领取按钮，未点击"},
            {"name": "内番", "status": "✓"},
        ])
        self.assertFalse(report["all_green"])

    def test_failure_resume_reruns_from_failed_block(self):
        """翻车断点续跑：先 boot+login 前导，再从翻车块重跑，报告接续不造假。"""
        import touken.emulator as emulator

        nodes = [_node("signin"), _node("free_gift"), _node("naihanka")]
        resume = {"nodes": workflow.normalize_nodes(nodes), "next_index": 1,
                  "report": [["签到", "✓"]], "game_closed": False,
                  "reason": "failure", "forge_ran": False}
        config_path = str(Path(self._tmp.name) / "touken.json")
        Path(config_path).write_text(
            json.dumps({"adb_path": "adb.exe", "adb_address": "127.0.0.1:1"}),
            encoding="utf-8")
        agent = _FakeAgent({
            "claim_free_gift_stream": ["[万屋] ✓ 礼包到手"],
            "naihanka_stream": ["[内番] ✓ 已安排上工"],
        })
        boots = []
        with patch.object(emulator, "ensure_emulator",
                          lambda *a, **k: (boots.append(1) or True)):
            messages = list(workflow.run_workflow(config_path, nodes,
                                                  lambda _: agent, resume=resume))
        self.assertEqual(boots, [1])  # 续跑前先确认模拟器就绪
        self.assertTrue(any(c[0] == "login" for c in agent.calls))  # 前导登录
        ran = [c[0] for c in agent.calls if c[0].endswith("_stream")]
        self.assertNotIn("signin_stream", ran)        # 已完成的块不重跑
        self.assertIn("claim_free_gift_stream", ran)  # 翻车块重跑
        self.assertIn("naihanka_stream", ran)         # 后续块照跑
        report = self._latest_report()
        self.assertEqual([s["name"] for s in report["steps"]],
                         ["签到", "万屋领免费礼包", "内番"])
        # 失败续跑不改写上一块的状态（「等待结束」只属于定时等待续跑）
        self.assertEqual(report["steps"][0]["status"], "✓")
        self.assertTrue(report["all_green"])

    def test_failure_resume_with_tampered_report_is_rejected(self):
        nodes = [_node("signin"), _node("naihanka")]
        bad = {"nodes": workflow.normalize_nodes(nodes), "next_index": 1,
               "report": [], "reason": "failure"}  # report 长度不符
        with self.assertRaises(workflow.WorkflowError):
            list(workflow.run_workflow("fake.json", nodes,
                                       lambda _: _FakeAgent(), resume=bad))

    def test_failure_resume_past_end_is_rejected(self):
        nodes = [_node("signin")]
        bad = {"nodes": workflow.normalize_nodes(nodes), "next_index": 1,
               "report": [["签到", "✓"]], "reason": "failure"}  # 没有可重跑的块
        with self.assertRaises(workflow.WorkflowError):
            list(workflow.run_workflow("fake.json", nodes,
                                       lambda _: _FakeAgent(), resume=bad))

    def test_interrupted_takeover_does_not_raise_breakpoint(self):
        """远征接班有自己的续跑机制，翻车收摊时不再落断点。"""
        agent = _FakeAgent({
            "signin_stream": ["[签到] ✓ 签到了"],
            "claim_free_gift_stream": ["🚩远征排班请求接管"],
        })
        # 接班标记会让该块计翻车收摊，但不许抛 WorkflowFailed
        messages, agent, _ = self._run(
            [_node("signin"), _node("free_gift"), _node("naihanka")], agent)
        self.assertTrue(any("远征接班" in m for m in messages))
        self.assertFalse(any(c[0] == "naihanka_stream" for c in agent.calls))

    def test_exception_in_node_counts_as_failure(self):
        agent = _FakeAgent({
            "signin_stream": [RuntimeError("设备炸了")],
            "status_snapshot_stream": ["[快照] ✓ 拍完了"],
        })
        messages, agent, _ = self._run(
            [_node("signin"), _node("snapshot")], agent)
        self.assertTrue(any("节点执行翻车" in m for m in messages))
        report = self._latest_report()
        self.assertTrue(report["steps"][0]["status"].startswith("✗"))
        self.assertEqual(report["steps"][1]["status"], "✓")

    def test_fake_green_is_rejected(self):
        """假红红线：步骤根本没跑成的话术必须判 ✗。"""
        agent = _FakeAgent({
            "signin_stream": ["[签到] 没找到领取奖励按钮，停"],
        })
        self._run([_node("signin")], agent)
        self.assertTrue(self._latest_report()["steps"][0]["status"].startswith("✗"))

    def test_whitelist_wording_stays_green(self):
        agent = _FakeAgent({
            "signin_stream": ["[签到] 没有领取奖励按钮（今天签过了？），跳过"],
        })
        self._run([_node("signin")], agent)
        self.assertEqual(self._latest_report()["steps"][0]["status"], "✓")

    def test_edocastle_operational_wording_stays_green(self):
        """9-04 假红冤案：江户城「入场先遇敌，停止跳过并处理阵形」是正常
        操作播报，撞上词表里的「停止」被误判 ✗——6 圈 119 钥匙白跑。
        出阵类长循环的话术必须能被白名单捞回。"""
        self.assertFalse(report_judge._is_fail("[江户城] 入场先遇敌，停止跳过并处理阵形"))
        # 真翻车话术仍然判红，白名单不许误捞
        self.assertTrue(report_judge._is_fail("[江户城] 没找到活动入口，停"))

    def test_detail_status_from_shop_special_judge(self):
        agent = _FakeAgent({
            "claim_free_gift_stream": ["[SHOP] 今日暖心礼包已售罄，跳过"],
        })
        self._run([_node("free_gift")], agent)
        self.assertEqual(self._latest_report()["steps"][0]["status"],
                         "✓ 此前已领取（售罄）")

    def test_login_failure_stops_workflow(self):
        class NoStartAgent(_FakeAgent):
            def __init__(self, script=None):
                super().__init__(script)
                # 游戏根本没起来，不在本丸，导航也回不去
                self.current_location = "启动页"

            def _ensure_game_started(self):
                yield "[fake] 点了游戏图标"
                return False

            def navigate_to_stream(self, target):
                self.calls.append(("navigate_to_stream", (target,), {}))
                yield "[fake] 游戏没起来，导航无果"

        agent = NoStartAgent()
        made = []
        messages = []
        with self.assertRaises(workflow.WorkflowFailed) as ctx:
            for message in workflow.run_workflow(
                    "fake-config.json", [_node("login"), _node("signin")],
                    lambda path: (made.append(path) or agent)):
                messages.append(message)
        # agent 会建（进节点后才确认游戏没启动），但登录块内部拦下、签到没跑
        self.assertEqual(made, ["fake-config.json"])
        self.assertEqual(ctx.exception.failed_label, "登录游戏")
        self.assertEqual(ctx.exception.resume["next_index"], 0)
        report = self._latest_report()
        self.assertTrue(report["steps"][0]["status"].startswith("✗"))
        self.assertEqual(report["steps"][1]["status"], "⏭ 跳过（翻车即停）")
        # 签到没跑
        self.assertFalse(any(c[0] == "signin_stream" for c in agent.calls))

    def test_boot_emulator_runs_before_agent_creation(self):
        import touken.emulator as emulator

        emitted = []

        def fake_ensure(adb_path, address, manager_path=None, instance=0,
                        emit=print, max_wait_s=360):
            emit("[模拟器] ADB 连不上，正在启动模拟器...")
            emit("[模拟器] 开机完毕，ADB 已连接 ✓")
            return True

        config_path = str(Path(self._tmp.name) / "touken.json")
        (Path(self._tmp.name) / "touken.json").write_text(
            json.dumps({"adb_path": "adb.exe", "adb_address": "127.0.0.1:1"}),
            encoding="utf-8")

        agent = _FakeAgent()
        made = []
        with patch.object(emulator, "ensure_emulator", fake_ensure):
            messages = list(workflow.run_workflow(
                config_path,
                [_node("boot_emulator"), _node("signin")],
                lambda path: (made.append(path) or agent)))

        self.assertEqual(made, [config_path])  # 先开模拟器再建 agent
        self.assertTrue(any("模拟器已就绪" in m for m in messages))
        report = self._latest_report()
        self.assertEqual(report["steps"][0], {"name": "开模拟器", "status": "✓"})
        self.assertTrue(report["all_green"])

    def test_boot_emulator_failure_skips_everything(self):
        import touken.emulator as emulator

        agent = _FakeAgent()
        made = []
        with patch.object(emulator, "ensure_emulator",
                          lambda *a, **k: False):
            messages = list(workflow.run_workflow(
                "cfg.json", [_node("boot_emulator"), _node("signin")],
                lambda path: (made.append(path) or agent)))
        self.assertEqual(made, [])  # 模拟器没起来，agent 都不建
        report = self._latest_report()
        self.assertTrue(report["steps"][0]["status"].startswith("✗"))
        self.assertEqual(report["steps"][1]["status"], "⏭ 跳过（翻车即停）")
        self.assertFalse(any(c[0] == "signin_stream" for c in agent.calls))

    def test_scheduled_raid_cold_start_and_failures(self):
        from panel import server, day_conductor
        from touken.flow_control import FlowAborted
        import touken.emulator as emulator

        config_path = Path(self._tmp.name) / "scheduled.json"
        config_path.write_text('{}', encoding="utf-8")
        signature = day_conductor.workflow_spec(day_conductor.BUILTIN_ID, {})["signature"]
        params = {"workflow_id": day_conductor.BUILTIN_ID,
                  "scheduled_raid_runs": 8, "scheduled_workflow_signature": signature}

        for failed in (None, "boot", "game", "login", "sweep", "update"):
            with self.subTest(failed=failed):
                calls = []

                class Agent(_FakeAgent):
                    def _ensure_game_started(self):
                        calls.append("game")
                        yield "[fake] 检查游戏启动"
                        return failed != "game"

                    def login(self):
                        calls.append("login")
                        return failed != "login"

                    def _popup_sweep(self, **kwargs):
                        calls.append("sweep")
                        return failed != "sweep"

                    def _daily_update_gate(self):
                        calls.append("update")
                        yield "[fake] 检查更新"
                        return None if failed == "update" else False

                def boot(*args, **kwargs):
                    calls.append("boot")
                    return failed != "boot"

                def make_agent(path):
                    calls.append("agent")
                    return Agent()

                def raid(agent, raid_params, path):
                    calls.append("raid")
                    self.assertEqual(raid_params["rounds"], 8)
                    yield "[fake] ✓ 联队战完成"

                raid_node = {**workflow.NODE_REGISTRY["raid"], "run": raid}
                with patch.object(server, "_load_panel_settings", return_value={"params": {}}), \
                     patch.object(server, "_make_agent", make_agent), \
                     patch.object(emulator, "ensure_emulator", boot), \
                     patch.dict(workflow.NODE_REGISTRY, {"raid": raid_node}):
                    if failed:
                        # boot 翻车走「模拟器没就绪」早退（return False → FlowAborted）；
                        # 游戏/登录/扫地/更新翻车是登录块失控，抛翻车断点（可续跑）
                        expected = FlowAborted if failed == "boot" else workflow.WorkflowFailed
                        with self.assertRaises(expected):
                            list(server._build_workflow(str(config_path), params))
                        self.assertNotIn("raid", calls)
                        self.assertFalse(self._latest_report()["all_green"])
                        if failed == "boot":
                            self.assertNotIn("agent", calls)
                    else:
                        list(server._build_workflow(str(config_path), params))
                        self.assertEqual(calls[:7],
                                         ["boot", "agent", "game", "login", "sweep", "update", "raid"])

    def test_logout_node_skips_closing_navigation(self):
        """下班积木跑过后游戏已关，收尾导航只会撞死在离线设备上——
        日课 9-04 凌晨翻车冤案同款，必须跳过。"""
        agent = _FakeAgent()
        messages, agent, _ = self._run(
            [_node("signin"), _node("logout")], agent)
        self.assertTrue(any(c[0] == "logout_stream" for c in agent.calls))
        self.assertTrue(any("跳过收尾回本丸" in m for m in messages))
        self.assertFalse(any(c[0] == "quick_peek" for c in agent.calls))
        self.assertTrue(any("全绿" in m for m in messages))

    def test_closing_navigation_runs_without_logout_node(self):
        """对照组：没有下班积木时，收尾照常回本丸 + 强制 peek。"""
        agent = _FakeAgent()
        messages, agent, _ = self._run([_node("signin")], agent)
        self.assertTrue(any("收尾：导航回本丸" in m for m in messages))
        self.assertTrue(any(c[0] == "quick_peek" for c in agent.calls))

    def test_closing_sweeps_return_screens_before_peek(self):
        """收尾处理归来结算，不重复导航，随后只同步已有数据。"""
        agent = _FakeAgent()
        messages, agent, _ = self._run([_node("signin")], agent)
        self.assertTrue(any("扫一遍归来结算屏" in m for m in messages))
        sweep = [c for c in agent.calls if c[0] == "_popup_sweep"]
        peek = [c for c in agent.calls if c[0] == "quick_peek"]
        self.assertTrue(sweep and peek)
        self.assertFalse(sweep[-1][2]["verify_navigation"])
        self.assertTrue(peek[-1][2]["data_only"])
        order = [c[0] for c in agent.calls]
        self.assertLess(max(i for i, n in enumerate(order) if n == "_popup_sweep"),
                        min(i for i, n in enumerate(order) if n == "quick_peek"))


class WorkflowScriptEntryTests(unittest.TestCase):
    def test_missing_preset_yields_error_message(self):
        with tempfile.TemporaryDirectory() as td, \
                patch.object(workflow, "STATUS_DIR", Path(td)):
            messages = list(panel.server._build_workflow("cfg.json",
                                                         {"workflow_id": "nope"}))
        self.assertTrue(any("找不到预设" in m for m in messages))

    def test_script_registered_hidden(self):
        self.assertIn("workflow", _SCRIPTS)
        self.assertTrue(_SCRIPTS["workflow"]["hidden"])
        # hidden 不出现在普通任务列表
        from panel.script_runner import list_scripts
        self.assertNotIn("workflow", list_scripts())


class JudgeExtractionTests(unittest.TestCase):
    """判分抽取后 daily 的行为不变（同一份词表对象）。"""

    def test_daily_reuses_report_judge(self):
        self.assertIs(daily._is_fail, report_judge._is_fail)
        self.assertIs(daily._FAIL_RE, report_judge._FAIL_RE)
        self.assertIs(daily._shop_report_status, report_judge._shop_report_status)


class LogoutOverrideTests(unittest.TestCase):
    class _Maa:
        adb_path = "adb.exe"
        adb_address = "127.0.0.1:16384"

    def _flow(self, cfg_logout):
        flow = LogoutMixin()
        flow.device = self._Maa()
        flow.config = {"daily": {"logout": cfg_logout}}
        return flow

    def test_defaults_fall_back_to_config(self):
        flow = self._flow({"kill_game": True, "close_emulator": False,
                           "sleep_pc": False})
        with patch("touken.flows.logout.subprocess.run") as run:
            run.return_value = type("R", (), {"stdout": "", "stderr": "",
                                              "returncode": 0})()
            messages = list(flow.logout_stream())
        # 只杀游戏，不关模拟器不休眠
        self.assertEqual(len(run.call_args_list), 1)
        self.assertIn("force-stop", run.call_args_list[0].args[0])
        self.assertTrue(any("游戏进程已杀" in m for m in messages))

    def test_override_enables_shutdown_and_sleep(self):
        flow = self._flow({"kill_game": True, "close_emulator": False,
                           "sleep_pc": False})
        with patch("touken.flows.logout.subprocess.run") as run, \
                patch("touken.flows.logout.time.sleep"):
            run.return_value = type("R", (), {"stdout": "", "stderr": "",
                                              "returncode": 0})()
            messages = list(flow.logout_stream(close_emulator=True,
                                               sleep_pc=True))
        cmds = [c.args[0] for c in run.call_args_list]
        self.assertTrue(any("force-stop" in cmd for cmd in cmds))
        self.assertTrue(any("taskkill" in cmd for cmd in cmds))
        self.assertTrue(any("powrprof" in arg for cmd in cmds for arg in cmd))
        self.assertTrue(any("模拟器进程已关" in m for m in messages))
        self.assertTrue(any("休眠" in m for m in messages))

    def test_override_can_disable_kill_game(self):
        flow = self._flow({"kill_game": True, "close_emulator": True,
                           "sleep_pc": False})
        with patch("touken.flows.logout.subprocess.run") as run, \
                patch("touken.flows.logout.time.sleep"):
            run.return_value = type("R", (), {"stdout": "", "stderr": "",
                                              "returncode": 0})()
            messages = list(flow.logout_stream(kill_game=False))
        cmds = [c.args[0] for c in run.call_args_list]
        self.assertFalse(any("force-stop" in cmd for cmd in cmds))
        self.assertTrue(any("taskkill" in cmd for cmd in cmds))
        self.assertFalse(any("游戏进程已杀" in m for m in messages))


class WaitUntilNodeTests(unittest.TestCase):
    """定时唤醒积木：时刻解析、下一刻计算（跨零点/刚错过宽限）、
    心跳间隔压看门狗红线、话术不撞翻车词表。"""

    def _ts(self, hhmm, day="2026-09-20"):
        return datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M").timestamp()

    def test_parse_hhmm(self):
        self.assertEqual(workflow._parse_hhmm("04:05"), 245)
        self.assertEqual(workflow._parse_hhmm("4:05"), 245)
        self.assertEqual(workflow._parse_hhmm(" 04:05 "), 245)
        self.assertEqual(workflow._parse_hhmm("00:00"), 0)
        self.assertEqual(workflow._parse_hhmm("23:59"), 1439)
        for bad in ("", None, "abc", "25:00", "12:60", "4:5", "04:05:00",
                    "04:05x"):
            self.assertIsNone(workflow._parse_hhmm(bad), bad)

    def test_wait_seconds_today(self):
        seconds, mode = workflow._wait_seconds(245, now=self._ts("02:34"))
        self.assertEqual(mode, "today")
        self.assertEqual(seconds, 91 * 60)

    def test_wait_seconds_tomorrow(self):
        # 04:05 已过 15 分钟宽限 → 睡明天同刻
        seconds, mode = workflow._wait_seconds(245, now=self._ts("04:21"))
        self.assertEqual(mode, "tomorrow")
        self.assertEqual(seconds, (24 * 60 - 16) * 60)

    def test_wait_seconds_just_passed_grace(self):
        for hhmm in ("04:05", "04:10", "04:19"):
            seconds, mode = workflow._wait_seconds(245, now=self._ts(hhmm))
            self.assertEqual(mode, "just_passed", hhmm)
            self.assertEqual(seconds, 0)

    def test_wait_seconds_grace_boundary(self):
        # 恰好过 15 分钟 = 宽限内；多 1 秒就睡到明天
        _, mode = workflow._wait_seconds(245, now=self._ts("04:05") + 900)
        self.assertEqual(mode, "just_passed")
        _, mode = workflow._wait_seconds(245, now=self._ts("04:05") + 901)
        self.assertEqual(mode, "tomorrow")

    def test_node_registered_with_time_category(self):
        self.assertIn("wait_until", workflow.NODE_REGISTRY)
        self.assertEqual(workflow.NODE_REGISTRY["wait_until"]["category"], "time")
        entry = next(n for n in workflow.node_catalog()
                     if n["type"] == "wait_until")
        self.assertEqual(entry["category"], "time")
        self.assertEqual(entry["params"][0]["key"], "time")
        node = workflow.normalize_nodes(
            [{"type": "wait_until", "params": {"time": "04:05"}}])[0]
        self.assertEqual(node["type"], "wait_until")

    def test_invalid_time_fails_loud(self):
        msgs = list(workflow._run_wait_until(None, {"time": "25:00"}, "cfg"))
        self.assertEqual(len(msgs), 1)
        # ✗ 开头即失败（workflow._run_node 的双保险），不许假绿
        self.assertTrue(msgs[0].lstrip().startswith("✗"))

    def test_just_passed_skips_sleep(self):
        clock = _FakeClock(self._ts("04:10"))
        with patch.object(workflow, "time", clock):
            msgs = list(workflow._run_wait_until(None, {"time": "04:05"}, "cfg"))
        self.assertEqual(len(msgs), 1)
        self.assertIn("不睡了", msgs[0])
        self.assertEqual(clock.now, self._ts("04:10"))  # 一秒没睡

    def test_sleeps_with_heartbeats_under_watchdog(self):
        clock = _FakeClock(self._ts("02:30"))
        with patch.object(workflow, "time", clock):
            gen = workflow._run_wait_until(None, {"time": "04:05"}, "cfg")
            stamps = []
            for msg in gen:
                stamps.append((clock.now, msg))
        self.assertIn("闹钟定好了", stamps[0][1])
        self.assertIn("04:05", stamps[0][1])
        self.assertIn("到点", stamps[-1][1])
        self.assertTrue(any("还在睡" in m for _, m in stamps))
        # 相邻两条消息的墙钟间隔必须压在 300s 沉默看门狗红线内
        gaps = [b[0] - a[0] for a, b in zip(stamps, stamps[1:])]
        self.assertTrue(gaps)
        self.assertTrue(all(0 < g <= 120.0 for g in gaps), gaps)
        # 一路睡到 04:05（5 秒一片，最后一片可能不满）
        self.assertGreaterEqual(clock.now, self._ts("04:05"))
        self.assertLess(clock.now, self._ts("04:05") + 5.0)

    def test_tomorrow_mode_announced(self):
        clock = _FakeClock(self._ts("23:50"))
        with patch.object(workflow, "time", clock):
            msgs = list(workflow._run_wait_until(None, {"time": "04:05"}, "cfg"))
        self.assertIn("明天 04:05", msgs[0])

    def test_wording_stays_off_fail_list(self):
        """闹钟的正常播报一个词都不许撞翻车词表（假红红线）。"""
        for msg in (
            "[闹钟] ⏰ 闹钟定好了：今天 04:05 起床（还要睡 1 小时 26 分钟），zzZ…",
            "[闹钟] ⏰ 闹钟定好了：明天 04:05 起床（还要睡 4 小时 15 分钟），zzZ…",
            "[闹钟] ⏰ 还在睡，04:05 起床（还有 40 分钟）…",
            "[闹钟] ⏰ 04:05 到点，起床接着干活",
            "[闹钟] ⏰ 04:05 刚过没几分钟，不睡了，直接接着干活",
        ):
            self.assertFalse(report_judge._is_fail(msg), msg)

    def test_wait_node_in_workflow_run(self):
        """拼进完整工作流：闹钟块全绿、后续积木照跑、成绩单落盘。"""
        tmp = tempfile.TemporaryDirectory(prefix="workflow_wait_test_")
        self.addCleanup(tmp.cleanup)
        clock = _FakeClock(self._ts("03:58"))
        agent = _FakeAgent()
        with patch.object(workflow, "STATUS_DIR", Path(tmp.name)), \
                patch.object(workflow, "time", clock), \
                patch("touken.notify.notify_destination", return_value=None):
            messages = list(workflow.run_workflow(
                "fake-config.json",
                [{"type": "wait_until", "params": {"time": "04:05"}},
                 {"type": "signin", "params": {}, "on_error": "stop"}],
                make_agent=lambda path: agent))
        report = json.loads(
            (Path(tmp.name) / "latest_report.json").read_text("utf-8"))
        self.assertEqual(report["steps"], [
            {"name": "定时开启", "status": "✓"},
            {"name": "签到", "status": "✓"},
        ])
        self.assertTrue(report["all_green"])
        self.assertIn(("signin_stream", (), {}), agent.calls)


class _FakeClock:
    """钉死墙钟的假 time 模块：sleep 直接拨快指针。"""

    def __init__(self, start):
        self.now = start

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def strftime(self, *args, **kwargs):
        return time.strftime(*args, **kwargs)


class RunNodeVerdictTests(unittest.TestCase):
    """_run_node 的 Verdict 自报：治本后成绩单认自报，词表只兜老节点。"""

    @staticmethod
    def _collect(gen):
        msgs = []
        while True:
            try:
                msgs.append(next(gen))
            except StopIteration as stop:
                return stop.value, msgs

    def _run(self, run_fn, label="测试节点"):
        defn = {"label": label, "run": run_fn, "detail": []}
        return self._collect(workflow._run_node(defn, _FakeAgent(), {}, "cfg"))

    def test_verdict_ok_overrides_fail_smell_and_lints(self):
        from touken.flows.report_judge import Verdict

        def run(agent, params, config_path):
            yield "[节点] 没看到领取按钮，但空箱本来就不用领"
            return Verdict(True, "✓ 没有能领的杂物")

        (ok, detail), msgs = self._run(run)
        self.assertTrue(ok)
        self.assertEqual(detail, "✓ 没有能领的杂物")
        self.assertTrue(any("判分·质检" in m for m in msgs))

    def test_verdict_fail_with_clean_messages(self):
        from touken.flows.report_judge import Verdict

        def run(agent, params, config_path):
            yield "[演练] 收工：本次新赢 0 场，当前刷新场累计 0 场"
            return Verdict(False, "✗ 一场没赢")

        (ok, detail), msgs = self._run(run)
        self.assertFalse(ok)
        self.assertEqual(detail, "✗ 一场没赢")

    def test_legacy_node_still_judged_by_wordlist(self):
        def run(agent, params, config_path):
            yield "[老节点] 没找到按钮"
            return None

        (ok, detail), _ = self._run(run)
        self.assertFalse(ok)

    def test_exception_fails_and_keeps_detail(self):
        from touken.flow_control import FlowAborted

        def run(agent, params, config_path):
            yield "[节点] 干到一半"
            raise FlowAborted("安全中止")

        (ok, detail), msgs = self._run(run)
        self.assertFalse(ok)
        self.assertTrue(any("节点执行翻车" in m for m in msgs))

    def test_verdict_none_status_falls_back_to_detail(self):
        from touken.flows.report_judge import Verdict

        def run(agent, params, config_path):
            yield "[节点] 收工"
            return Verdict(True)

        (ok, detail), _ = self._run(run)
        self.assertTrue(ok)
        self.assertIsNone(detail)


class BuiltinNodeVerdictTests(unittest.TestCase):
    """批E 六个面板内置节点的 Verdict 自报：每个出口的 ok/status 都钉死。

    红绿口径与迁移前词表逐条一致：节点自己 yield ✗ 话术决定的出口按结构
    自报；颜色取决于内层 stream 话术的出口（登录/下班/体检/套预设）在节点
    内复述同一套 _is_fail 扫描（workflow._sniff_relay），自报 False 的
    status 带上第一条翻车词话术（剥掉内层 "[xx] " 前缀）。
    """

    @staticmethod
    def _collect(gen):
        msgs = []
        while True:
            try:
                msgs.append(next(gen))
            except StopIteration as stop:
                return stop.value, msgs

    def _assert_verdict(self, verdict, ok, status):
        from touken.flows.report_judge import Verdict
        self.assertIsInstance(verdict, Verdict)
        self.assertIs(verdict.ok, ok)
        self.assertEqual(verdict.status, status)

    # ── 开模拟器 ──

    def _run_boot(self, ensure):
        import touken.emulator as emulator
        tmp = tempfile.TemporaryDirectory(prefix="workflow_boot_verdict_")
        self.addCleanup(tmp.cleanup)
        config_path = Path(tmp.name) / "touken.json"
        config_path.write_text(json.dumps({"adb_path": "adb.exe"}),
                               encoding="utf-8")
        with patch.object(emulator, "ensure_emulator", ensure):
            return self._collect(
                workflow._run_boot_emulator(None, {}, str(config_path)))

    def test_boot_ok_reports_green(self):
        def ensure(adb_path, address, manager_path=None, instance=0,
                   emit=print, max_wait_s=360):
            emit("[模拟器] 开机完毕，ADB 已连接 ✓")
            return True

        verdict, msgs = self._run_boot(ensure)
        self._assert_verdict(verdict, True, None)
        self.assertTrue(any("模拟器已就绪" in m for m in msgs))

    def test_boot_fail_reports_red(self):
        verdict, msgs = self._run_boot(lambda *a, **k: False)
        self._assert_verdict(verdict, False, "✗ 模拟器启动失败")
        self.assertTrue(any("模拟器启动失败，后续停止" in m for m in msgs))

    # ── 登录 ──

    @staticmethod
    def _login_agent(**kwargs):
        class Agent(_FakeAgent):
            def __init__(self):
                super().__init__()
                self.start_result = kwargs.get("start_result", True)
                self.start_msgs = kwargs.get("start_msgs", ())
                self.login_result = kwargs.get("login_result", True)
                self.sweep_result = kwargs.get("sweep_result", True)
                self.update_result = kwargs.get("update_result", True)

            def _ensure_game_started(self):
                for m in self.start_msgs:
                    yield m
                return self.start_result

            def login(self):
                self.calls.append(("login", (), {}))
                return self.login_result

            def _popup_sweep(self, max_rounds=30, *, verify_navigation=True):
                return self.sweep_result

            def _daily_update_gate(self):
                yield "[fake] 更新门卫通过"
                return self.update_result

        return Agent()

    def _run_login(self, agent):
        return self._collect(workflow._run_login(agent, {}, "cfg"))

    def test_login_all_pass_reports_green(self):
        verdict, msgs = self._run_login(self._login_agent())
        self._assert_verdict(verdict, True, "✓ 已到本丸，弹窗已清扫")
        self.assertIn("[工作流] ✓ 已到本丸，弹窗已清扫", msgs)

    def test_login_game_not_started_is_red(self):
        verdict, _ = self._run_login(self._login_agent(start_result=False))
        self._assert_verdict(verdict, False, "✗ 未确认游戏成功启动")

    def test_login_not_confirmed_is_red(self):
        verdict, _ = self._run_login(self._login_agent(login_result=False))
        self._assert_verdict(verdict, False, "✗ 登录没确认成功")

    def test_login_sweep_missed_honmaru_is_red(self):
        verdict, _ = self._run_login(self._login_agent(sweep_result=False))
        self._assert_verdict(verdict, False, "✗ 登录后没到本丸")

    def test_login_update_gate_failed_is_red(self):
        verdict, _ = self._run_login(self._login_agent(update_result=None))
        self._assert_verdict(verdict, False, "✗ 更新恢复失败，登录未算完成")

    def test_login_fail_smell_on_success_path_stays_red(self):
        # 口径对齐：迁移前整个节点走词表扫描——「ADB 直启失败」后图标兜底
        # 成功照样判红，自报必须逐条复刻这个结果（11-25 白名单捞回前同款）。
        agent = self._login_agent(
            start_msgs=["[日课] ADB 直启失败，尝试寻找经过文字确认的桌面图标"])
        verdict, _ = self._run_login(agent)
        self._assert_verdict(
            verdict, False, "✗ ADB 直启失败，尝试寻找经过文字确认的桌面图标")

    # ── 定时 ──

    @staticmethod
    def _ts(hhmm, day="2026-09-20"):
        return datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M").timestamp()

    def test_wait_bad_time_is_red(self):
        verdict, msgs = self._collect(
            workflow._run_wait_until(None, {"time": "25:00"}, "cfg"))
        self._assert_verdict(verdict, False, "✗ 时间看不懂：「25:00」")
        self.assertEqual(len(msgs), 1)

    def test_wait_just_passed_reports_green(self):
        clock = _FakeClock(self._ts("04:10"))
        with patch.object(workflow, "time", clock):
            verdict, msgs = self._collect(
                workflow._run_wait_until(None, {"time": "04:05"}, "cfg"))
        self._assert_verdict(verdict, True, None)
        self.assertIn("不睡了", msgs[0])

    def test_wait_woke_on_time_reports_green(self):
        clock = _FakeClock(self._ts("02:30"))
        with patch.object(workflow, "time", clock):
            verdict, msgs = self._collect(
                workflow._run_wait_until(None, {"time": "04:05"}, "cfg"))
        self._assert_verdict(verdict, True, None)
        self.assertIn("到点", msgs[-1])

    # ── 下班 ──

    @staticmethod
    def _logout_agent(messages):
        class Agent(_FakeAgent):
            def __init__(self):
                super().__init__()
                self.stream_kwargs = None

            def logout_stream(self, **kwargs):
                self.stream_kwargs = kwargs
                for m in messages:
                    yield m

        return Agent()

    def test_logout_clean_reports_green(self):
        agent = self._logout_agent(["[下线] 游戏进程已杀（com.youzu.djlw）"])
        verdict, _ = self._collect(
            workflow._run_logout(agent, {"mode": "logout"}, "cfg"))
        self._assert_verdict(verdict, True, None)
        self.assertEqual(agent.stream_kwargs,
                         {"kill_game": True, "close_emulator": False,
                          "sleep_pc": False})

    def test_logout_shutdown_mode_passes_flags(self):
        agent = self._logout_agent(["[下线] 游戏进程已杀（com.youzu.djlw）",
                                    "[下线] 模拟器进程已关（MuMuPlayer.exe）"])
        verdict, _ = self._collect(
            workflow._run_logout(agent, {"mode": "shutdown"}, "cfg"))
        self._assert_verdict(verdict, True, None)
        self.assertEqual(agent.stream_kwargs,
                         {"kill_game": True, "close_emulator": True,
                          "sleep_pc": False})

    def test_logout_kill_failed_is_red(self):
        agent = self._logout_agent(["[下线] 杀游戏失败: adb 炸了"])
        verdict, _ = self._collect(
            workflow._run_logout(agent, {"mode": "logout"}, "cfg"))
        self._assert_verdict(verdict, False, "✗ 杀游戏失败: adb 炸了")

    def test_logout_bad_mode_raises(self):
        agent = self._logout_agent([])
        with self.assertRaises(workflow.WorkflowError):
            self._collect(workflow._run_logout(agent, {"mode": "hack"}, "cfg"))

    # ── 收件箱体检 ──

    @staticmethod
    def _inbox_agent(mails):
        class Agent(_FakeAgent):
            def __init__(self):
                super().__init__()

            def inbox_scan_stream(self):
                if mails is None:
                    yield "[收件箱体检] ✗ 到达收件箱失败，本次跳过"
                    return None
                yield f"[收件箱体检] ✓ 待领邮件 {len(mails)} 封，一封未动"
                return list(mails)

        return Agent()

    def _run_inbox(self, agent, process_scan):
        from panel import inbox_watch
        with patch.object(inbox_watch, "process_scan", process_scan), \
                patch("touken.telemetry.record_event"):
            return self._collect(workflow._run_inbox_scan(agent, {}, "cfg"))

    def test_inbox_scan_reports_mail_count(self):
        mails = [{"mailbox_id": "m1", "name": "木炭"}]
        seen = []

        def fake_process(scanned, *args, **kwargs):
            seen.append(scanned)
            yield "[收件箱体检] 没有需要新提醒的临期邮件"

        verdict, _ = self._run_inbox(self._inbox_agent(mails), fake_process)
        self._assert_verdict(verdict, True, "✓ 待领邮件 1 封")
        self.assertEqual(seen, [mails])

    def test_inbox_scan_failed_is_red_and_skips_reminders(self):
        seen = []

        def fake_process(scanned, *args, **kwargs):
            seen.append(scanned)
            yield "不该走到这"

        verdict, _ = self._run_inbox(self._inbox_agent(None), fake_process)
        self._assert_verdict(verdict, False, "✗ 收件箱体检没跑成")
        self.assertEqual(seen, [])

    # ── 套用部队预设 ──

    def _run_formation(self, stream):
        import touken.custom_formations as custom_formations
        with patch.object(custom_formations,
                          "apply_formation_preset_by_id_stream", stream):
            return self._collect(workflow._run_apply_formation_preset(
                _FakeAgent(), {"preset_id": "abc"}, "cfg"))

    def test_formation_applied_reports_green(self):
        def stream(agent, preset_id, **kwargs):
            yield "[预设编队] ✓ 『早课』已覆盖部队1：换好 6 位，0 位本来就在"
            return True

        verdict, _ = self._run_formation(stream)
        self._assert_verdict(verdict, True, "✓ 部队预设已套用")

    def test_formation_incomplete_is_red(self):
        def stream(agent, preset_id, **kwargs):
            yield "[部队预设] ✗ 找不到这套预设（可能已删除），没有动游戏"
            return False

        verdict, msgs = self._run_formation(stream)
        self._assert_verdict(verdict, False, "✗ 部队预设未完成")
        self.assertIn("✗ 部队预设未完成，停止工作流", msgs)


if __name__ == "__main__":
    unittest.main()
