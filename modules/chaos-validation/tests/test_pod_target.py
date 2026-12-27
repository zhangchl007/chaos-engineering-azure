import unittest

from check_pod_target import WORKLOAD_LABEL, check_target


def fixtures():
    def controller(kind, name):
        return [{"kind": kind, "name": name, "uid": name, "controller": True}]

    rows = {}
    for name in ("target", "control"):
        labels = {WORKLOAD_LABEL: name}
        key = ("--selector", f"{WORKLOAD_LABEL}={name}")
        rows["deployments", *key] = {"items": [{
            "metadata": {"name": name, "uid": name},
            "spec": {"replicas": 1, "selector": {"matchLabels": labels},
                     "template": {"metadata": {"labels": labels}}},
        }]}
        rs = name + "-rs"
        rows["pods", *key] = {"items": [{
            "metadata": {"uid": name + "-pod", "ownerReferences": controller("ReplicaSet", rs)},
            "status": {"conditions": [{"type": "Ready", "status": "True"}]},
            "spec": {"nodeName": name + "-node"},
        }]}
        rows["replicaset", rs] = {
            "metadata": {"uid": rs, "ownerReferences": controller("Deployment", name)},
        }
    return rows


class PodTargetTests(unittest.TestCase):
    def check(self, rows):
        return check_target(lambda *args: rows[args], target="target", control="control")

    def test_distinct_single_replica_deployments_are_eligible_for_further_validation(self):
        self.assertEqual(self.check(fixtures()), f"{WORKLOAD_LABEL}=target")

    def test_one_pod_match_does_not_override_deployment_scope(self):
        for deployments, replicas, message in (
            (0, 1, "exactly one Deployment"),
            (1, 2, "one replica"),
        ):
            with self.subTest(deployments=deployments, replicas=replicas):
                rows = fixtures()
                items = rows["deployments", "--selector", f"{WORKLOAD_LABEL}=target"]["items"]
                items[0]["spec"]["replicas"] = replicas
                del items[deployments:]
                with self.assertRaisesRegex(ValueError, message):
                    self.check(rows)

    def test_control_pod_from_target_workload_is_rejected(self):
        rows = fixtures()
        rows["replicaset", "control-rs"]["metadata"]["ownerReferences"][0]["uid"] = "target"
        with self.assertRaisesRegex(ValueError, "does not belong"):
            self.check(rows)

    def test_target_and_control_on_the_same_node_are_rejected(self):
        rows = fixtures()
        rows["pods", "--selector", f"{WORKLOAD_LABEL}=control"]["items"][0]["spec"]["nodeName"] = "target-node"
        with self.assertRaisesRegex(ValueError, "different nodes"):
            self.check(rows)
