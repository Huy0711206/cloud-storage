"""Exercise the maintenance workflow without credentials or network access."""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


class CapacityTest(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "lab_capacity", Path(__file__).with_name("lab_capacity.py")
        )
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"cloudbox_ops": Mock()}):
            spec.loader.exec_module(module)
        self.m = module
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        module.STATE = Path(temp.name) / "state.json"
        self.state = dict(
            MinSize=1,
            DesiredCapacity=1,
            MaxSize=2,
            AutoScalingGroupARN="test",
            LaunchTemplate={},
            Instances=[{"ProtectedFromScaleIn": False}],
            SuspendedProcesses=[],
        )
        module.group = lambda: self.state
        module.prerequisites = Mock()
        module.wait_for_state = Mock()

        def update(values):
            self.state.update(zip(("MinSize", "DesiredCapacity", "MaxSize"), values))
            self.state["Instances"] = [{"ProtectedFromScaleIn": False}] * values[1]

        module.update = Mock(side_effect=update)

    def test_dry_run_and_round_trip(self):
        m = self.m
        m.transition("end")
        m.update.assert_not_called()
        m.transition("end", True)
        self.assertEqual(m.sizes(self.state), m.OFF)
        self.assertTrue(m.STATE.exists())
        m.transition("start", True)
        self.assertEqual(m.sizes(self.state), m.NORMAL)
        self.assertFalse(m.STATE.exists())

    def test_reject_benchmark_and_missing_backup_state(self):
        self.state.update(MinSize=2, DesiredCapacity=2)
        with self.assertRaises(RuntimeError):
            self.m.transition("end", True)
        self.state.update(MinSize=0, DesiredCapacity=0, MaxSize=0)
        with self.assertRaises(RuntimeError):
            self.m.transition("start", True)
        self.m.update.assert_not_called()

    def test_interrupted_recovery_retains_state(self):
        m = self.m
        m.transition("end", True)
        m.prerequisites.side_effect = RuntimeError("replica unavailable")
        with self.assertRaises(RuntimeError):
            m.transition("start", True)
        self.assertTrue(m.STATE.exists())
        self.assertEqual(m.sizes(self.state), m.OFF)
        m.prerequisites.side_effect = None
        m.wait_for_state.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            m.transition("start", True)
        self.assertTrue(m.STATE.exists())
        m.wait_for_state.side_effect = None
        m.transition("start", True)
        self.assertFalse(m.STATE.exists())

    def test_template_drift_blocks_resume(self):
        m = self.m
        m.transition("end", True)
        self.state["LaunchTemplate"] = {"Version": "13"}
        with self.assertRaises(RuntimeError):
            m.transition("start", True)
        self.assertTrue(m.STATE.exists())
        self.assertEqual(m.sizes(self.state), m.OFF)

    def test_concurrent_change_blocks_end(self):
        m = self.m
        m.group = Mock(side_effect=[self.state, dict(self.state, Instances=[])])
        with self.assertRaises(RuntimeError):
            m.transition("end", True)
        m.update.assert_not_called()
        self.assertFalse(m.STATE.exists())

    def test_live_checks_never_scale(self):
        m = self.m
        template = {"Version": "12"}
        item = dict(
            InstanceId="a",
            LifecycleState="InService",
            HealthStatus="Healthy",
            LaunchTemplate=template,
        )
        self.state.update(
            LaunchTemplate=template, TargetGroupARNs=["tg"], Instances=[item]
        )
        row = dict(Target={"Id": "a"}, TargetHealth={"State": "healthy"})
        m.client.return_value.describe_target_health.return_value = {
            "TargetHealthDescriptions": [row]
        }
        with patch.object(m.subprocess, "check_output", return_value="200") as curl:
            m.transition("verify")
            self.assertEqual(curl.call_count, 2)
            curl.return_value = "302"
            with self.assertRaisesRegex(RuntimeError, "302"):
                m.transition("verify")
            row["Target"]["Id"] = "other"
            with self.assertRaisesRegex(RuntimeError, "ALB"):
                m.transition("verify")
            self.state["Instances"] = []
            with self.assertRaisesRegex(RuntimeError, "capacity"):
                m.transition("verify")
        m.update.assert_not_called()
