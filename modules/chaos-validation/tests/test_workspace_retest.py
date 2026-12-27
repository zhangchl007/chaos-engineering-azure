from functools import partial
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import URLError

DIRECTORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DIRECTORY))

import run_native_case as native
from validate_workspace_retest import exact_target


class WorkspaceRetestTests(unittest.TestCase):
    def test_aks_external_target_only_matches_non_skipped_exact_action(self):
        target = "/subscriptions/demo/resourceGroups/lab/providers/Microsoft.ContainerService/managedClusters/lab"
        action = {"skip": False, "properties": {}, "externalResource": {"resourceId": target}}
        report = {"resources": [], "executionPlanJson": json.dumps({"actions": {"fault": action}})}
        self.assertTrue(exact_target("k01", target, report))
        self.assertFalse(exact_target("k01", target + "-other", report))
        action["skip"] = True
        report["executionPlanJson"] = json.dumps({"actions": {"fault": action}})
        self.assertFalse(exact_target("k01", target, report))

    def test_paas_rejects_extra_resolved_resource(self):
        report = {
            "resources": [{"id": "/approved"}, {"id": "/other"}],
            "executionPlanJson": json.dumps({"actions": {"fault": {"properties": {"skip": False}}}}),
        }
        self.assertFalse(exact_target("b03", "/approved", report))
        report["resources"].pop()
        self.assertTrue(exact_target("b03", "/approved", report))


