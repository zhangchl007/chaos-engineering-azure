import time

from run_native_case import WORKSPACE_TERMINAL, wait_for_terminal_run


def discover_new_run(scenario_id, runs, previous):
    previous_keys = {run_id.lower() for run_id in previous}
    candidates = {}
    for run in runs:
        run_id = run["id"]
        run_key = run_id.lower()
        if run_key not in previous_keys:
            candidates.setdefault(run_key, run_id)
    if len(candidates) > 1:
        raise RuntimeError("Multiple new Runs found; refusing ambiguous restoration")
    if candidates:
        run_id, = candidates.values()
        parent, _, name = run_id.rpartition("/")
        if parent.lower() != scenario_id.lower() + "/runs" or not name:
            raise ValueError("Discovered Run is outside the approved Scenario")
        return run_id
    return None


def recover_accepted_execute(
    client,
    scenario_id,
    query,
    previous,
    run_id,
    journal,
    save,
    restore,
    verify,
    timeout=300,
    clock=time.monotonic,
    sleep=time.sleep,
):
    deadline = clock() + timeout
    try:
        while run_id is None and clock() < deadline:
            try:
                run_id = discover_new_run(scenario_id, client.listing(scenario_id + "/runs" + query), previous)
                if run_id is not None:
                    journal["run_id"] = run_id
            except Exception as error:
                journal.setdefault("recovery_errors", []).append(
                    {"phase": "identify_run", "error": type(error).__name__, "message": str(error)}
                )
                if isinstance(error, (RuntimeError, ValueError)):
                    raise
            if run_id is None:
                sleep(5)
        if run_id is None:
            raise TimeoutError("Accepted Execute did not expose its Run before the recovery deadline")

        wait_for_terminal_run(client, run_id + query, journal, save, WORKSPACE_TERMINAL, deadline, clock, sleep)

        restore(clock() + timeout)
        verify(clock() + timeout)
        journal["restored"] = True
        return run_id
    except Exception as error:
        journal.setdefault("recovery_errors", []).append(
            {"phase": "accepted_execute_recovery", "error": type(error).__name__, "message": str(error)}
        )
        raise
    finally:
        try:
            save()
        except Exception as error:
            journal.setdefault("journal_errors", []).append(
                {"phase": "recovery_save", "error": type(error).__name__, "message": str(error)}
            )
