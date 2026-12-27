import argparse
import json
import re
import subprocess
import sys


NAMESPACE = "chaos-targets"
WORKLOAD_LABEL = "app.kubernetes.io/name"


def one(items, message):
    if len(items) != 1:
        raise ValueError(message)
    return items[0]


def owner(obj, kind):
    return one(
        [ref for ref in obj["metadata"].get("ownerReferences", [])
         if ref.get("controller") is True and ref["kind"] == kind],
        f"Expected exactly one {kind} controller",
    )


def ready(pod):
    return not pod["metadata"].get("deletionTimestamp") and any(
        item["type"] == "Ready" and item["status"] == "True"
        for item in pod.get("status", {}).get("conditions", [])
    )


def check_target(get, *, target, control):
    if target == control or not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", value)
        for value in (target, control)
    ):
        raise ValueError("Expected two distinct, DNS-label workload names")

    identities = []
    for name in (target, control):
        selector = f"{WORKLOAD_LABEL}={name}"
        deployment = one(
            get("deployments", "--selector", selector)["items"],
            "Selector must match exactly one Deployment, not just a Pod",
        )
        metadata, spec = deployment["metadata"], deployment["spec"]
        if (metadata["name"] != name or metadata.get("deletionTimestamp")
                or spec["replicas"] != 1
                or spec["selector"] != {"matchLabels": {WORKLOAD_LABEL: name}}
                or spec["template"]["metadata"]["labels"].get(WORKLOAD_LABEL) != name):
            raise ValueError("Each selected Deployment must have one replica and a dedicated selector")
        pod = one(get("pods", "--selector", selector)["items"], "Selector must match exactly one Pod")
        if not ready(pod):
            raise ValueError("Selected Pod is not Ready")
        ref = owner(pod, "ReplicaSet")
        rs = get("replicaset", ref["name"])
        if (rs["metadata"]["uid"] != ref["uid"]
                or owner(rs, "Deployment")["uid"] != metadata["uid"]):
            raise ValueError("Pod does not belong to the selected Deployment")
        identities.append((metadata["uid"], pod["metadata"]["uid"], pod["spec"]["nodeName"]))
    (target_deployment, target_pod, target_node), (control_deployment, control_pod, control_node) = identities
    if target_deployment == control_deployment or target_pod == control_pod:
        raise ValueError("Target and control must be different Pods in different Deployments")
    if not target_node or not control_node or target_node == control_node:
        raise ValueError("Target and control must be on different nodes")
    return f"{WORKLOAD_LABEL}={target}"


def main():
    parser = argparse.ArgumentParser(description="Read-only isolation check for a single AKS Deployment Pod")
    parser.add_argument("--context", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--control", required=True)
    args = parser.parse_args()

    def get(*resource_args):
        return json.loads(subprocess.check_output(
            ["kubectl", "--context", args.context, "--namespace", NAMESPACE,
             "--request-timeout=15s", "get", *resource_args, "-o", "json"],
            timeout=20,
        ))

    try:
        selector = check_target(get, target=args.target, control=args.control)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        print(f"Pod isolation check failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"namespace": NAMESPACE, "appKind": "deployment", "labelSelector": selector}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
