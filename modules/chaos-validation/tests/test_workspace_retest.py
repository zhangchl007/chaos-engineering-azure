import json
import unittest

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
