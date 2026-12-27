import unittest
import importlib.util
from pathlib import Path
import sys


DIRECTORY = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("b03_recovery", DIRECTORY / "b03_recovery.py")
b03_recovery = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = b03_recovery
spec.loader.exec_module(b03_recovery)
recover_accepted_execute = b03_recovery.recover_accepted_execute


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

    def listing(self, _):
        value = next(self.listings)
        if isinstance(value, Exception):
            raise value
        return value

    def get(self, _):
        value = next(self.runs)
        if isinstance(value, Exception):
            raise value
        return {"properties": {"status": value}}


class B03RecoveryTests(unittest.TestCase):
    def test_recovers_through_discovery_observation_and_journal_failures(self):
        clock = Clock()
        scenario = "/workspaces/demo/scenarios/b03"
        run_id = scenario + "/runs/accepted"
        client = Client(
            [OSError("discovery"), [], [{"id": run_id}]],
            [OSError("observation"), "Running", "Succeeded"],
        )
        journal = {}
        calls = []

        recovered = recover_accepted_execute(
            client,
            scenario,
            "?api-version=test",
            set(),
            None,
            journal,
            lambda: (_ for _ in ()).throw(OSError("journal")),
            {"Succeeded", "Failed", "Canceled"},
            lambda deadline: calls.append(("restore", deadline, journal["run"]["properties"]["status"])),
            lambda deadline: calls.append(("verify", deadline)),
            timeout=30,
            clock=clock.monotonic,
            sleep=clock.sleep,
        )

        self.assertEqual(recovered, run_id)
        self.assertEqual([call[0] for call in calls], ["restore", "verify"])
        self.assertEqual(calls[0][2], "Succeeded")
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
                {"Succeeded", "Failed", "Canceled"},
                lambda deadline: restored.append(deadline),
                lambda deadline: None,
                timeout=10,
                clock=clock.monotonic,
                sleep=clock.sleep,
            )

        self.assertEqual(restored, [])


if __name__ == "__main__":
    unittest.main()
