# B-03 deployment plan

## B-03 isolated namespace follow-on

The user requested removal of the B-03 authorization blocker. Provision a separate non-production Standard Service Bus namespace with public network access and local authentication disabled, one dedicated topic/subscription, and assign the existing management-only entity-state role to the Workspace identity at the isolated namespace only. Use an incremental ARM deployment, not the Platform state; the previously provisioned entities and queue remain untouched. Validate with the provider and review what-if for the exact four new resources before provisioning. Retarget the two existing B-03 configurations only, check both regional Actions and independent restoration. No public or SAS data-plane fallback and no Premium upgrade without approval.

2026-12-24: ARM provider-level validation passed. What-if showed exactly four creates (namespace, topic, subscription, namespace-scoped role assignment), with no updates or deletes. The verified role has only topic/subscription management read/write actions; namespace read is covered by the existing resource-group Reader.

2026-12-24: Incremental deployment succeeded; Azure confirmed public network access and SAS disabled. Retargeted only the existing B-03 configurations. After an explicit Workspace Discover, both native validations succeeded. The two discrete Actions each ran once and were explicitly restored; management-plane observations confirmed `Active → Disabled → Active` for both. The original namespace entities remained Active. Message delivery was not tested.

Status: Validated

## 1. Overview

- Environment: existing non-production Azure Service Bus Premium namespace and Chaos Studio Workspace.
- Recipe: `terraform`, using the existing Platform root and state; no backend migration and no new application.
- Approval: user approved proceeding with the B-03-only plan on 2026-12-24.

## 2. Scope

Complete the B-03 Service Bus resilience case in the existing non-production environment. The platform change is limited to two new child entities in the existing Service Bus namespace: `chaos-b03-topic` and `chaos-b03-subscription`. No replacements, deletes, or updates to existing platform resources are approved.

## 3. Deployment approach

Use the existing Azure account and the already reviewed saved plan in the private deployment directory. Recheck that its only managed changes are the two exact child creates and that it matches the owning Platform state. Stop if the plan has become stale or has a change outside this scope. Do not regenerate an unrestricted plan for application.

## 4. Security and ownership

Keep the namespace, queue, network and state unchanged except for the two new state-managed children. Do not put Azure IDs, credentials or Terraform plan JSON in public documentation. Any subsequent Chaos RBAC must grant only the management-plane operations and scopes needed for the dedicated entities; do not extend the existing queue grant or reuse a broad built-in role.

## 5. Verification and recovery

Confirm Azure and state report the two exact new child resources, and confirm both are Active. Chaos changes are a subsequent step: use two new scenarios in the existing Workspace, validate the exact target before running, verify independent message delivery and recovery, and do not trigger either discrete action unless recovery of the exact original state is verified as available.

## 6. Runtime

This change creates two Service Bus metadata entities only. It adds no Node.js application, container, or runtime.

## 7. Validation Proof

2026-12-24: `validate-terraform.sh` passed against the existing Platform root with readonly provider lockfile and B-03-only plan arguments. An independent `terraform show -json` check confirmed the exact two child creates on both the validation plan and the approved saved plan. `terraform test -filter=tests/coverage.tftest.hcl` passed 14/14. The saved plan adds no RBAC assignments; any later Chaos permission change requires its own verification. Read-only Azure checks found no naming collision and confirmed both regional actions are Discrete.

- [x] All validation checks pass for the two-child Platform plan
  - [x] Terraform and Azure CLI installed; correct subscription authenticated.
  - [x] Existing state backend accessible; initialized without changing provider versions.
  - [x] Terraform formatting and configuration validation pass.
  - [x] Planned actions and state ownership reviewed.
  - [x] Template variable scan passed; JSON input check skipped because this plan uses HCL inputs.
  - [x] Node.js runtime requirement is not applicable.

## Deployment result

2026-12-24: applied the approved saved plan: 2 added, 0 changed, 0 destroyed. Terraform state lists both child resources. Azure reported the exact topic, subscription and original queue as Active. No Chaos Scenario or RBAC change was part of this deployment.

## AKS HTTP fixture follow-on

Approved on 2026-12-24 for the existing private AKS and the Chaos extension's existing `chaos-targets` namespace. Create a two-replica non-root NGINX Deployment, a ClusterIP Service, and one time-limited baseline Job. The Job succeeds only after 60 successful HTTP requests. Use the pinned Linux amd64 image. No AKS infrastructure, network, or existing workload changes are authorized.

Connect through the approved jumpserver using TLS and managed identity. Use a separate, temporary deployment grant limited to this namespace and to Deployments, Services, and Jobs; verify and remove the grant after the rollout, preserving the existing inventory role. Require Kubernetes server-side dry-runs and prohibit updating a same-name Deployment or Service. Verify two Ready replicas, two ready Service endpoints, a successful Job, and no public service exposure. No fault execution is part of this deployment.

2026-12-24 result: manifest isolation and image digest checked; all three server-side dry-runs passed. Created the Deployment and ClusterIP Service. Verified two Ready Pods on distinct User nodes and two Ready endpoints. The baseline Job completed all 60 requests. The temporary namespace grant was removed and cluster-scoped inventory access was retained.
