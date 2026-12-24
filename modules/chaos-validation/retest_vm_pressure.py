import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from run_native_case import Client, DEFAULT_CONFIG_DIR, TERMINAL, az, create_journal, load_inputs, utc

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


def guest_ready():
    r = az(["vm", "run-command", "invoke", *sa, "--ids", vm, "--command-id", "RunShellScript", "--scripts",
            "set -eu\nss -ltnH 'sport = :9876' | grep -q LISTEN\n"
            "ss -ltnH 'sport = :10911' | grep -q LISTEN\n"
            "awk '/MemAvailable:/ { if ($2 < 262144) exit 1; found=1 } END { if (!found) exit 1 }' /proc/meminfo\n"
            "printf 'GUEST_HEALTH_OK\\n'"])
    assert any("GUEST_HEALTH_OK" in value["message"].splitlines() for value in r["value"])
    assert c.get(health_url)["properties"]["availabilityState"] == "Available"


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
        assert all(run["properties"]["status"] in TERMINAL for page in histories for run in page)
    previous = {x["id"] for x in c.listing(sid + "/runs" + q)}
    path = root / (name + ".private.json")
    record = {"scenario": name, "baseline": "Ready", "validation": validation,
              "previous_run_ids": sorted(previous), "execute_attempt": utc()}
    create_journal(path, record)

    def save():
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, indent=2))
        os.replace(tmp, path)

    status, headers, body = c.request(cid + "/execute" + q, "POST")
    record["execute_response"] = {"status": status, "headers": headers, "body": body}
    save()
    assert status == 202
    print(name, "Execute accepted", flush=True)
    end = time.monotonic() + 420
    run_id = None
    while time.monotonic() < end:
        if run_id is None:
            new = [x["id"] for x in c.listing(sid + "/runs" + q) if x["id"] not in previous]
            assert len(new) <= 1
            if new:
                run_id, = new
                assert run_id.lower().startswith((sid + "/runs/").lower())
                record["run_id"] = run_id
        if run_id:
            record["run"] = c.get(run_id + q)
            save()
            if record["run"]["properties"]["status"] in TERMINAL:
                break
        time.sleep(5)
    else:
        raise TimeoutError("Follow the accepted Run to terminal; no replay")
    guest_ready()
    record["guest_recovered"] = True
    save()
    run = record["run"]["properties"]
    summary, = run["scenarioRunSummary"]
    assert run["status"] == summary["state"] == "Succeeded"
    assert {x["id"].lower() for x in summary["resources"]} == {vm.lower()}
    record["complete"] = True
    save()
    print(name, "native action succeeded; RocketMQ listeners and Resource Health recovered", flush=True)
