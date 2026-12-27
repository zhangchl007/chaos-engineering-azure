from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from b03_recovery import discover_new_run, recover_accepted_execute


class Clock:
    def __init__(self):
        self.now = 0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class Client:
    def __init__(self, listings, runs):
        self.listings = iter(listings)
        self.runs = iter(runs)
        self.run_urls = []

    def listing(self, _):
        value = next(self.listings)
        if isinstance(value, Exception):
            raise value
        return value

    def get(self, url):
        self.run_urls.append(url)
        value = next(self.runs)
        if isinstance(value, Exception):
            raise value
        return {"properties": {"status": value}}


class B03RecoveryTests(unittest.TestCase):
    def test_recovers_through_discovery_observation_and_journal_failures(self):
        clock = Clock()
        scenario = "/workspaces/demo/scenarios/b03"
        old = scenario + "/runs/historical"
        run_id = scenario + "/runs/Accepted"
        client = Client(
            [OSError("discovery"), [{"id": old.upper()}],
             [{"id": old.upper()}, {"id": run_id}, {"id": run_id.lower()}]],
            [OSError("observation"), "Running", "PartiallySucceeded"],
        )
        journal = {}
        calls = []

        recovered = recover_accepted_execute(
            client,
            scenario,
            "?api-version=test",
            {old},
            None,
            journal,
            lambda: (_ for _ in ()).throw(OSError("journal")),
            lambda deadline: calls.append(("restore", deadline, journal["run"]["properties"]["status"])),
            lambda deadline: calls.append(("verify", deadline)),
            timeout=30,
            clock=clock.monotonic,
            sleep=clock.sleep,
        )

        self.assertEqual(recovered, run_id)
        self.assertEqual(client.run_urls, [run_id + "?api-version=test"] * 3)
        self.assertEqual([call[0] for call in calls], ["restore", "verify"])
        self.assertEqual(calls[0][2], "PartiallySucceeded")
        self.assertTrue(journal["restored"])
        self.assertTrue(journal["journal_errors"])

    def test_does_not_restore_before_terminal_status(self):
        clock = Clock()
        scenario = "/workspaces/demo/scenarios/b03"
        run_id = scenario + "/runs/accepted"
        restored = []

        with self.assertRaisesRegex(TimeoutError, "did not reach terminal"):
            recover_accepted_execute(
                Client([], ["Running", "Running"]),
                scenario,
                "?api-version=test",
                set(),
                run_id,
                {},
                lambda: None,
                lambda deadline: restored.append(deadline),
                lambda deadline: None,
                timeout=10,
                clock=clock.monotonic,
                sleep=clock.sleep,
            )

        self.assertEqual(restored, [])

    def test_distinct_new_runs_remain_ambiguous(self):
        scenario = "/workspaces/demo/scenarios/b03"
        runs = [{"id": scenario + "/runs/first"}, {"id": scenario.upper() + "/runs/second"}]
        with self.assertRaisesRegex(RuntimeError, "Multiple new Runs"):
            discover_new_run(scenario, runs, set())


if __name__ == "__main__":
    unittest.main()
