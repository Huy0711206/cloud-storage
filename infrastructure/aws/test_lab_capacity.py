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
        self.real_checks = module.prerequisites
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

    def recovery(self):
        m = self.m
        spec = importlib.util.spec_from_file_location(
            "boot_retry", Path(__file__).with_name("boot_retry.py")
        )
        boot = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"lab_capacity": m}):
            spec.loader.exec_module(boot)
        boot.MARK = m.STATE.with_name("mark")
        template = dict(
            LaunchTemplateName="cloudbox-launch-template",
            LaunchTemplateId="lt-test",
            Version="14",
        )
        standby = dict(
            InstanceId="reserve",
            LifecycleState="Standby",
            HealthStatus="Healthy",
            LaunchTemplate=dict(template, Version="12"),
        )
        self.state.update(
            LaunchTemplate=template, TargetGroupARNs=["tg"], Instances=[standby]
        )
        api = m.client.return_value
        api.describe_target_health.return_value = {"TargetHealthDescriptions": []}
        last = dict(
            StatusCode="Cancelled",
            StatusMessage="Client.InternalError",
            StartTime=Mock(),
            ActivityId="cancelled",
        )
        last["StartTime"].timestamp.return_value = 0
        api.describe_scaling_activities.return_value = {"Activities": [last]}
        return boot, api

    def test_retry_with_only_standby_is_bounded(self):
        boot, api = self.recovery()
        with patch.object(Path, "read_text", return_value="30 42"):
            boot.retry()
            boot.retry()
        api.set_desired_capacity.assert_called_once_with(
            AutoScalingGroupName="cloudbox-asg", DesiredCapacity=1, HonorCooldown=False
        )
        self.m.prerequisites.assert_called_once_with(refresh_stale=True)

    def test_no_retry_during_launch_drift_or_maintenance(self):
        boot, api = self.recovery()
        item = self.state["Instances"][0]
        for state in ("Pending", "InService", "Terminating", "EnteringStandby"):
            self.assertFalse(
                boot.eligible(
                    dict(self.state, Instances=[item, dict(item, LifecycleState=state)])
                )
            )
        self.assertFalse(boot.eligible(dict(self.state, SuspendedProcesses=["Launch"])))
        self.assertFalse(boot.eligible(dict(self.state, DesiredCapacity=2)))
        self.m.STATE.touch()
        self.assertFalse(boot.eligible(self.state))
        self.m.STATE.unlink()
        self.state["LaunchTemplate"]["Version"] = "15"
        self.assertFalse(boot.eligible(self.state))
        item["HealthStatus"] = "Unhealthy"
        with self.assertRaisesRegex(RuntimeError, "standby"):
            boot.retry()
        api.set_desired_capacity.assert_not_called()

    def test_retry_rechecks_alb_after_prerequisites(self):
        boot, api = self.recovery()
        api.describe_target_health.side_effect = [
            {"TargetHealthDescriptions": []},
            {"TargetHealthDescriptions": [{}]},
        ]
        with patch.object(Path, "read_text", return_value="40 42"):
            boot.retry()
        api.set_desired_capacity.assert_not_called()

    def test_standby_is_never_counted_as_serving(self):
        _, api = self.recovery()
        with self.assertRaisesRegex(RuntimeError, "capacity"):
            self.m.verify_live(self.state)
        self.state["Instances"].append(
            dict(
                InstanceId="live",
                LifecycleState="InService",
                HealthStatus="Healthy",
                LaunchTemplate=self.state["LaunchTemplate"],
            )
        )
        rows = [dict(Target={"Id": "live"}, TargetHealth={"State": "healthy"})]
        api.describe_target_health.return_value = {"TargetHealthDescriptions": rows}
        with patch.object(self.m.subprocess, "check_output", return_value="200"):
            self.m.verify_live(self.state)
            rows.append(
                dict(Target={"Id": "reserve"}, TargetHealth={"State": "draining"})
            )
            with self.assertRaisesRegex(RuntimeError, "ALB"):
                self.m.verify_live(self.state)

    def test_boot_refresh_checks_ha_and_revalidates_backup(self):
        containers = "cloud-storage-tunnel-1\ncb-etcd"
        stale = str(dict(HADegraded=0, ReplicationLag=0, BackupHours=33))
        bad = str(dict(HADegraded=1, ReplicationLag=0, BackupHours=33))
        fresh = str(dict(HADegraded=0, ReplicationLag=0, BackupHours=1))
        with (
            patch.object(
                self.m.subprocess,
                "check_output",
                side_effect=[
                    containers,
                    bad,
                    containers,
                    stale,
                    containers,
                    stale,
                    containers,
                    fresh,
                ],
            ),
            patch.object(self.m.subprocess, "run") as run,
            patch.object(Path, "touch") as mark,
        ):
            with self.assertRaisesRegex(RuntimeError, "Patroni"):
                self.real_checks(refresh_stale=True)
            with self.assertRaisesRegex(RuntimeError, "backup"):
                self.real_checks()
            mark.assert_not_called()
            self.real_checks(refresh_stale=True)
            mark.assert_called_once_with(exist_ok=False)
            run.assert_any_call(
                ["systemctl", "start", "cloudbox-backup.service"],
                check=True,
                timeout=90,
            )
