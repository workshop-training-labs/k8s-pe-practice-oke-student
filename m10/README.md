# M10 · Deployment strategies and Argo Rollouts

You release the same small change in four ways: blue/green, A/B, shadow traffic and canary. Then you hand the canary to Argo Rollouts, which asks Prometheus at every step whether the new version is healthy. It finishes a good release by itself, and takes a bad one back before most customers notice.

> **Ticket KG-110** · from: the storefront team lead
>
> "Release 1.2 worked on our laptops and failed one order in five for real customers. It took us half an hour to notice. I want a release that stops itself."
>
> **Done when:** a good release reaches all customers without anyone's help (Exercise 4), and the bad one goes back by itself (Exercise 5).

**Time:** about 2 hours 30 minutes.

Key terms: [GLOSSARY.md#m10](../GLOSSARY.md#m10)

**You need:** Prometheus (M7) and Envoy Gateway (M9) on your kind cluster, and `localhost/web:1.0`, `1.1` and `1.2`. You installed both by hand in their own modules; here `lab start m10` puts them back.

Names with random suffixes, times and measured numbers will differ on yours.

## The idea behind this module

**Deploying is not releasing.** *Deploying* puts a new version on the cluster. *Releasing* sends customers to it. A rolling update (M4) does both at once, which is why it is simple and why a bad version reaches people immediately. Every strategy below pulls the two apart, and differs only in **who sees the new version first**:

| Strategy | Who sees the new version | Way back | Extra Pods | Good for |
|---|---|---|---|---|
| Rolling update (M4) | a growing share, by number of Pods | another rollout, minutes | a few | small, safe changes |
| **Blue/green** | nobody, then everybody | switch back, about a second | double | a clean cut-over, short tests before it |
| **A/B** | chosen people (a header or cookie) | remove the rule | some | "do customers like it?" |
| **Shadow** | nobody: it only gets copies | remove the mirror | some to double | testing with real load, no risk for answers |
| **Canary** | a small random share, growing | weight to 0, about a second | some | "is it healthy?" |

## Before you start

**Starting state:** kind cluster `lab`, Metrics Server, Prometheus in `monitoring`, the Gateway `shop` on `localhost:30080`.

```bash
lab status
lab images m10                      # load this module's pre-pulled images into kind (2-3 min)
lab start m10                       # web 1.0, 1.1, 1.2, Prometheus and the Gateway (about 3 min)
kubectl get gateway shop
kubectl -n monitoring get pods
cp -r ~/lab/course/m10 ~/lab/work/ && cd ~/lab/work/m10
kubectl apply -f 01-redis.yaml -f 02-blue-green.yaml
kubectl rollout status deploy/web-blue && kubectl rollout status deploy/web-green
```

**Expected:** the Gateway shows `PROGRAMMED True`, and both Deployments are rolled out: **blue** runs version 1.0, **green** runs 1.1. Both are complete and idle; nobody is sent to either yet.

> **Your track in this module:** Exercise 1: **kind** · Exercise 2: **kind** · Exercise 3: **kind** · Exercise 4: **kind** · Exercise 5: **kind** · Break-fix challenge: **kind**.
> OKE track: Argo Rollouts needs cluster-wide rights, so everyone works on their own kind cluster here. Switch with `kubectl config use-context kind-lab`.

Two small helpers for this module. The first asks the shop once, the second counts the versions in many answers:

```bash
shop() { curl -s -H 'Host: shop.lab' "$@" localhost:30080/api/info; }
count() { for i in $(seq "$1"); do shop "${@:2}" | jq -r '.version // "error"'; done | sort | uniq -c; }
```

## Exercise 1: Blue/green

**Where:** kind, whatever your track

*In the story:* marketing wants the new storefront at 10:00 sharp, for everyone, and a way back at 10:01.

**1.1 Blue is live, green is ready.**

```bash
cat 03-route-switch.yaml
kubectl apply -f 03-route-switch.yaml
kubectl get svc web -o jsonpath='{.spec.selector}{"\n"}'
count 20
kubectl run check --rm -i --restart=Never --image=docker.io/curlimages/curl:latest --image-pull-policy=IfNotPresent -- -s web-preview/api/info
```

**Expected:** the selector is `{"app":"web","slot":"blue"}`, all 20 answers come from `1.0`, and the preview Service answers with `1.1`. Testers can use green in the real cluster, with the real database, before any customer does.

**1.2 Switch.** Predict first: how many requests will fail during the switch?

```bash
(for i in $(seq 300); do shop -o /dev/null -w '%{http_code}\n'; done | sort | uniq -c) & 
kubectl patch svc web -p '{"spec":{"selector":{"app":"web","slot":"green"}}}'
wait
count 20
```

**Expected:** only `200`, and after the switch every answer says `1.1`. No Pod started or stopped: the Service's list of endpoints changed, and Envoy got the new list.

**1.3 Go back.**

```bash
kubectl patch svc web -p '{"spec":{"selector":{"app":"web","slot":"blue"}}}'
count 20
```

**Expected:** `1.0` again, about a second later. This is what you pay for with double the Pods: the old version is still running.

**What blue/green doesn't give you:** everyone gets the new version at the same moment. If it fails one request in five, it fails for all customers until somebody notices. And what about the data that green wrote in the meantime? Blue has to be able to read it.

> **The rule for databases: expand, then contract.** Two versions always overlap for a while, in every strategy on this page.
> 1. **Expand:** add the new column, keep the old one. Both versions work.
> 2. Release the version that uses the new column.
> 3. **Contract:** remove the old column, but only when no version you might go back to still needs it.

## Exercise 2: A/B: chosen people, every time

**Where:** kind, whatever your track

*In the story:* marketing wants 50 friendly customers to try the new storefront first, and to see it on **every** click.

**2.1 What a random share feels like.** You split traffic by weight in M9. Do it once more, and look at it as **one** customer who clicks ten times:

```bash
kubectl patch httproute web --type=merge -p '{"spec":{"rules":[{"backendRefs":[{"name":"web-blue","port":80,"weight":50},{"name":"web-green","port":80,"weight":50}]}]}}'
for i in $(seq 10); do shop | jq -r .version; done | paste -sd' '
```

**Expected:** a mix such as `1.0 1.1 1.1 1.0 1.0 1.1 …`. The weight is applied per **request**, not per person. This customer sees the page change at every click, and a cart in the new format may not open in the old version.

**2.2 Decide by who it is.**

```bash
cat 04-route-ab.yaml
kubectl apply -f 04-route-ab.yaml
count 20
count 20 -H 'x-group: beta'
```

**Expected:** 20 × `1.0` without the header, 20 × `1.1` with it.

The first rule matches the header, the second takes the rest. In a real shop the sign-in service or the gateway sets the header, or the rule matches a cookie.

**A/B or canary?** They use the same tool for different questions. A/B asks **"which one do customers prefer?"**; it needs the same people in the same group for days, and the answer comes from sales figures. Canary asks **"is it broken?"**; it needs a random share, and the answer comes from the error rate within minutes.

## Exercise 3: Shadow traffic, and its trap

**Where:** kind, whatever your track

*In the story:* "Will 1.1 survive Black Friday?" Give it the real traffic, without letting it answer anyone.

**3.1 Mirror.**

```bash
cat 05-route-mirror.yaml
kubectl apply -f 05-route-mirror.yaml
count 50
kubectl logs -l slot=green --since=1m --tail=-1 | grep -c 'GET /api/info'
```

**Expected:** all 50 answers come from `1.0`, and green's log shows about 50 requests too. Envoy sent green a copy of each one and threw its answers away. If green were slow or crashed, no customer would know.

**3.2 The trap.** The app counts visits in Redis. Predict first: the counter stands at some number; after 100 more requests from customers, how much higher will it be?

```bash
A=$(shop | jq .hits); count 100 >/dev/null; B=$(shop | jq .hits); echo "before $A, after $B, difference $((B-A))"
```

**Expected:** about **200**, not 100. The copies are real requests: green also wrote to the database.

Now imagine that the request was "place this order" or "charge this card". **Mirror only what reads**, or give the shadow version its own database and switch off everything it sends to the outside world. `percent: 10` in the file would copy only a tenth of the requests, which saves resources but doesn't remove the trap.

## Exercise 4: Let Argo Rollouts do the canary

**Where:** kind, whatever your track

*In the story:* at 2 a.m. nobody watches graphs and changes weights. Let a controller do it.

**4.1 Clear the slots, install Argo Rollouts.**

```bash
kubectl delete -f 02-blue-green.yaml
cat rollouts-values.yaml
helm install argo-rollouts ~/lab/charts/argo-rollouts-*.tgz -n argo-rollouts --create-namespace -f rollouts-values.yaml --wait | head -5
kubectl get crd | grep argoproj.io
kubectl argo rollouts version --short
```

**Expected:** five CRDs. You use three: **Rollout** (replaces the Deployment), **AnalysisTemplate** (a question to Prometheus) and **AnalysisRun** (one time it was asked). The plugin in the values file teaches the controller to change the weights of an `HTTPRoute`.

**4.2 Read the Rollout, then apply it.**

```bash
cat 08-rollout.yaml
cat 07-analysis.yaml
kubectl apply -f 06-route-canary.yaml -f 07-analysis.yaml -f 08-rollout.yaml
kubectl argo rollouts status web
kubectl get httproute web -o jsonpath='{.spec.rules[0].backendRefs[*].weight}{"\n"}'
```

**Expected:** `Healthy`, and the weights `100 0`. The very first version has nothing to be compared with, so it skips the steps.

| Part of the files | What it does |
|---|---|
| `template` | the same Pod template as in a Deployment |
| `stableService`, `canaryService` | two Services; the controller adds the right `rollouts-pod-template-hash` to each selector |
| `steps` | 20% → wait 40 s → ask → 60% → wait 40 s → ask → 100% |
| `AnalysisTemplate` | the share of failed requests of `web-canary`, asked three times, 10 s apart; 5% or more stops the release |

**4.3 Release 1.1.** Use two terminals. Predict first: how long will it take?

```bash
# terminal A
kubectl argo rollouts get rollout web --watch
# terminal B
kubectl argo rollouts set image web web=localhost/web:1.1
while ! kubectl argo rollouts status web --timeout 1s >/dev/null 2>&1; do echo "$(date +%T)  weights $(kubectl get httproute web -o jsonpath='{.spec.rules[0].backendRefs[*].weight}')  phase $(kubectl get rollout web -o jsonpath='{.status.phase}')"; sleep 10; done
count 20
```

**Expected:** the weights go `80 20`, then `40 60`, then `100 0`, and the phase ends as `Healthy` after two to three minutes. All 20 answers say `1.1`.

Why `100 0` at the end and not `0 100`? When all steps are done, the new version **becomes** the stable one: the controller points `web-stable` at the new Pods and sets the weights back. The next canary starts from there.

```bash
kubectl get analysisrun
kubectl get analysisrun -o jsonpath='{range .items[*]}{.metadata.name}{"  "}{.status.phase}{"  "}{.status.metricResults[0].measurements[*].value}{"\n"}{end}'
```

**Expected:** two AnalysisRuns, both `Successful`, each with three measurements of `[0]`. These objects stay: they are the written proof of why the release went through.

## Exercise 5: The release that takes itself back

**Where:** kind, whatever your track

*In the story:* this is the morning release 1.2 went out. Same version, same bug: it fails one request in five.

**5.1 Release 1.2.** Terminal A is still watching. Predict first: what share of **all** requests will fail before it stops?

```bash
kubectl argo rollouts set image web web=localhost/web:1.2
kubectl argo rollouts status web --timeout 180s
kubectl get httproute web -o jsonpath='{.spec.rules[0].backendRefs[*].weight}{"\n"}'
count 50
```

**Expected:** after about a minute the status is `Degraded` with the message `RolloutAborted`. The weights are back at `100 0`, and all 50 answers say `1.1`. Nobody typed a command.

**5.2 Why did it stop?**

```bash
kubectl argo rollouts get rollout web
kubectl get analysisrun --sort-by=.metadata.creationTimestamp -o jsonpath='{.items[-1:].status.metricResults[0]}' | jq '{phase, measurements: [.measurements[] | {value, phase}]}'
```

**Expected:** one measurement around `[0.2]` with the phase `Failed`. `failureLimit: 0` means one bad answer is enough, so the second and third question were never asked.

**5.3 What did it cost?** 20% of the traffic went to the canary, and 20% of that failed: about **4% of all requests, for about a minute**. With a rolling update or blue/green it would have been 20% of all requests, for as long as it takes a person to notice; half an hour, says the ticket.

**5.4 Put Git right.** The Rollout object still asks for 1.2. The controller has only refused to go on.

```bash
kubectl get rollout web -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
kubectl argo rollouts undo web
kubectl argo rollouts status web
```

**Expected:** `localhost/web:1.2`, then `Healthy`. Going back to the version that is already stable needs no steps. With GitOps (M19) you would revert the commit instead.

**Why it matters:** the check is only as good as its question. This one sees errors. It doesn't see a page that answers `200` with a wrong price. Add latency, and one number your business cares about.

## Break-fix challenge

**Where:** kind, whatever your track

*In the story:* a colleague renamed something in the check. Release 1.1 was fine last time, and now it doesn't finish.

```bash
kubectl argo rollouts set image web web=localhost/web:1.0      # something to release
kubectl argo rollouts status web
sed 's/http_requests_total{service/http_requests_total{svc/g' 07-analysis.yaml | kubectl apply -f -
kubectl argo rollouts set image web web=localhost/web:1.1
```

The second release stops at 20% and stays there. It isn't `Degraded`, and nothing was taken back. Find out why with `kubectl argo rollouts get rollout web` and `kubectl get analysisrun`. Then decide: is it right that the release neither passed nor failed?

<details><summary>Hint, then the fix</summary>

The AnalysisRun's phase is `Inconclusive`, and its measurement's value is `[]`: Prometheus answered, but with **nothing**. Test the query yourself in `http://localhost:30090`: there is no label `svc`; it is called `service`.

Look at the two conditions in `07-analysis.yaml`. Both begin with `len(result) > 0`. With an empty answer, neither "success" nor "failure" is true, so the controller does the careful thing: it stops and waits for a person.

| The check gets … | Result | The release |
|---|---|---|
| less than 5% errors | `Successful` | goes on |
| 5% errors or more | `Failed` | is taken back |
| no data | `Inconclusive` | **pauses** |
| no answer from Prometheus, four times over | `Error` | is taken back |

Fix the template, stop the waiting release and start it again (an AnalysisRun keeps the question it was started with):

```bash
kubectl apply -f 07-analysis.yaml
kubectl argo rollouts abort web
kubectl argo rollouts retry rollout web
kubectl argo rollouts status web
```

**The tempting wrong fix** is to add `or vector(0)` around the whole query. Then "no data" counts as "no errors", and every release passes, above all when monitoring is broken. In this template `or vector(0)` stands only around the **errors**: no failed request is a real 0, but no request at all is not.

</details>

**Close the ticket (KG-110):** show the storefront team lead release 1.1 going through on its own (Exercise 4), release 1.2 going back on its own (Exercise 5), and the AnalysisRun that says why.

## Going further (optional)

- **Blue/green with Argo Rollouts.** `strategy.blueGreen` with `activeService`, `previewService` and a `prePromotionAnalysis` does Exercise 1 with a check before the switch.
- **Add latency.** A second metric in the template, with the p95 query from M7 and a limit of 0.3 s.
- **The same with Istio.** In M11 the weights move to a `VirtualService`. Argo Rollouts supports it without a plugin.

## Clean-up

```bash
kubectl delete -f 08-rollout.yaml -f 07-analysis.yaml -f 06-route-canary.yaml -f 01-redis.yaml --ignore-not-found
kubectl delete analysisrun --all
helm uninstall argo-rollouts -n argo-rollouts --wait
kubectl delete ns argo-rollouts
kubectl get crd -o name | grep argoproj.io | xargs -r kubectl delete
kubectl delete -f 00-gateway.yaml
helm uninstall eg -n envoy-gateway-system --wait
kubectl delete ns envoy-gateway-system
kubectl get crd -o name | grep gateway.envoyproxy.io | xargs -r kubectl delete
helm uninstall monitoring -n monitoring --wait
kubectl delete ns monitoring
kubectl get crd -o name | grep monitoring.coreos.com | xargs -r kubectl delete
kubectl -n kube-system get svc -l app.kubernetes.io/managed-by=prometheus-operator -o name | xargs -r kubectl -n kube-system delete
kubectl get svc
```

**Expected:** only `kubernetes` is left. The CRDs of the Gateway API itself stay: M11 uses them with Istio.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `lab start m10` stops at Prometheus or Envoy Gateway | images not loaded into kind | `lab images m10`, then `lab start m10` again: it continues where it stopped |
| `404` for every request | the `Host: shop.lab` header is missing, or no route is applied | use the `shop` helper; `kubectl get httproute web` |
| `503` with an empty body | the Service behind the route has no Pods | `kubectl get endpointslices -l kubernetes.io/service-name=<service>` |
| `shop: command not found` | a new terminal | define the two helpers again |
| Rollout stays at step 0, log says `plugin … not found` | the plugin wasn't copied into the controller | `kubectl -n argo-rollouts logs deploy/argo-rollouts \| grep -i plugin`; `helm get values argo-rollouts -n argo-rollouts` |
| AnalysisRun `Inconclusive` right after the first step | no traffic, or Prometheus hasn't found the new Pods yet | `kubectl get deploy traffic`; a longer `pause` before the analysis |
| AnalysisRun `Error` | Prometheus can't be reached | the `address` in `07-analysis.yaml`; `kubectl -n monitoring get svc` |
| `Degraded` although the version is fine | the message names the metric that failed | `kubectl get analysisrun -o yaml`; then `kubectl argo rollouts retry rollout web` |
