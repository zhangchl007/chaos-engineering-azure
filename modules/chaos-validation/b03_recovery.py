import time

from run_native_case import wait_for_terminal_run


def recover_accepted_execute(
    client,
    scenario_id,
    query,
    previous,
    run_id,
    journal,
    save,
    terminal,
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
                candidates = [
                    item["id"]
                    for item in client.listing(scenario_id + "/runs" + query)
                    if item["id"] not in previous
                ]
                if len(candidates) > 1:
                    raise RuntimeError("Multiple new Runs found; refusing ambiguous restoration")
                if candidates:
                    run_id = candidates[0]
                    if not run_id.lower().startswith((scenario_id + "/runs/").lower()):
                        raise ValueError("Discovered Run is outside the approved Scenario")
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

        wait_for_terminal_run(client, run_id + query, journal, save, terminal, deadline, clock, sleep)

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
