import argparse
from http.client import HTTPException
import json
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit

from run_native_case import (
    Client, DEFAULT_CONFIG_DIR, RETRYABLE_MANAGEMENT_STATUS, TERMINAL, az, create_journal, load_inputs,
    save_observation, utc, wait_for_terminal_run,
)

VM_TERMINAL = TERMINAL | {"PartiallySucceeded"}

os.umask(0o077)
parser = argparse.ArgumentParser(description="Preflight or serially exercise the two bounded VM pressure scenarios")
parser.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG_DIR)
parser.add_argument("--report", type=Path, required=True)
parser.add_argument("--execute", action="store_true")
args = parser.parse_args()
if not __debug__:
    parser.error("Python optimization disables required execution safeguards")
v, w = load_inputs(args.config_dir)
c = Client(v)
q = "?api-version=2026-11-01"
root = args.report.parent
if root.stat().st_mode & 0o077:
    parser.error("Report directory must be private")
matrix = json.loads(args.report.read_text())["scenarios"]
sa = ["--subscription", v["subscription_id"]]
names = ("v03-vm-cpu-pressure", "v04-vm-memory-pressure")
vm = matrix[names[0]]["target"]
assert vm.lower() == matrix[names[1]]["target"].lower() and vm.split("/")[-1] == "chaos-rocketmq"
health_url = vm + "/providers/Microsoft.ResourceHealth/availabilityStatuses/current?api-version=2025-05-01"


class GuestNotReady(RuntimeError):
    pass


def guest_ready():
    r = az(["vm", "run-command", "invoke", *sa, "--ids", vm, "--command-id", "RunShellScript", "--scripts",
            "set -eu\nss -ltnH 'sport = :9876' | grep -q LISTEN\n"
            "ss -ltnH 'sport = :10911' | grep -q LISTEN\n"
            "awk '/MemAvailable:/ { if ($2 < 262144) exit 1; found=1 } END { if (!found) exit 1 }' /proc/meminfo\n"
            "printf 'GUEST_HEALTH_OK\\n'"])
    if not any("GUEST_HEALTH_OK" in value["message"].splitlines() for value in r["value"]):
        raise GuestNotReady("RocketMQ listeners or available guest memory have not recovered")
    if c.get(health_url)["properties"]["availabilityState"] != "Available":
        raise GuestNotReady("VM Resource Health is not Available")


def wait_for_guest_recovery():
    deadline = time.monotonic() + 180
    last_error = None
    while time.monotonic() < deadline:
        try:
            guest_ready()
            return
        except (GuestNotReady, OSError, HTTPException, subprocess.SubprocessError) as error:
            if isinstance(error, HTTPError) and error.code not in RETRYABLE_MANAGEMENT_STATUS:
                raise
            last_error = error
        delay = min(5, deadline - time.monotonic())
        if delay > 0:
            time.sleep(delay)
    raise TimeoutError("RocketMQ and Resource Health were not verified after the terminal Run") from last_error


def accepted_run_id(headers, scenario_id, configuration_id, previous):
    location = next((value for key, value in headers.items() if key.lower() == "location"), "")
    url = urlsplit(location)
    parent, _, name = url.path.rpartition("/")
    if (url.scheme != "https" or url.netloc.lower() != "management.azure.com" or url.fragment
            or parent.lower() not in {scenario_id.lower() + "/runs", configuration_id.lower() + "/runs"}
            or not re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", name)):
        raise ValueError("Execute did not identify an approved Run in Location; never replay Execute")
    run_id = scenario_id + "/runs/" + name
    if run_id.lower() in {item.lower() for item in previous}:
        raise ValueError("Execute Location identified a pre-existing Run; never replay Execute")
    return run_id


for name, action_id in zip(names, ("cpuPressure", "physicalMemoryPressure")):
    sid = w + "/scenarios/" + name
    cid = sid + "/configurations/approved-targets"
    cfg = c.get(cid + q)["properties"]
    assert cfg == matrix[name]["binding"] and cfg["resourceTargeting"]["include"]["resources"] == [vm]
    action, = c.get(sid + q)["properties"]["actions"]
    assert action["actionId"].lower() == f"microsoft-compute-{action_id}/1.0".lower()
    assert action["duration"] == "PT1M" and {a["key"]: a["value"] for a in action["parameters"]} == {
        "duration": "PT1M", "pressureLevel": "10",
    }
    validation = c.operation(cid + "/validate" + q)["properties"]
    assert validation["status"] == "Succeeded" and not validation["errors"]
    assert {x["id"].lower() for x in validation["resources"]} == {vm.lower()}
    view = az(["vm", "get-instance-view", *sa, "--ids", vm])["instanceView"]
    assert any(x["code"] == "PowerState/running" for x in view["statuses"])
    assert any("chaos.linuxagent" in x["type"].lower() and
               any(p["code"] == "ProvisioningState/succeeded" for p in x["statuses"]) for x in view["extensions"])
    guest_ready()
    if not args.execute:
        print(name, "preflight passed; no Execute sent", flush=True)
        continue
    with ThreadPoolExecutor(max_workers=6) as pool:
        histories = pool.map(lambda s: c.listing(s["id"] + "/runs" + q), c.listing(w + "/scenarios" + q))
        assert all(run["properties"]["status"] in VM_TERMINAL for page in histories for run in page)
    previous = {x["id"] for x in c.listing(sid + "/runs" + q)}
    path = root / (name + ".private.json")
    record = {"scenario": name, "baseline": "Ready", "validation": validation,
              "previous_run_ids": sorted(previous), "execute_attempt": utc()}
    create_journal(path, record)

    def save():
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, indent=2))
        os.replace(tmp, path)

    try:
        status, headers, body = c.request(cid + "/execute" + q, "POST")
    except (OSError, HTTPException, json.JSONDecodeError) as error:
        raise RuntimeError("Execute response unavailable; inspect the existing Run history, never replay Execute") from error
    record["execute_response"] = {"status": status, "headers": headers, "body": body}
    save_observation(record, save, "execute_response")
    if status != 202:
        raise RuntimeError("Execute did not return documented acceptance; never replay Execute")
    print(name, "Execute accepted", flush=True)
    run_id = accepted_run_id(headers, sid, cid, previous)
    record["run_id"] = run_id
    run = wait_for_terminal_run(c, run_id + q, record, save, VM_TERMINAL, time.monotonic() + 420)
    if run["id"].lower() != run_id.lower():
        raise ValueError("Run response did not match Execute Location")
    wait_for_guest_recovery()
    record["guest_recovered"] = True
    save()
    properties = run["properties"]
    summaries = properties.get("scenarioRunSummary", [])
    if properties["status"] != "Succeeded" or len(summaries) != 1 or summaries[0]["state"] != "Succeeded":
        raise RuntimeError("VM Run/action did not succeed; guest recovery was verified")
    if {x["id"].lower() for x in summaries[0]["resources"]} != {vm.lower()}:
        raise ValueError("Completed VM action did not report the exact approved target")
    record["complete"] = True
    try:
        save()
    except OSError as error:
        raise RuntimeError("Guest recovery verified, but final evidence could not be saved; never replay Execute") from error
    print(name, "native action succeeded; RocketMQ listeners and Resource Health recovered", flush=True)