class RetestExecutionTests(unittest.TestCase):
    workspace = "/subscriptions/demo/resourceGroups/lab/providers/Microsoft.Chaos/workspaces/test"
    vm = "/subscriptions/demo/resourceGroups/lab/providers/Microsoft.Compute/virtualMachines/chaos-rocketmq"
    vm_cases = {"v03-vm-cpu-pressure": "cpuPressure", "v04-vm-memory-pressure": "physicalMemoryPressure"}
    run_name = "abcd1234-5678-90ab-cdef-1234567890ab"

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.report = self.root / "report.private.json"
        self.client = Mock()
        self.cli = Mock()
        self.client.listing.return_value = []

    def run_script(self, script, *args, replace=os.replace):
        now = 0

        def clock():
            return now

        def sleep(seconds):
            nonlocal now
            now += seconds

        with (
            patch.object(sys, "argv", [script, "--report", str(self.report), "--execute", *args]),
            patch.dict(sys.modules, {"run_native_case": native}),
            patch.object(os, "umask"), patch.object(os, "replace", side_effect=replace),
            patch.object(native.time, "monotonic", clock), patch.object(native.time, "sleep", sleep),
            patch.object(native, "load_inputs", return_value=({"subscription_id": "demo"}, self.workspace)),
            patch.object(native, "Client", return_value=self.client), patch.object(native, "az", self.cli),
            patch.object(native.subprocess, "run", side_effect=AssertionError("Unexpected subprocess in offline test")),
            patch.object(native.urllib.request, "build_opener",
                         side_effect=AssertionError("Unexpected HTTP request in offline test")),
            patch.object(native, "wait_for_terminal_run",
                         partial(native.wait_for_terminal_run, clock=clock, sleep=sleep)),
        ):
            runpy.run_path(str(DIRECTORY / script), run_name="__main__")

    def configure_b03(self):
        namespace = "/subscriptions/demo/resourceGroups/lab/providers/Microsoft.ServiceBus/namespaces/test"
        binding = {"resourceTargeting": {"include": {"resources": [namespace]}}}
        original = {"resourceTargeting": {"include": {"resources": [namespace + "-original"]}}}
        case = "b03-servicebus-topic-disabled"
        self.report.write_text(json.dumps({"scenarios": {case: {"binding": binding}}}))
        (self.root / "deployment.private.json").write_text(json.dumps({
            "properties": {"outputs": {"namespaceId": {"value": namespace}}},
        }))
        (self.root / "configuration-before.private.json").write_text(json.dumps({case: original}))
        self.client.listing.side_effect = lambda url: (
            [{"actions": ["Microsoft.ServiceBus/namespaces/*"], "notActions": []}] if "/permissions?" in url else []
        )
        action = {
            "actionId": "microsoft-servicebus-changetopicstate/1.0",
            "parameters": [{"key": "topics", "value": '["chaos-b03-topic"]'},
                           {"key": "desiredState", "value": "Disabled"}],
        }
        return namespace, binding, case, action

    def test_b03_rejects_missing_or_longer_live_duration_before_validate_or_execute(self):
        _, binding, _, action = self.configure_b03()
        for duration in ({}, {"duration": "PT5M"}):
            with self.subTest(duration=duration):
                self.client.get.side_effect = [
                    {"properties": {"publicNetworkAccess": "Disabled", "disableLocalAuth": True}},
                    {"properties": binding},
                    {"properties": {"actions": [dict(action, **duration)]}},
                ]
                with self.assertRaisesRegex(ValueError, "one-minute duration"):
                    self.run_script("retest_b03.py", "--isolation-evidence", str(self.root))
                self.client.operation.assert_not_called()
                self.client.request.assert_not_called()

    def test_b03_ignores_case_only_history_and_restores_a_partial_run_without_passing(self):
        namespace, binding, case, action = self.configure_b03()
        scenario = f"{self.workspace}/scenarios/{case}"
        old = scenario + "/runs/historical"
        accepted = scenario + "/runs/Accepted"
        target = namespace + "/topics/chaos-b03-topic"
        events = []
        statuses = iter(["Running", "PartiallySucceeded"])
        restored = False
        self.client.operation.return_value = {"properties": {
            "status": "Succeeded", "errors": [], "resources": [{"id": namespace}],
        }}
        self.client.request.return_value = (202, {}, None)
        permission_listing = self.client.listing.side_effect

        def listing(url):
            path = url.split("?", 1)[0]
            if path == self.workspace + "/scenarios":
                return [{"id": scenario}]
            if path == scenario + "/runs":
                if self.client.request.called:
                    return [{"id": old.upper()}, {"id": accepted}]
                return [{"id": old, "properties": {"status": "PartiallySucceeded"}}]
            return permission_listing(url)

        def get(url):
            path = url.split("?", 1)[0]
            if path == namespace:
                return {"properties": {"publicNetworkAccess": "Disabled", "disableLocalAuth": True}}
            if path == scenario + "/configurations/approved-targets":
                return {"properties": binding}
            if path == scenario:
                return {"properties": {"actions": [dict(action, duration="PT1M")]}}
            if "/runs/" in path.lower():
                self.assertEqual(path, accepted)
                status = next(statuses)
                events.append(status)
                return {"properties": {"status": status}}
            state = "Disabled" if path == target and self.client.request.called and not restored else "Active"
            return {"properties": {"status": state}}

        def restore(args):
            nonlocal restored
            self.assertEqual(args[:3], ["servicebus", "topic", "update"])
            self.assertIn("Active", args)
            events.append("restore")
            restored = True

        self.client.listing.side_effect = listing
        self.client.get.side_effect = get
        self.cli.side_effect = restore
        with self.assertRaisesRegex(RuntimeError, "PartiallySucceeded; Active baseline verified"):
            self.run_script("retest_b03.py", "--isolation-evidence", str(self.root))
        self.assertEqual(events, ["Running", "PartiallySucceeded", "restore"])
        journal = json.loads((self.root / (case + ".private.json")).read_text())
        self.assertEqual(journal["previous_run_ids"], [old])
        self.assertEqual(journal["run_id"], accepted)
        self.assertTrue(journal["restored"])
        self.assertNotIn("complete", journal)
        self.client.request.assert_called_once()

    def configure_vm(self, *first_statuses, fail_health_once=False):
        self.events = []
        binding = {"resourceTargeting": {"include": {"resources": [self.vm]}}}
        self.report.write_text(json.dumps({"scenarios": {
            case: {"binding": binding, "target": self.vm} for case in self.vm_cases
        }}))
        self.client.operation.return_value = {"properties": {
            "status": "Succeeded", "errors": [], "resources": [{"id": self.vm}],
        }}
        scenarios = {f"{self.workspace}/scenarios/{case}": action for case, action in self.vm_cases.items()}
        statuses = iter(first_statuses)
        health = iter(["Unavailable", "Available"] if fail_health_once else ["Available"])

        def get(url):
            path = url.split("?", 1)[0]
            phase = self.client.request.call_count
            if "/availabilityStatuses/" in url:
                state = next(health, "Available") if phase == 1 else "Available"
                self.events.append(("health", phase, state))
                return {"properties": {"availabilityState": state}}
            if path.endswith("/configurations/approved-targets"):
                return {"properties": binding}
            if path in scenarios:
                return {"properties": {"actions": [{
                    "actionId": f"microsoft-compute-{scenarios[path]}/1.0", "duration": "PT1M",
                    "parameters": [{"key": "duration", "value": "PT1M"},
                                   {"key": "pressureLevel", "value": "10"}],
                }]}}
            scenario, _, run_name = path.rpartition("/runs/")
            self.assertIn(scenario, scenarios)
            self.assertEqual(run_name, self.run_name)
            status = next(statuses) if scenario == next(iter(scenarios)) else "Succeeded"
            if isinstance(status, OSError):
                raise status
            self.events.append(("run", phase, status))
            return {"id": path.upper(), "properties": {
                "status": status, "scenarioRunSummary": [{"state": status, "resources": [{"id": self.vm}]}],
            }}

        def execute(url, method):
            self.assertEqual(method, "POST")
            path = url.split("/execute?", 1)[0]
            return 202, {"location": f"https://management.azure.com{path}/runs/{self.run_name}"}, None

        def cli(args):
            if args[:2] == ["vm", "get-instance-view"]:
                return {"instanceView": {
                    "statuses": [{"code": "PowerState/running"}],
                    "extensions": [{"type": "Chaos.LinuxAgent", "statuses": [{"code": "ProvisioningState/succeeded"}]}],
                }}
            self.assertEqual(args[:3], ["vm", "run-command", "invoke"])
            self.events.append(("guest", self.client.request.call_count))
            return {"value": [{"message": "GUEST_HEALTH_OK"}]}

        self.client.get.side_effect = get
        self.client.request.side_effect = execute
        self.cli.side_effect = cli
        return self.root / (next(iter(self.vm_cases)) + ".private.json")

    def test_vm_recovers_after_acceptance_journal_and_run_read_failures(self):
        journal = self.configure_vm(URLError("read timed out"), "Running", "Succeeded", fail_health_once=True)
        replace_file = os.replace
        fail_write = iter([True, True])

        def replace(source, destination):
            if destination == journal and next(fail_write, False):
                raise OSError("disk temporarily unavailable")
            replace_file(source, destination)

        self.run_script("retest_vm_pressure.py", replace=replace)
        record = json.loads(journal.read_text())
        self.assertTrue(record["complete"])
        self.assertTrue(record["guest_recovered"])
        self.assertEqual([error["phase"] for error in record["journal_errors"]], [
            "execute_response", "run_observation",
        ])
        self.assertEqual([event for event in self.events if event[1] == 1], [
            ("run", 1, "Running"), ("run", 1, "Succeeded"),
            ("guest", 1), ("health", 1, "Unavailable"), ("guest", 1), ("health", 1, "Available"),
            ("guest", 1), ("health", 1, "Available"),  # Next scenario's preflight.
        ])
        self.assertEqual(self.client.request.call_count, 2)
        self.assertEqual(len({call.args[0] for call in self.client.request.call_args_list}), 2)

    def test_vm_never_follows_an_out_of_scope_location_or_replays_execute(self):
        journal = self.configure_vm()
        self.client.request.side_effect = None
        self.client.request.return_value = (
            202, {"Location": f"https://management.azure.com/other/scenario/runs/{self.run_name}"}, None,
        )
        with self.assertRaisesRegex(ValueError, "never replay Execute"):
            self.run_script("retest_vm_pressure.py")
        self.assertEqual(json.loads(journal.read_text())["execute_response"]["status"], 202)
        self.assertEqual(self.events, [("guest", 0), ("health", 0, "Available")])
        self.client.request.assert_called_once()

    def test_vm_checks_guest_recovery_even_when_terminal_run_failed(self):
        journal = self.configure_vm("PartiallySucceeded")
        with self.assertRaisesRegex(RuntimeError, "Run/action did not succeed"):
            self.run_script("retest_vm_pressure.py")
        record = json.loads(journal.read_text())
        self.assertTrue(record["guest_recovered"])
        self.assertNotIn("complete", record)
        self.client.request.assert_called_once()

    def test_vm_stops_batch_if_final_evidence_cannot_be_saved(self):
        journal = self.configure_vm("Succeeded")
        replace_file = os.replace

        def replace(source, destination):
            if json.loads(source.read_text()).get("complete"):
                raise OSError("disk full")
            replace_file(source, destination)

        with self.assertRaisesRegex(RuntimeError, "final evidence could not be saved"):
            self.run_script("retest_vm_pressure.py", replace=replace)
        record = json.loads(journal.read_text())
        self.assertTrue(record["guest_recovered"])
        self.assertNotIn("complete", record)
        self.client.request.assert_called_once()
