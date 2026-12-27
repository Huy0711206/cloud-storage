"""Exercise the maintenance workflow without credentials or network access."""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch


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
        self.assertTrue(boot.eligible(self.state))
        self.state["LaunchTemplate"]["Version"] = "16"
        self.assertTrue(boot.eligible(self.state))
        self.state["LaunchTemplate"]["Version"] = "17"
        self.assertTrue(boot.eligible(self.state))
        self.state["LaunchTemplate"]["Version"] = "18"
        self.assertTrue(boot.eligible(self.state))
        self.state["LaunchTemplate"]["Version"] = "19"
        self.assertTrue(boot.eligible(self.state))
        self.state["LaunchTemplate"]["Version"] = "20"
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


class AcademyStartTest(unittest.TestCase):
    def setUp(self):
        import datetime as dt

        self.m = self.module("lab_start")
        self.now = dt.datetime(2026, 12, 25, 11, 56, tzinfo=dt.timezone.utc)
        targets = dict(zip(("a", "b", "c"), sorted(self.m.NAMES), strict=True))
        self.cfg = dict(account="test", vpc="lab", group="asg", targets=targets)
        self.ec, self.asg, self.trail = Mock(), Mock(), Mock()
        self.rows = [
            dict(
                InstanceId=i,
                VpcId="lab",
                Tags=[dict(Key="Name", Value=name)],
                State=dict(Name="stopped"),
                StateReason=dict(Code="Client.UserInitiatedShutdown"),
                StateTransitionReason="User initiated (2026-12-25 11:54:19 GMT)",
            )
            for i, name in targets.items()
        ]
        self.ec.describe_instances.return_value = {
            "Reservations": [{"Instances": self.rows}]
        }
        template = dict(Version="15")
        self.group = dict(
            MinSize=1,
            DesiredCapacity=1,
            MaxSize=2,
            SuspendedProcesses=[],
            AutoScalingGroupARN="asg",
            LaunchTemplate=template,
            Instances=[
                dict(
                    InstanceId="app",
                    LifecycleState="InService",
                    LaunchTemplate=template,
                )
            ],
        )
        self.asg.describe_auto_scaling_groups.return_value = {
            "AutoScalingGroups": [self.group]
        }
        self.end = dict(
            eventSource="ec2.amazonaws.com",
            awsRegion="us-east-1",
            recipientAccountId="test",
            userIdentity=dict(
                sessionContext=dict(
                    sessionIssuer=dict(arn="arn:aws:iam::test:role/vocareum")
                )
            ),
            requestParameters=dict(
                instancesSet=dict(
                    items=[dict(instanceId=i) for i in [*targets, "app", "reserve"]]
                )
            ),
            eventName="StopInstances",
            eventTime="2026-12-25T11:54:19Z",
        )
        self.start = dict(
            self.end,
            eventName="StartInstances",
            eventTime="2026-12-25T11:54:42Z",
            errorCode="Client.IncorrectInstanceState",
        )
        self.history = [self.start, self.end]

    @staticmethod
    def module(name):
        spec = importlib.util.spec_from_file_location(
            name, Path(__file__).with_name(name + ".py")
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def run_guard(self, on_sleep=None, caller="app"):
        with (
            patch.object(self.m, "events", side_effect=lambda *_: list(self.history)),
            patch.object(self.m.time, "sleep", side_effect=on_sleep) as wait,
        ):
            self.m.recover(
                self.ec, self.asg, self.trail, self.cfg, caller, lambda: self.now
            )
        return wait.call_count

    def test_only_three_hosts_after_two_confirmations(self):
        sleeps = []
        self.assertEqual(self.run_guard(sleeps.append), 1)
        self.assertEqual(sleeps, [30])
        self.ec.start_instances.assert_called_once_with(InstanceIds=["a", "b", "c"])

    def test_wait_for_shutdown_and_old_node_without_spending_confirmations(self):
        self.rows[0]["State"]["Name"] = "stopping"
        self.rows[0].pop("StateReason")
        self.group["Instances"].append(dict(LifecycleState="Terminating"))
        sleeps = []

        def advance(seconds):
            sleeps.append(seconds)
            self.ec.start_instances.assert_not_called()
            if len(sleeps) == 1:
                self.rows[0].update(
                    State=dict(Name="stopped"),
                    StateReason=dict(Code="Client.UserInitiatedShutdown"),
                )
            if len(sleeps) == 2:
                self.group["Instances"].pop()

        self.run_guard(advance)
        self.assertEqual(sleeps, [5, 5, 30])
        self.ec.start_instances.assert_called_once_with(InstanceIds=["a", "b", "c"])

    def test_preflight_is_bounded_and_cannot_confirm(self):
        for change in ("stopping", "pending", "running"):
            self.rows[0]["State"]["Name"] = change
            sleeps = []
            self.run_guard(sleeps.append)
            self.assertLessEqual(sum(sleeps), 390)
            if change == "stopping":
                self.assertGreater(len(sleeps), 0)
            else:
                self.assertFalse(sleeps)
        self.ec.start_instances.assert_not_called()

    def test_cancel_if_asg_changes_during_confirmation(self):
        def change(_):
            self.group["Instances"].append(dict(LifecycleState="Pending"))

        self.assertEqual(self.run_guard(change), 1)
        self.ec.start_instances.assert_not_called()

    def test_end_only_expires_without_retry(self):
        self.history = [self.end]
        self.assertEqual(self.run_guard(), 13)
        self.ec.start_instances.assert_not_called()

    def test_new_stop_between_observations_cancels(self):
        stop = dict(self.end, eventTime="2026-12-25T11:55:59Z")
        self.run_guard(lambda _: self.history.append(stop))
        self.ec.start_instances.assert_not_called()

    def test_other_identity_error_partial_batch_or_old_event(self):
        for change in [
            dict(userIdentity={}),
            dict(recipientAccountId="other"),
            dict(errorCode=None),
            dict(errorCode="UnauthorizedOperation"),
            dict(requestParameters={}),
            dict(eventTime=self.end["eventTime"]),
            dict(awsRegion="us-west-1"),
        ]:
            self.history = [dict(self.start, **change), self.end]
            self.run_guard()
        self.history = [self.start, self.end]
        self.now += self.m.dt.timedelta(minutes=15)
        self.run_guard()
        self.ec.start_instances.assert_not_called()

    def test_groups_and_hosts_are_pinned(self):
        self.run_guard(caller="reserve")
        self.group["SuspendedProcesses"] = ["Launch"]
        self.run_guard()
        self.group["SuspendedProcesses"] = []
        for change in [
            dict(State=dict(Name="running")),
            dict(VpcId="other"),
            dict(Tags=[]),
            dict(StateTransitionReason="User initiated (2026-12-25 11:55:19 GMT)"),
            dict(
                Tags=self.rows[0]["Tags"]
                + [dict(Key="aws:autoscaling:groupName", Value="asg")]
            ),
        ]:
            with patch.dict(self.rows[0], change):
                self.run_guard()
        self.ec.start_instances.assert_not_called()

    def test_incomplete_trail_fails_closed(self):
        self.trail.lookup_events.return_value = {"Events": [], "NextToken": "more"}
        with self.assertRaisesRegex(RuntimeError, "Incomplete"):
            self.m.recover(
                self.ec, self.asg, self.trail, self.cfg, "app", lambda: self.now
            )
        self.ec.start_instances.assert_not_called()

    def test_template_preserves_bootstrap_and_fits_ec2(self):
        inject = self.module("lab_start_template").inject
        header = "#!/bin/bash\nset -eu\n"
        prefix = header + "apt-get update\napt-get install python3-boto3\n"
        suffix = "systemctl enable --now docker\n" + "#" * 8040
        result = inject(prefix + suffix, self.cfg)
        self.assertTrue(result.startswith(header) and result.endswith(suffix))
        self.assertLess(result.index("import boto3'"), result.index("apt-get update"))
        self.assertLess(
            result.index("apt-get install"), result.index('if [ "$early" = 0 ]')
        )
        self.assertEqual(result.count("apt-get update"), 1)
        self.assertIn("DynamicUser=yes", result)
        self.assertIn("NoNewPrivileges=yes", result)
        compile(result.split("<<'PYLAB'\n")[1].split("\nPYLAB")[0], "guard", "exec")
        for bad in [result, suffix, prefix + suffix * 2, prefix + suffix + "x" * 3000]:
            with self.assertRaises(ValueError):
                inject(bad, self.cfg)

    def test_download_is_joined_before_docker_load(self):
        m = self.module("lab_start_template")
        source = """#!/bin/bash
set -eu
apt-get update
apt-get install python3-boto3
systemctl enable --now docker
install -d -m 700 /opt/cloudbox/private
cd /opt/cloudbox
umask 077
python3 - <<'INIT'
print('staged')
INIT
docker load -i portal.tar.gz
"""
        script = m.parallel_init(source)
        self.assertEqual(script.count("python3 - <<'INIT'"), 1)
        self.assertLess(script.index("stage &"), script.index("apt-get "))
        self.assertLess(script.index('wait "$job"'), script.index("docker load"))
        self.assertIn("else stage", script)
        for bad in (source.replace("umask 077", "umask 022"), source * 2):
            with self.assertRaises(ValueError):
                m.parallel_init(bad)

    def test_resource_cleanup_only_for_pinned_reserve(self):
        self.cfg["standby"] = "reserve"
        cleanup = dict(
            self.end,
            eventTime="2026-12-25T11:55:06Z",
            requestParameters=dict(
                instancesSet=dict(items=[dict(instanceId="reserve")])
            ),
            userIdentity=dict(
                self.end["userIdentity"],
                arn="arn:aws:sts::test:assumed-role/vocareum/resource",
            ),
        )
        for change in [
            dict(userIdentity=self.end["userIdentity"]),
            dict(requestParameters=self.end["requestParameters"]),
            dict(
                requestParameters=dict(
                    instancesSet=dict(items=[dict(instanceId="different")])
                )
            ),
        ]:
            self.history = [self.start, self.end, dict(cleanup, **change)]
            self.run_guard()
        self.ec.start_instances.assert_not_called()
        self.history = [cleanup, self.start, self.end]
        self.run_guard()
        self.ec.start_instances.assert_called_once_with(InstanceIds=["a", "b", "c"])

    def test_release_requires_identical_lt_data_and_pinned_sources(self):
        m = self.module("fast_boot")
        from base64 import b64encode
        from hashlib import sha256

        def version(text):
            return {"UserData": b64encode(text.encode()).decode(), "ImageId": "ami"}

        def digest(text):
            return sha256(text.encode()).hexdigest()

        a, b = version("first"), version("second")
        with self.assertRaises(ValueError):
            m.sources(a, b)
        with patch.object(m, "PINS", (digest("first"), digest("second"))):
            self.assertEqual(m.sources(a, b), ("first", "second"))
            with self.assertRaises(ValueError):
                m.sources(a, dict(b, ImageId="changed"))
            with self.assertRaises(ValueError):
                m.sources(b, a)

    def test_activation_never_requests_scaling_and_reverts_on_error(self):
        m = self.module("fast_boot")
        api, ec = Mock(), Mock()
        ec.modify_launch_template.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            m.pin(api, ec, "16", "17")
        self.assertEqual(
            [c.kwargs for c in api.update_auto_scaling_group.call_args_list],
            [
                {
                    "AutoScalingGroupName": "cloudbox-asg",
                    "LaunchTemplate": {"LaunchTemplateName": m.NAME, "Version": v},
                }
                for v in ("17", "16")
            ],
        )

    def test_payment_release_changes_only_the_pinned_digest(self):
        import base64
        import hashlib

        m = self.module("origin_boot")
        old = "a" * 64
        payload = b"sha=" + old.encode()
        changed = b"sha=" + m.RELEASE18.encode()
        candidate = {"ImageId": "ami", "UserData": base64.b64encode(payload).decode()}
        pins = (hashlib.sha256(payload).hexdigest(), hashlib.sha256(changed).hexdigest())
        with patch.multiple(m, LT17=pins[0], LT18=pins[1]):
            data = m.payment_template(candidate, old)
        self.assertEqual(data, dict(candidate, UserData=base64.b64encode(changed).decode()))
        self.assertEqual(base64.b64decode(candidate["UserData"]), payload)
        for bad in (b"other", payload * 2, payload + b" unexpected"):
            altered = dict(candidate, UserData=base64.b64encode(bad).decode())
            with patch.multiple(m, LT17=hashlib.sha256(bad).hexdigest(), LT18=pins[1]), self.assertRaises(ValueError):
                m.payment_template(altered, old)
        with self.assertRaises(ValueError):
            m.payment_template(candidate, old)
        with patch.multiple(m, LT17=pins[0], LT18="wrong"), self.assertRaises(ValueError):
            m.payment_template(candidate, old)

    def test_merchant_release_pins_only_its_verified_image_and_config(self):
        import base64
        import hashlib

        m = self.module("origin_boot")
        marker = f"Name='{m.PARAM}'".encode()
        current = m.RELEASE18.encode()
        raw = current + b" " + marker
        expected = m.RELEASE.encode() + f" Name='{m.PARAM}:{m.PARAM_VERSION}'".encode()

        def candidate(payload):
            return {"ImageId": "ami", "UserData": base64.b64encode(payload).decode()}

        pinned = hashlib.sha256(expected).hexdigest()
        with patch.multiple(m, LT18=hashlib.sha256(raw).hexdigest(), LT19=pinned):
            self.assertEqual(m.merchant_template(candidate(raw)), candidate(expected))
            for changed in (expected, raw + b" altered"):
                with self.assertRaises(ValueError):
                    m.merchant_template(candidate(changed))
            with patch.object(m, "PARAM_VERSION", m.PARAM_VERSION + 1), self.assertRaises(ValueError):
                m.merchant_template(candidate(raw))
        for bad in (marker, current, raw + marker, raw + current, raw + b" " * 16384):
            replaced = bad.replace(current, m.RELEASE.encode()).replace(
                marker, f"Name='{m.PARAM}:{m.PARAM_VERSION}'".encode()
            )
            with patch.multiple(
                m, LT18=hashlib.sha256(bad).hexdigest(), LT19=hashlib.sha256(replaced).hexdigest()
            ), self.assertRaises(ValueError):
                m.merchant_template(candidate(bad))

    def test_origin_only_opens_for_verified_release_and_capacity(self):
        m = self.module("origin_boot")
        info = dict(
            LaunchTemplate={"Version": "19"},
            SuspendedProcesses=[],
            TargetGroupARNs=["tg"],
            MinSize=1,
            DesiredCapacity=1,
            MaxSize=2,
        )
        self.assertTrue(m.allowed(info, False, 1200, 40))
        for bad in (
            dict(LaunchTemplate={"Version": "17"}),
            dict(LaunchTemplate={"Version": "18"}),
            dict(LaunchTemplate={"Version": "20"}),
            dict(SuspendedProcesses=["Launch"]),
            dict(DesiredCapacity=0),
            dict(TargetGroupARNs=[]),
        ):
            self.assertFalse(m.allowed(dict(info, **bad), False, 1200, 40))
        self.assertFalse(m.allowed(info, True, 1200, 40))
        self.assertFalse(m.allowed(info, False, 620, 40))
        self.assertFalse(m.allowed(info, False, 1200, 600))

    def test_origin_waits_for_peer_then_backup_without_requesting_another(self):
        m = self.module("origin_boot")
        lab = Mock()
        lab.prerequisites.side_effect = [
            RuntimeError("Check Patroni and replication before restoring capacity"),
            RuntimeError("Check backup before restoring capacity"),
            None,
        ]
        with patch.object(m.time, "sleep") as sleep:
            m.wait_prerequisites(lab, check_only=False)
        self.assertEqual(sleep.call_args_list, [call(5), call(5)])
        self.assertEqual(lab.prerequisites.call_args_list, [call()] * 3)

    def test_origin_rechecks_alb_after_backup_and_drains_without_switching(self):
        m = self.module("origin_boot")
        lab = Mock()
        lab.prerequisites.side_effect = [
            RuntimeError("Check Patroni and replication before restoring capacity"),
            RuntimeError("Check backup before restoring capacity"),
            None,
        ]
        cfg = Mock()
        cfg.read_bytes.return_value = b"config"
        route, drain = Mock(), Mock()
        with (
            patch.dict(sys.modules, {"lab_capacity": lab}),
            patch.object(m, "target", side_effect=[False, True]),
            patch.multiple(
                m,
                config=Mock(return_value=("alb", b"config")),
                CONFIG=cfg,
                bridge=Mock(return_value="config"),
                enough=Mock(return_value=True),
                release=Mock(),
                start=Mock(),
                present=Mock(side_effect=[False, True]),
                wait_portal=Mock(),
                probe=Mock(return_value=True),
                WORKERS=Mock(exists=Mock(return_value=False)),
                temporary_route=route,
                drain=drain,
            ),
            patch.object(m.time, "sleep"),
        ):
            m.boot(check_only=False)
            self.assertEqual(m.target.call_count, 2)
        self.assertEqual(lab.prerequisites.call_args_list, [call()] * 3)
        route.assert_not_called()
        drain.assert_called_once_with()

    def test_origin_never_accepts_a_persistently_stale_backup_or_lag(self):
        m = self.module("origin_boot")
        for message in (
            "Check backup before restoring capacity",
            "Check Patroni and replication before restoring capacity",
        ):
            with self.subTest(message=message), patch.object(m.time, "sleep") as sleep:
                lab = Mock()
                lab.prerequisites.side_effect = RuntimeError(message)
                with self.assertRaisesRegex(RuntimeError, message):
                    m.wait_prerequisites(lab, check_only=False)
                self.assertEqual(sleep.call_args_list, [call(5)] * 3)
                self.assertEqual(lab.prerequisites.call_args_list, [call()] * 4)

    def test_origin_check_and_unrelated_failures_do_not_retry(self):
        m = self.module("origin_boot")
        for check_only, failure in (
            (True, RuntimeError("Check backup before restoring capacity")),
            (
                True,
                RuntimeError("Check Patroni and replication before restoring capacity"),
            ),
            (False, RuntimeError("Origin tunnel or etcd unavailable")),
            (False, RuntimeError("Patroni configuration error")),
            (False, OSError("metrics unavailable")),
        ):
            with self.subTest(error=failure), patch.object(m.time, "sleep") as sleep:
                lab = Mock()
                lab.prerequisites.side_effect = failure
                with self.assertRaises(type(failure)) as exc:
                    m.wait_prerequisites(lab, check_only=check_only)
                self.assertIs(exc.exception, failure)
                lab.prerequisites.assert_called_once_with()
                sleep.assert_not_called()

    def test_target_must_be_healthy_and_match_exactly(self):
        m = self.module("origin_boot")
        lt = {"Version": "17"}
        rows = [
            dict(
                LaunchTemplate=lt,
                InstanceId="x",
                LifecycleState="InService",
                HealthStatus="Healthy",
            )
        ]
        target = dict(Target={"Id": "x"}, TargetHealth={"State": "healthy"})
        self.assertTrue(m.matches(rows, lt, [target]))
        for bad in (
            [],
            [dict(target, Target={"Id": "y"})],
            [target, target],
            [dict(target, TargetHealth={"State": "draining"})],
        ):
            self.assertFalse(m.matches(rows, lt, bad))
        self.assertFalse(m.matches(rows, {"Version": "16"}, [target]))
        self.assertFalse(
            m.matches([dict(rows[0], LifecycleState="Pending")], lt, [target])
        )

    def test_nginx_boot_route_is_volatile_and_default_stays_alb(self):
        m = self.module("origin_boot")
        text = (
            Path(__file__)
            .with_name("templates")
            .joinpath("alb-nginx.conf.in")
            .read_text()
        )
        modified = m.render(text)
        self.assertIn("include /dev/shm/cloudbox-boot-*.conf;", modified)
        self.assertNotIn("18081", modified)
        self.assertLess(modified.index("set $route alb"), modified.index("include"))
        self.assertIn("proxy_request_buffering off", modified)
        self.assertIn("X-CloudBox-Route $route always", modified)
        for bad in (modified, text * 2, text.replace("127.0.0.1", "0.0.0.0")):
            with self.assertRaises(ValueError):
                m.render(bad)

    def test_boot_failure_restores_route_before_draining(self):
        m = self.module("origin_boot")
        calls = []
        with (
            patch.object(m, "switch", side_effect=lambda enable: calls.append(enable)),
            patch.object(m, "drain", side_effect=lambda: calls.append("drain")),
        ):
            with self.assertRaises(RuntimeError):
                with m.temporary_route():
                    raise RuntimeError()
            self.assertEqual(calls, [True, False, "drain"])

    def test_standby_waits_for_two_consecutive_successes(self):
        m = self.module("standby_tunnel")
        log = []
        probes = iter([False, True, False, True, True])

        def ready():
            value = next(probes)
            log.append(value)
            return value

        with (
            patch.object(m, "ready", side_effect=ready),
            patch.object(m.time, "sleep", side_effect=lambda n: log.append(n)),
            patch.object(m, "verify", return_value=False),
            patch.object(m, "call", side_effect=lambda *args: log.append(args)),
        ):
            m.connect()
        self.assertEqual(
            log,
            [False, 5, True, 5, False, 5, True, 5, True, ("docker", "start", m.TUNNEL)],
        )

    def test_install_does_not_interrupt_running_tunnel(self):
        m = self.module("standby_tunnel")
        with (
            patch.object(m, "verify", return_value=True),
            patch.object(m, "call") as call,
            patch.object(m, "ready") as probe,
        ):
            m.connect()
            call.assert_not_called()
            probe.assert_not_called()

    def test_restore_only_pinned_container_and_previous_policy(self):
        m = self.module("standby_tunnel")
        with (
            patch.object(m, "verify", side_effect=[False, False, True]),
            patch.object(m, "call") as call,
        ):
            m.restore()
        self.assertEqual(
            [c.args for c in call.call_args_list],
            [
                ("systemctl", "disable", "--now", m.UNIT),
                ("docker", "update", "--restart=unless-stopped", m.TUNNEL),
                ("docker", "start", m.TUNNEL),
            ],
        )
        with (
            patch.object(m, "verify", side_effect=ValueError),
            patch.object(m, "call") as call,
        ):
            with self.assertRaises(ValueError):
                m.restore()
            call.assert_not_called()

    def test_standby_rejects_redirect_or_unknown_response(self):
        m = self.module("standby_tunnel")
        for headers, good in (
            (b"  HTTP/1.1 200 OK\n  X-CloudBox-Route: alb-secondary\n", True),
            (b"HTTP/1.1 503 Service Unavailable", False),
            (
                b"HTTP/1.1 302 Found\nHTTP/1.1 200 OK\nX-CloudBox-Route: alb-secondary",
                False,
            ),
            (b"HTTP/1.1 200 OK", False),
        ):
            with patch.object(
                m.subprocess, "run", return_value=Mock(returncode=0, stderr=headers)
            ):
                self.assertEqual(m.ready(), good)
