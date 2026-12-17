# Kubernetes Platform Engineering · lab guides and files

Everything you need for the hands-on labs. It is already on your lab VM in `~/lab/course`.

**The story:** this week you are the new **platform team of Kestrel Goods**, a made-up online shop. The shop is the course app (a web tier and Redis, later PostgreSQL). Every module starts with a **ticket** from someone in the company, and the exercises are how you close it. By Friday the shop runs on the platform you built: from Git, through a gateway, with sign-in, logs and autoscaling. Tickets: KG-101 (Module 1) to KG-122 (Module 22, launch day).

> **Day 1, first 15 minutes: [START-HERE.md](START-HERE.md)** (connect to your lab VM, activate your Red Hat Developer Sandbox for Module 20).

> **Your track, kind or OKE:** your seat card says which. Every exercise starts with a **Where:** line that says which cluster to use ([cheat sheet, section 3](CHEATSHEET.md#3-clusters-contexts-and-names)).

> **Keep handy all week: [CHEATSHEET.md](CHEATSHEET.md)** ([PDF](CHEATSHEET.pdf)): connecting, the `lab` command, contexts, port rules and quick fixes.
>
> **New word? [GLOSSARY.md](GLOSSARY.md)** ([PDF](GLOSSARY.pdf)): every course term, module by module, with an A-Z index.

> **Want more depth? [reference/](reference/)**: the instructor's notes workbook (Docker, Kubernetes, Helm, CNI/CSI and more), optional reading.

## Lab guides

| Day | Module | Guide | Where (exercises) | Slides (PDF) |
|---|---|---|---|---|
| 1 | M1 · Lab platform and Kubernetes architecture | [m01/README.md](m01/README.md) | kind 7 | [m01-slides.pdf](slides/m01-slides.pdf) |
| 1 | M2 · Images, Pods, Deployments, Services and configuration | [m02/README.md](m02/README.md) | your track 7, OKE 2 | [m02-slides.pdf](slides/m02-slides.pdf) |
| 2 | M3 · Probes, requests and limits, QoS, namespaces and quotas | [m03/README.md](m03/README.md) | your track 2, kind 2 | [m03-slides.pdf](slides/m03-slides.pdf) |
| 2 | M4 · Pod lifecycle, rollouts, disruption budgets and labels | [m04/README.md](m04/README.md) | your track 3, kind 2 | [m04-slides.pdf](slides/m04-slides.pdf) |
| 2 | M5 · Scheduling: affinity, topology spread, taints, DaemonSets and static Pods | [m05/README.md](m05/README.md) | your track 4, kind 4 | [m05-slides.pdf](slides/m05-slides.pdf) |
| 2 | M6 · Helm basics, the metrics pipeline and the Horizontal Pod Autoscaler | [m06/README.md](m06/README.md) | your track 4, kind 1 | [m06-slides.pdf](slides/m06-slides.pdf) |
| 2 | M7 · Observability: Prometheus metrics and OpenTelemetry traces | [m07/README.md](m07/README.md) | kind 6 | [m07-slides.pdf](slides/m07-slides.pdf) |
| 3 | M8 · Event-driven autoscaling with KEDA | [m08/README.md](m08/README.md) | your track 4 | [m08-slides.pdf](slides/m08-slides.pdf) |
| 3 | M9 · Services deep dive and north-south traffic with Gateway API | [m09/README.md](m09/README.md) | your track 5 | [m09-slides.pdf](slides/m09-slides.pdf) |
| 3 | M10 · Deployment strategies and Argo Rollouts | [m10/README.md](m10/README.md) | kind 6 | [m10-slides.pdf](slides/m10-slides.pdf) |
| 3 | M11 · Istio: architecture, traffic management, resilience and mTLS | [m11/README.md](m11/README.md) | your track 5, kind 1 | [m11-slides.pdf](slides/m11-slides.pdf) |
| 3 | M12 · Storage: volumes, claims, StorageClasses and StatefulSets | [m12/README.md](m12/README.md) | your track 3, kind 2 | [m12-slides.pdf](slides/m12-slides.pdf) |
| 4 | M13 · RBAC, ServiceAccounts and NetworkPolicy | [m13/README.md](m13/README.md) | your track 5, kind 2 | [m13-slides.pdf](slides/m13-slides.pdf) |
| 4 | M14 · TLS with cert-manager, secrets with External Secrets | [m14/README.md](m14/README.md) | your track 4, OKE 1 | [m14-slides.pdf](slides/m14-slides.pdf) |
| 4 | M15 · Identity: OpenLDAP, Keycloak and OIDC | [m15/README.md](m15/README.md) | kind 5 | [m15-slides.pdf](slides/m15-slides.pdf) |
| 4 | M16 · API gateway: APISIX, with TLS and tokens | [m16/README.md](m16/README.md) | kind 5 | [m16-slides.pdf](slides/m16-slides.pdf) |
| 5 | M17 · Logging: from `kubectl logs` to a log pipeline | [m17/README.md](m17/README.md) | your track 3, kind 2, OKE 1 | [m17-slides.pdf](slides/m17-slides.pdf) |
| 5 | M18 · Helm chart authoring | [m18/README.md](m18/README.md) | your track 6, OKE 1 | [m18-slides.pdf](slides/m18-slides.pdf) |
| 5 | M19 · GitOps with Argo CD | [m19/README.md](m19/README.md) | kind 8 | [m19-slides.pdf](slides/m19-slides.pdf) |
| 5 | M20 · Distributions: OKE, OCNE and OpenShift basics | [m20/README.md](m20/README.md) | kind and OKE 2, OKE 1 | [m20-slides.pdf](slides/m20-slides.pdf) |
| 5 | M21 · Upgrades and patching | [m21/README.md](m21/README.md) | your track 1, kind 4 | [m21-slides.pdf](slides/m21-slides.pdf) |
| 5 | M22 · Capstone: how the tools fit together | [m22/README.md](m22/README.md) | kind 7, OKE 1 | [m22-slides.pdf](slides/m22-slides.pdf) |

More modules are added here as the course goes on. Each module ends with a clean-up step and starts from a small baseline: a running cluster, Metrics Server and the `localhost/web` image. If you fall behind, `lab start mN` brings you to the start of module N.

## Your lab VM in one minute

```
lab help      list the lab commands
lab status    your cluster, kubectl context and course version
lab cluster   delete and recreate your kind cluster (after a VM restart, or when it's broken)
lab update    refresh ~/lab/course, only when the instructor announces a fix
lab start m03  catch up to the start of a module, only if you're behind
```

| Folder | What it is |
|---|---|
| `~/lab/course/` | this repository, read-only: guides, YAML, the demo app |
| `~/lab/work/` | your own copies: copy a module folder here before you edit |
| `~/lab/cluster.yaml` | what `lab cluster` builds: 1 control plane + 3 workers (`~/lab/course/lib/cluster.yaml` wins when your instructor ships one) |

**Reading a guide on the VM:** open it in VS Code and press `Ctrl+Shift+V` for the formatted view, or open this repository on GitHub in Chrome. Commands copy exactly from either.

## What's in this repository

| Folder | Used in | What's in it |
|---|---|---|
| `m01/` | M1 | The lab guide |
| `m02/` | M2 | The lab guide, plus Pod, multi-container Pod, Redis, ConfigMap, Secret example and web Deployment + Services |
| `m02/oke/` | M2 | The web Deployment for the shared OKE cluster (image from OCIR) |
| `m03/` | M3 | The lab guide, the web tier with each probe added in turn, QoS/memory/CPU demo Pods, the storefront quota and the break-fix; `setup.sh` (catch-up) |
| `m20/` | M20 | The lab guide (kind vs OKE, OKE from the OCI side, OCNE, OpenShift on the Developer Sandbox) and the "it works on kind" break-fix |
| `m04/` | M4 | The lab guide, the web tier with rollout settings, polite/deaf shutdown Pods, a crash loop, the PDB; `setup.sh` (catch-up) |
| `m05/` | M5 | The lab guide, affinity and spread Deployments, a dedicated-node workload, a DaemonSet agent, a static Pod, priority classes |
| `m06/` | M6 | The lab guide, the web tier sized for autoscaling, the HPA; `setup.sh` (catch-up) |
| `m07/` | M7 | The lab guide, the shop with a traffic client, values for Prometheus and the Collector, the ServiceMonitor, rules and alert, Jaeger; `setup.sh` (catch-up) |
| `m08/` | M8 | The lab guide, a Redis queue and worker, the queue and cron ScaledObjects |
| `m09/` | M9 | The lab guide, web v1 and v2 with four Services, a NodePort, the Envoy Gateway setup and routes, the OKE NLB manifest; `setup.sh` (catch-up) |
| `m10/` | M10 | The lab guide, blue and green, the switch, A/B, mirror and canary routes, the Rollout and its AnalysisTemplate; `setup.sh` (installs Prometheus and the Gateway) |
| `m11/` | M11 | The lab guide, the mesh app (web v1 and v2, a client), subsets and routes, the timeout, mTLS and authorization policies; `setup.sh` (catch-up) |
| `m12/` | M12 | The lab guide, a claim and a writer Pod, a PostgreSQL StatefulSet, the break-fix claim |
| `m13/` | M13 | The lab guide, the deployer ServiceAccount and Role, a Pod that reads the API, the shop app and its NetworkPolicies |
| `m14/` | M14 | The lab guide, the lab CA issuers, the HTTPS proxy, the External Secrets objects for kind and for OCI Vault |
| `m15/` | M15 | The lab guide, Helm values for OpenLDAP and Keycloak, the directory's people and groups, and a small OIDC sign-in app |
| `m16/` | M16 | The lab guide, Helm values for APISIX and Keycloak, the shop's Ingress, API-key, TLS and token routes |
| `m21/` | M21 | The lab guide, a v1.35 cluster definition, an app with a PodDisruptionBudget, manifests with removed APIs |
| `m17/` | M17 | The lab guide, three web replicas, a log sink, Fluent Bit values and a JSON-logging Pod |
| `m18/` | M18 | The lab guide and the finished shop chart (`solution/shop/`) |
| `m19/` | M19 | The lab guide, Gitea, Argo CD values, the shop Application and an AppProject |
| `m22/` | M22 | The lab guide, the shop Application (automated) and its front door (certificate, TLS, token route) |
| `slides/` | All | The slide decks as PDFs, one per module (slides only); see [slides/README.md](slides/README.md) |
| `lib/` | M3 onwards | `catchup.sh`: shared functions for the `mN/setup.sh` catch-up scripts |
| `app/web/` | M2 onwards | The demo web tier (FastAPI + Redis) and its `Containerfile`; M3 adds the teaching hooks (`STARTUP_DELAY`, `/chaos/*`) |
