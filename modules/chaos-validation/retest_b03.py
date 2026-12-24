import argparse
import fnmatch
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from run_native_case import Client, DEFAULT_CONFIG_DIR, TERMINAL, az, create_journal, load_inputs, utc

os.umask(0o077)
parser = argparse.ArgumentParser(description="Preflight or serially execute the isolated B-03 variants")
parser.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG_DIR)
parser.add_argument("--report", type=Path, required=True)
parser.add_argument("--isolation-evidence", type=Path, required=True)
parser.add_argument("--execute", action="store_true")
args = parser.parse_args()
if not __debug__:
    parser.error("Python optimization disables required execution safeguards")
v, w = load_inputs(args.config_dir)
c = Client(v)
q = "?api-version=2026-11-01"
sb = "?api-version=2024-01-01"
root = args.report.parent
if root.stat().st_mode & 0o077:
    parser.error("Report directory must be private")
matrix = json.loads(args.report.read_text())["scenarios"]
source = args.isolation_evidence
namespace = json.loads((source / "deployment.private.json").read_text())["properties"]["outputs"]["namespaceId"]["value"]
topic, subscription = "chaos-b03-topic", "chaos-b03-subscription"
topic_id = namespace + "/topics/" + topic
entities = [topic_id, topic_id + "/subscriptions/" + subscription]
props = c.get(namespace + sb)["properties"]
assert props["publicNetworkAccess"] == "Disabled" and props["disableLocalAuth"]
rg = namespace.split("/")[4]
ns_name = namespace.split("/")[-1]
sa = ["--subscription", v["subscription_id"]]
old_configs = json.loads((source / "configuration-before.private.json").read_text())
old_ns = next(iter(old_configs.values()))["resourceTargeting"]["include"]["resources"][0]
assert old_ns.lower() != namespace.lower()
controls = [old_ns + x[len(namespace):] for x in entities]
controls += [x["id"] for x in c.listing(old_ns + "/queues" + sb)]
if args.execute:
    permissions = c.listing(namespace + "/providers/Microsoft.Authorization/permissions?api-version=2022-04-01")
    for operation in ("topics/write", "topics/subscriptions/write"):
        operation = f"microsoft.servicebus/namespaces/{operation}"
        if not any(any(fnmatch.fnmatchcase(operation, x.lower()) for x in p["actions"])
                   and not any(fnmatch.fnmatchcase(operation, x.lower()) for x in p["notActions"])
                   for p in permissions):
            raise SystemExit("Operator is missing entity restoration write permission")


def state(resource):
    return c.get(resource + sb)["properties"]["status"]


for index, label in enumerate(("topic", "subscription")):
    name = f"b03-servicebus-{label}-disabled"
    sid = w + "/scenarios/" + name
    cid = sid + "/configurations/approved-targets"
    cfg = c.get(cid + q)["properties"]
    assert cfg == matrix[name]["binding"] and cfg["resourceTargeting"]["include"]["resources"] == [namespace]
    action, = c.get(sid + q)["properties"]["actions"]
    expected = {"topics": json.dumps([topic])} if index == 0 else {
        "topic": topic, "subscriptions": json.dumps([subscription]),
    }
    assert {x["key"]: x["value"] for x in action["parameters"]} == dict(expected, desiredState="Disabled")
    assert action["actionId"] == f"microsoft-servicebus-change{label}state/1.0"
    result = c.operation(cid + "/validate" + q)["properties"]
    assert result["status"] == "Succeeded" and not result["errors"] and {
        x["id"].lower() for x in result["resources"]
    } == {namespace.lower()}
    assert all(state(r) == "Active" for r in entities + controls)
    if not args.execute:
        print(name, "preflight passed; no Execute sent", flush=True)
        continue
    with ThreadPoolExecutor(max_workers=6) as pool:
        histories = pool.map(lambda s: c.listing(s["id"] + "/runs" + q), c.listing(w + "/scenarios" + q))
        assert all(run["properties"]["status"] in TERMINAL for page in histories for run in page)
    previous = {x["id"] for x in c.listing(sid + "/runs" + q)}
    target = entities[index]
    path = root / (name + ".private.json")
    journal = {"scenario": name, "previous_run_ids": sorted(previous), "samples": [], "execute_attempt": utc()}
    create_journal(path, journal)

    def save():
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(journal, indent=2))
        os.replace(tmp, path)

    status, headers, body = c.request(cid + "/execute" + q, "POST")
    journal["execute_response"] = {"status": status, "headers": headers, "body": body}
    save()
    assert status == 202
    print(name, "Execute accepted", flush=True)
    end = time.monotonic() + 300
    run_id = None
    while time.monotonic() < end:
        journal["samples"].append([utc(), state(target)])
        if run_id is None:
            new = [x["id"] for x in c.listing(sid + "/runs" + q) if x["id"] not in previous]
            assert len(new) <= 1
            if new:
                run_id, = new
                assert run_id.lower().startswith((sid + "/runs/").lower())
                journal["run_id"] = run_id
        if run_id:
            journal["run"] = c.get(run_id + q)
        save()
        if run_id and journal["run"]["properties"]["status"] in TERMINAL:
            break
        time.sleep(5)
    else:
        raise TimeoutError("Observe the existing Run to terminal before restoration; never replay Execute")
    actual = state(target)
    journal["samples"].append([utc(), actual])
    save()
    if actual == "Disabled":
        command = ["servicebus", "topic"] + (["subscription"] if index else [])
        command += ["update", *sa, "-g", rg, "--namespace-name", ns_name, "--status", "Active"]
        command += ["--topic-name", topic, "--name", subscription] if index else ["--name", topic]
        az(command)
    assert all(state(r) == "Active" for r in entities + controls)
    journal["restored"] = True
    save()
    run = journal["run"]["properties"]
    summary, = run["scenarioRunSummary"]
    assert run["status"] == summary["state"] == "Succeeded"
    assert {x["id"].lower() for x in summary["resources"]} == {namespace.lower()}
    assert any(s == "Disabled" for _, s in journal["samples"])
    journal["complete"] = True
    save()
    print(name, "Active -> Disabled -> Active; original controls Active", flush=True)
