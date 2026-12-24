import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from run_native_case import Client, DEFAULT_CONFIG_DIR, create_journal, load_inputs, utc


API = "?api-version=2026-11-01"
SCENARIOS = frozenset("""
b01-servicebus-send-disabled b02-servicebus-receive-disabled
b03-servicebus-topic-disabled b03-servicebus-subscription-disabled
h01-eventhub-send-disabled h02-eventhub-disabled
k01-single-http-pod-delete k02-api-cpu-pressure k03-api-memory-pressure
k04-api-network-latency k05-api-network-loss
m01-mysql-ha-failover m02-mysql-restart n07-single-user-node-shutdown
p01-postgresql-planned-failover p02-postgresql-forced-failover
r01-legacy-redis-primary-reboot r02-legacy-redis-secondary-reboot
v03-vm-cpu-pressure v04-vm-memory-pressure v09-private-vm-restart
""".split())


def exact_target(name, target, validation):
    resources = {x["id"].lower() for x in validation["resources"]}
    plan = json.loads(validation.get("executionPlanJson") or "{}")
    actions = list(plan.get("actions", {}).values())
    if len(actions) != 1:
        return False
    action, = actions
    details = action["properties"]
    if (action["skip"] if "skip" in action else details.get("skip")) is not False:
        return False
    if name.startswith("k"):
        external = action.get("externalResource") or details.get("externalResource") or {}
        return not resources and external.get("resourceId", "").lower() == target.lower()
    return resources == {target.lower()}


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="Validate the 21 configured Workspace Scenarios; never execute faults")
    parser.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG_DIR)
    parser.add_argument("--output", type=Path, required=True, help="New private report file in an existing private directory")
    args = parser.parse_args()
    if args.output.exists() or args.output.parent.stat().st_mode & 0o077:
        parser.error("Report must be a new file in a directory accessible only to the operator")
    variables, workspace = load_inputs(args.config_dir)
    client = Client(variables)
    scenes = {s["name"]: s for s in client.listing(workspace + "/scenarios" + API) if s["name"] in SCENARIOS}
    if scenes.keys() != SCENARIOS:
        raise ValueError("Configured scenario missing: " + ", ".join(sorted(SCENARIOS - scenes.keys())))

    def check(name):
        scene = scenes[name]
        cid = scene["id"] + "/configurations/approved-targets"
        cfg = client.get(cid + API)["properties"]
        target, = cfg["resourceTargeting"]["include"]["resources"]
        result = client.operation(cid + "/validate" + API)["properties"]
        exact = exact_target(name, target, result)
        print(name, result["status"], "exact configured target:", exact, flush=True)
        return name, {"target": target, "binding": cfg, "scene": scene["properties"],
                      "validation": result, "exact": exact}

    with ThreadPoolExecutor(max_workers=4) as pool:
        report = dict(pool.map(check, sorted(scenes)))
    create_journal(args.output, {"timestamp": utc(), "scenarios": report})
    if not all(row["exact"] and row["validation"]["status"] == "Succeeded" and not row["validation"]["errors"]
               for row in report.values()):
        raise SystemExit("One or more validations failed; see the private report. No Execute sent.")


if __name__ == "__main__":
    main()
