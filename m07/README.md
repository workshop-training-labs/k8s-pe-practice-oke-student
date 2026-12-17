# M7 · Observability: Prometheus metrics and OpenTelemetry traces

You install Prometheus with its Operator, let it discover the shop, ask it questions in PromQL, and make an alert fire. Then you follow single requests through the shop with OpenTelemetry and Jaeger, and send metrics the other way round: pushed instead of scraped.

> **Ticket KG-107** · from: on-call
>
> "The shop was slow for twenty minutes last night and nobody knew until customers wrote to us. I want to be told before they are, and I want to see which part was slow."
>
> **Done when:** an alert fires when requests fail (Exercise 4), and one slow request can be followed step by step (Exercise 5).

**Time:** about 2 hours 45 minutes.

Key terms: [GLOSSARY.md#m07](../GLOSSARY.md#m07)

**You need:** the baseline (kind cluster, Metrics Server, `localhost/web:1.0` in kind). Behind? `lab start m07`.

Names with random suffixes, times and measured numbers will differ on yours.

## The three ideas behind this module

1. **Metrics, traces and logs answer different questions.** A **metric** is a number over time: *is something wrong, and since when?* A **trace** is the story of one request: *where did the time go?* A **log** is a line a program wrote: *what exactly happened?* You start with the metric, use the trace to find the place, and read the log there (M17).
2. **Pull and push.** **Prometheus pulls**: every 15 seconds it calls `/metrics` on each Pod and stores the numbers. If the call fails, that is a finding too (`up` is 0). **OpenTelemetry pushes**: the app sends its data to a **Collector**, which passes it on.
3. **OpenTelemetry (OTel) is a standard, not a database.** It defines one library for your code and one wire format, **OTLP**, for metrics, traces and logs. Where the data ends up is the Collector's business. Change the backend, and the app doesn't notice.

## Before you start

**Starting state:** kind cluster `lab`, Metrics Server running, no `monitoring` namespace.

```bash
lab status
lab start m07                       # makes sure localhost/web:1.0 is current and in kind
kubectl get ns monitoring 2>/dev/null || echo "no monitoring yet"
lab images m07                      # load this module's pre-pulled images into kind (3-4 min)
cp -r ~/lab/course/m07 ~/lab/work/ && cd ~/lab/work/m07
```

**Expected:** `4 of 4 nodes Ready` and `no monitoring yet`.

> **Your track in this module:** Exercise 1: **kind** · Exercise 2: **kind** · Exercise 3: **kind** · Exercise 4: **kind** · Exercise 5: **kind** · Break-fix challenge: **kind**.
> OKE track: the Operator adds cluster-wide objects, so everyone works on their own kind cluster here. Switch with `kubectl config use-context kind-lab`.

## Exercise 1: Install Prometheus with its Operator

**Where:** kind, whatever your track

*In the story:* on-call has nothing to look at today. Give them a monitoring system first.

**1.1 Read the values, then install.**

```bash
cat monitoring-values.yaml
time helm install monitoring ~/lab/charts/kube-prometheus-stack-*.tgz -n monitoring --create-namespace \
  -f monitoring-values.yaml --wait | head -6
kubectl -n monitoring get pods
```

**Expected:** five Pods, all ready:

| Pod | What it does |
|---|---|
| `monitoring-kube-prometheus-operator-…` | the **Operator**: reads your monitoring objects and writes Prometheus' configuration |
| `prometheus-monitoring-kube-prometheus-prometheus-0` | **Prometheus**: scrapes, stores, answers queries, evaluates rules |
| `alertmanager-monitoring-kube-prometheus-alertmanager-0` | **Alertmanager**: groups alerts and sends them on |
| `monitoring-grafana-…` | **Grafana**: dashboards |
| `monitoring-kube-state-metrics-…` | turns Kubernetes objects into numbers (replicas wanted, Pods not ready …) |

The chart can install much more. The values file switches off what makes no sense on kind and says why next to each line.

**1.2 What the Operator added.**

```bash
kubectl get crd | grep monitoring.coreos.com
kubectl -n monitoring get prometheus,alertmanager
kubectl get servicemonitors -A
```

**Expected:** ten CRDs. Three matter today:

- **`ServiceMonitor`**: "scrape the Pods behind these Services".
- **`PrometheusRule`**: recording rules and alerts.
- **`Prometheus`**: "run a Prometheus with these settings". The Operator turned it into a StatefulSet.

**1.3 Open it.** In the browser on your VM: `http://localhost:30090`, then **Status > Target health**. Every target is a Pod or node that Prometheus calls every 15 seconds.

```bash
curl -s localhost:30090/api/v1/targets | jq -r '.data.activeTargets[] | "\(.health)  \(.labels.job)"' | sort | uniq -c
```

**Expected:** only `up`. The shop isn't in the list: nobody told Prometheus about it yet.

**Why an Operator?** Without it, every team's scrape target is an edit in one big `prometheus.yml`, and someone has to reload it. With it, the storefront team ships a small `ServiceMonitor` next to its Deployment, in its own namespace, reviewed like any other manifest.

## Exercise 2: Let Prometheus find the shop

**Where:** kind, whatever your track

*In the story:* the shop can already count its requests. It only has to say so, and Prometheus has to know where to ask.

**2.1 Start the shop and look for metrics.**

```bash
kubectl apply -f 01-web.yaml
kubectl rollout status deploy/web && kubectl rollout status deploy/traffic
kubectl exec deploy/traffic -- curl -s -o /dev/null -w '%{http_code}\n' http://web/metrics
```

**Expected:** `404`. The app has the code for `/metrics`, but it is off unless the variable `METRICS=on` is set. The `traffic` Deployment sends about 9 requests a second, so there is something to measure; one in four is slow on purpose (0.2 s).

**2.2 Switch the metrics on.**

```bash
kubectl set env deploy/web METRICS=on
kubectl rollout status deploy/web
kubectl exec deploy/traffic -- curl -s http://web/metrics | grep -E '^http_requests_total|^http_request_duration_seconds_(bucket|count|sum)' | head -20
```

**Expected (shortened):**

```
http_requests_total{method="GET",route="/",status="200"} 101.0
http_requests_total{method="GET",route="/api/info",status="200"} 303.0
http_request_duration_seconds_bucket{le="0.005",method="GET",route="/api/info"} 201.0
http_request_duration_seconds_bucket{le="0.1",method="GET",route="/api/info"} 202.0
http_request_duration_seconds_bucket{le="0.25",method="GET",route="/api/info"} 303.0
http_request_duration_seconds_count{method="GET",route="/api/info"} 303.0
```

Only `/healthz` lines? The Pods are a few seconds old and have not had a shop request yet: run the last command again.

That's the whole format: a name, labels in braces, a number. Two kinds appear here:

- **Counter** (`…_total`): only goes up, and starts again at 0 when the Pod restarts. The value itself says little; its **speed** says everything.
- **Histogram** (`…_bucket`): counts requests **up to** a duration. `le="0.1"` is 202 and `le="0.25"` is 303, so 101 requests took between 0.1 and 0.25 s. Those are the slow ones.

`route` is the route's pattern (`/api/info`), never the full address. A label with thousands of values (user id, full URL) makes thousands of time series and fills Prometheus' memory: the classic way to bring it down.

**2.3 Tell Prometheus.** Predict first: how many targets will appear, one for the Service or one per Pod?

```bash
cat 02-servicemonitor.yaml
kubectl apply -f 02-servicemonitor.yaml
curl -s localhost:30090/api/v1/targets | jq -r '.data.activeTargets[] | select(.labels.job=="web") | "\(.health)  \(.labels.pod)  \(.scrapeUrl)"'
```

Repeat the last command until it answers; it can take up to a minute and a half.

**Expected:** **two** lines, one per Pod, with Pod IP addresses and port 8080. The Service is only used to *find* the Pods (through its EndpointSlice, M9). Scraping through the Service would reach a random Pod each time, and two counters would be mixed into nonsense.

Two selectors had to match, and they are easy to confuse:

| Selector | Where | Says |
|---|---|---|
| `release: monitoring` | a **label on** your ServiceMonitor | which ServiceMonitors this Prometheus reads |
| `matchLabels: {app: web}` | **inside** your ServiceMonitor | which Services it scrapes |

```bash
kubectl -n monitoring get prometheus -o jsonpath='{.items[0].spec.serviceMonitorSelector}{"\n"}'
```

**Expected:** `{"matchLabels":{"release":"monitoring"}}`

## Exercise 3: Ask questions in PromQL

**Where:** kind, whatever your track

*In the story:* "is the shop slow?" is a question with a number as its answer.

Type the queries in the browser (`http://localhost:30090`, tab **Query**, then **Graph**), or in the terminal. For the terminal, define this once; it sends a query and prints labels and value:

```bash
promql() { curl -s localhost:30090/api/v1/query --data-urlencode "query=$1" | jq -r '.data.result[] | "\(.metric | tojson)  \(.value[1])"'; }
```

**3.1 From a counter to a speed.**

```bash
promql 'http_requests_total{job="web"}'
promql 'rate(http_requests_total{job="web"}[1m])'
promql 'sum by (route) (rate(http_requests_total{job="web"}[1m]))'
```

**Expected:** first one line per Pod and route with ever-growing numbers; then requests per second; then one line per route, with `/api/info` at about three times the rate of `/`.

Read the last query from the inside out:

1. `http_requests_total{job="web"}[1m]`: the samples of the last minute, for each series.
2. `rate(…)`: how fast each one grew, per second. It copes with a restart that sets a counter back to 0.
3. `sum by (route) (…)`: add up the Pods, keep only the label `route`.

**Always `rate` first, then `sum`.** The other way round, one Pod restart looks like a huge drop of the total.

**3.2 How slow is slow?** Predict first: two requests in three to `/api/info` take a few milliseconds, the third takes 0.2 s or a little more. What will the average be? And is there any request that takes that long?

```bash
promql 'sum by (route) (rate(http_request_duration_seconds_sum{job="web"}[1m])) / sum by (route) (rate(http_request_duration_seconds_count{job="web"}[1m]))'
promql 'histogram_quantile(0.50, sum by (le, route) (rate(http_request_duration_seconds_bucket{job="web"}[1m])))'
promql 'histogram_quantile(0.95, sum by (le, route) (rate(http_request_duration_seconds_bucket{job="web"}[1m])))'
```

**Expected** (measured):

| Route | Average | Half are faster than (p50) | 95 of 100 are faster than (p95) |
|---|---|---|---|
| `/` | 0.0012 s | 0.0025 s | 0.0048 s |
| `/api/info` | **0.067 s** | 0.0037 s | **0.227 s** |

The average, 67 ms, describes **no request at all**: most take 2 ms, the rest 200 ms. That's why on-call looks at p95 and p99 and not at averages.

p95 says 0.227 s although the slow requests take about 0.202 s. Prometheus doesn't know the exact times, only that they fell into the bucket from 0.1 to 0.25 s, and it estimates a point inside it. A quantile is only as exact as the buckets around it: choose bucket limits near the times you care about.

**3.3 Save an expression under a name.**

```bash
cat 03-recording-rules.yaml
kubectl apply -f 03-recording-rules.yaml
promql 'route:http_requests:rate1m'
promql 'job:http_errors:ratio1m'
```

Repeat after a minute if they are still empty.

**Expected:** the same rates as in 3.1, and an error ratio of `0`.

A **recording rule** calculates an expression every 15 s and stores the result. Dashboards and alerts then read one finished number, and everybody uses the same definition of "error ratio". The names follow a convention: `level:metric:operation`.

Look at the `or 0 * …` in the second rule. With no errors there is no series with `status=~"5.."`, and "nothing divided by something" is nothing, not 0. The second part fills that gap. An alert or a release check that gets *no data* is a problem of its own: you'll meet it again in M10.

**3.4 A look at Grafana.** Open `http://localhost:30091`, sign in as `admin` with `kestrel-lab` (from the values file), then **Explore**, source **Prometheus**, and enter one of the queries. The dashboards in the folder list came with the chart; *Kubernetes / Compute Resources / Namespace (Pods)* shows the shop's CPU and memory.

## Exercise 4: Wake someone up, but only when it matters

**Where:** kind, whatever your track

*In the story:* on-call wants to know before the customers do, and to sleep when nothing is wrong.

**4.1 Read and apply the alert.**

```bash
cat 04-alert.yaml
kubectl apply -f 04-alert.yaml
curl -s localhost:30090/api/v1/rules | jq -r '.data.groups[].rules[] | "\(.type)  \(.name)  \(.state // "-")"'
```

**Expected** (after up to a minute and a half): two `recording` lines and `alerting  WebErrorRateHigh  inactive`.

**4.2 Break the shop.** Predict first: how long until the alert fires?

```bash
kubectl set env deploy/web ERROR_RATE=0.3          # 3 in 10 requests now answer 500
kubectl rollout status deploy/web; date +%T
while true; do echo "$(date +%T)  $(promql 'job:http_errors:ratio1m')  $(curl -s localhost:30090/api/v1/alerts | jq -r '.data.alerts[]?.state')"; sleep 10; done
```

**Expected:** the ratio climbs to about 0.3. The alert turns `pending` after about 40 s and `firing` a minute later. Stop the loop with Ctrl+C.

Where does the time go?

| Step | Time |
|---|---|
| Scrape, then evaluate the rule | up to 15 s each |
| The 1-minute window fills with errors until the ratio passes 5% | some seconds |
| `for: 1m`: the condition must stay true | 60 s |

`for` is a choice, not a detail. Without it, one failed scrape wakes someone. With 15 minutes, the customers call first.

**4.3 Follow it to Alertmanager.**

```bash
kubectl -n monitoring port-forward svc/monitoring-kube-prometheus-alertmanager 9093:9093 >/dev/null & sleep 2
curl -s localhost:9093/api/v2/alerts | jq -c '.[] | {alert: .labels.alertname, team: .labels.team, state: .status.state, summary: .annotations.summary}'
kill %1
promql 'sum by (pod, status) (rate(http_requests_total{job="web"}[1m]))'
```

**Expected:**

```
{"alert":"WebErrorRateHigh","team":"storefront","state":"active","summary":"32.6% of the shop's requests fail"}
{"pod":"web-…","status":"200"}  2.91
{"pod":"web-…","status":"500"}  1.58
{"pod":"web-…","status":"200"}  3.09
{"pod":"web-…","status":"500"}  1.40
```

Prometheus **decides** that something is wrong. Alertmanager **tells people**: it groups 50 alerts into one message, sends them by label (`team: storefront`) to a chat, mail or pager, and keeps quiet during maintenance. No receiver is set up in the lab, so the alert stops here.

The last query is the first thing on-call runs: *are all Pods affected, or one?* Here both fail at the same rate, so it's the version or the settings, not one bad Pod or node.

**4.4 Repair it and watch the alert clear.**

```bash
kubectl set env deploy/web ERROR_RATE-
kubectl rollout status deploy/web
```

**Expected:** within about a minute and a half the ratio is back below 5%, and the alert is gone.

> **What makes a good alert?** It describes something a **customer** feels (errors, slowness), not a cause (CPU at 90%). It needs a person **now**. And it says what to do first. An alert nobody acts on teaches people to ignore the next one.

## Exercise 5: Follow one request with OpenTelemetry

**Where:** kind, whatever your track

*In the story:* the metric says that some requests take 0.2 s. On-call wants to see where the time goes.

```mermaid
flowchart LR
  web["web Pods<br/>OTel library"] -- "OTLP :4318" --> col["OpenTelemetry<br/>Collector"]
  col -- traces --> jae["Jaeger"]
  col -- metrics --> prom["Prometheus"]
  prom -- "scrapes /metrics" --> web
```

**5.1 Jaeger, for storing and showing traces.**

```bash
kubectl apply -f 05-jaeger.yaml
kubectl -n monitoring rollout status deploy/jaeger
```

Jaeger v2 is itself built from the OpenTelemetry Collector, with storage and a web page added.

**5.2 The Collector.** Read the pipeline before you install it: it is the heart of this exercise.

```bash
cat collector-values.yaml
helm install otel ~/lab/charts/opentelemetry-collector-*.tgz -n monitoring -f collector-values.yaml --wait | head -5
kubectl -n monitoring get cm otel-opentelemetry-collector -o jsonpath='{.data.relay}' | yq '.service.pipelines'
```

**Expected:**

```yaml
metrics:
  exporters:
    - otlp_http/prometheus
  processors:
    - k8s_attributes
    - memory_limiter
  receivers:
    - otlp
traces:
  exporters:
    - otlp_http/jaeger
  processors:
    - k8s_attributes
    - memory_limiter
  receivers:
    - otlp
```

Every pipeline is **receivers → processors → exporters**:

- `otlp` receives on port **4317** (gRPC) and **4318** (HTTP).
- `k8s_attributes` looks up the sender's IP address and adds the Pod, node and Deployment. For that it must read Pods in the whole cluster, so the chart created a ClusterRole: `kubectl describe clusterrole otel-opentelemetry-collector` (more in M13).
- `memory_limiter` refuses new data before the Collector runs out of memory.
- The exporters send traces to Jaeger and metrics to Prometheus.

**5.3 Switch tracing on in the shop.**

```bash
kubectl set env deploy/web OTEL_SERVICE_NAME=web \
  OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-opentelemetry-collector.monitoring.svc:4318 \
  OTEL_SEMCONV_STABILITY_OPT_IN=http OTEL_METRIC_EXPORT_INTERVAL=15000
kubectl rollout status deploy/web
kubectl logs -l app=web --tail=-1 | grep OTEL
```

**Expected:** `OTEL: exporting to http://otel-opentelemetry-collector.monitoring.svc:4318 as web`

No new image and no code change: the library was already in the app, and these are the standard variables every OpenTelemetry library understands. `OTEL_SEMCONV_STABILITY_OPT_IN=http` asks for the current standard names; the interval sends metrics every 15 s instead of every minute.

**5.4 Read a trace.**

```bash
kubectl -n monitoring port-forward svc/jaeger 16686:16686 >/dev/null &
```

Open `http://localhost:16686`, choose service **web**, operation **GET /api/info**, **Min Duration** `150ms`, then **Find Traces**, and open one. Then search again with **Max Duration** `50ms` and compare.

**Expected** (measured):

| Span | Slow request | Fast request |
|---|---|---|
| `GET /api/info` (the whole request) | 202.4 ms | 2.2 ms |
| `INCRBY` (the call to Redis) | 0.4 ms | 0.4 ms |

One **trace** is one request; each bar is a **span**, one piece of work with a start and an end. Redis answers in 0.4 ms both times, so the time is lost **inside web**. That's the answer on-call wanted, and no metric could give it. (Here the cause is `?delay=0.2` in the traffic.)

Open the span and look at **Process** (or *Resource*): `k8s.pod.name`, `k8s.node.name` and `k8s.deployment.name`. The app never sent the node's name: the Collector added it.

**How do spans from two programs join one trace?** The caller sends a header, `traceparent`, with the trace's id. The next service reads it and continues the same trace. Break that chain once, in a proxy or a queue that drops the header, and one trace becomes two.

**5.5 The same numbers, pushed.**

```bash
promql 'sum by (http_route) (rate(http_server_request_duration_seconds_count[1m]))'
promql 'sum by (route) (rate(http_request_duration_seconds_count{job="web"}[1m]))'
```

**Expected:** nearly the same rates twice, from two different paths.

| | Scraped (Exercise 2) | Pushed (Exercise 5) |
|---|---|---|
| Path | Prometheus → Pod | Pod → Collector → Prometheus |
| Name | chosen by the app's author | from the OpenTelemetry standard, the same in every language |
| Labels | `pod`, `namespace`, `service` from the ServiceMonitor | `k8s_pod_name`, plus what the Collector adds |
| Pod is dead | `up` is 0: you know | the data just stops: you must notice the silence |
| Fits | long-running services | short jobs, functions, apps outside the cluster |

**5.6 What if the Collector is gone?** Predict first: the shop now sends data to it all the time. What will customers notice when it disappears?

```bash
kubectl -n monitoring scale deploy/otel-opentelemetry-collector --replicas=0
kubectl exec deploy/traffic -- sh -c 'for i in $(seq 100); do curl -s -o /dev/null -w "%{http_code} %{time_total}\n" http://web/api/info; done' | awk '{c[$1]++; s+=$2} END {for (k in c) print k " x " c[k]; printf "average %.1f ms\n", s*10}'
kubectl logs deploy/web --since=1m | grep -i 'transient' | tail -1
kubectl -n monitoring scale deploy/otel-opentelemetry-collector --replicas=1
```

**Expected:** 100 × `200`, at the same speed as before (measured: 3.8 ms with the Collector, 3.4 ms without), and a line like this in the log:

```
Transient error HTTPConnectionPool(host='otel-opentelemetry-collector.monitoring.svc', port=4318): Max retries exceeded with url: /v1/traces … encountered while exporting spans batch, retrying in 0.93s.
```

**Why it matters:** the library collects spans in memory and sends them from a background thread. When nobody takes them, it tries again for a while and then throws them away. You lose traces, never orders. **Observability must not be able to take the shop down.** Check this for every monitoring tool you add.

## Break-fix challenge

**Where:** kind, whatever your track

*In the story:* a colleague "cleaned up" the labels and the addresses. Now on-call sees nothing at all.

```bash
kubectl patch servicemonitor web --type=merge -p '{"spec":{"selector":{"matchLabels":{"app":"web-frontend"}}}}'
kubectl set env deploy/web OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-opentelemetry-collector.monitoring.svc:4317
kubectl rollout status deploy/web
```

Wait a minute. `promql 'up{job="web"}'` returns nothing, and Jaeger shows no new traces. The shop itself works. There are two separate faults: find and fix both. No command above gave an error; that's what makes these so common.

<details><summary>Hints</summary>

- **Metrics:** is the target *down*, or *not there*? Those are different problems. Compare `kubectl get servicemonitor web -o jsonpath='{.spec.selector}'` with `kubectl get svc web --show-labels`.
- **Traces:** who notices the failure first, the sender or the receiver? Read the sender's log: `kubectl logs deploy/web | grep -i transient | tail -1`.

</details>

<details><summary>The fix</summary>

**Metrics.** The ServiceMonitor looks for Services with `app=web-frontend`; the Service has `app=web`. Selecting nothing is not an error in Kubernetes, so nobody complains: the target simply isn't in the list. A target that is **down** would show `up` = 0.

```bash
kubectl apply -f 02-servicemonitor.yaml
```

**Traces.** The log says `Connection aborted … Connection reset by peer`. The address is right, the Collector is running, but **4317 speaks gRPC and the app speaks HTTP**. HTTP goes to **4318**.

```bash
kubectl set env deploy/web OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-opentelemetry-collector.monitoring.svc:4318
```

**To notice the first fault next time:** an alert on `absent(up{job="web"})`. The error alert from Exercise 4 stays silent here, because no data is not an error rate above 5%.

</details>

**Close the ticket (KG-107):** show on-call the alert that fires within two minutes of the first errors (Exercise 4), and the trace that shows where a slow request spends its time (Exercise 5).

## End of Day 2 at Kestrel Goods

> The Black Friday rehearsal went green: the web tier grew with the load, and on-call was told about the errors before a single customer wrote. Then the warehouse team writes, at 18:05: "Great for the shop. But our order workers run all night, waiting for orders that arrive in bursts. Can they sleep until there is work?"
>
> **Tomorrow's first ticket:** KG-108.

## Going further (optional)

- **Scale on a Prometheus query.** KEDA (M8) has a `prometheus` trigger. Scaling the shop on requests per second takes the query from 3.1 and a target per Pod.
- **An alert for silence.** Write a rule with `absent(up{job="web"})`, delete the ServiceMonitor and watch it fire.
- **No change in the app at all.** The OpenTelemetry Operator can add the library to Pods by an annotation, for Java, Python, Node.js and .NET.

## Clean-up

```bash
kill %1 2>/dev/null                                    # the Jaeger port-forward
kubectl delete -f 04-alert.yaml -f 03-recording-rules.yaml -f 02-servicemonitor.yaml -f 01-web.yaml --ignore-not-found
helm uninstall otel -n monitoring --wait
helm uninstall monitoring -n monitoring --wait
kubectl delete ns monitoring
kubectl get crd -o name | grep monitoring.coreos.com | xargs -r kubectl delete
kubectl -n kube-system get svc -l app.kubernetes.io/managed-by=prometheus-operator -o name | xargs -r kubectl -n kube-system delete
```

**Expected:** `kubectl get ns monitoring` says `NotFound`, and `kubectl get crd | grep monitoring.coreos.com` prints nothing. Helm never deletes CRDs it installed from a chart's `crds/` folder: deleting a CRD deletes every object of that kind in the whole cluster, so you have to say it yourself. The last line removes a Service the Operator created for the kubelet.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `helm install monitoring` times out, Pods `ImagePullBackOff` | images not loaded into kind | `lab images m07`, then `kubectl -n monitoring get pods` again |
| `promql: command not found` | a new terminal | define the function again (Exercise 3) |
| The shop is missing from the targets | label `release: monitoring` missing, or the selector, port **name** or namespace doesn't match | compare `kubectl get servicemonitor web -o yaml` with `kubectl get svc web --show-labels` |
| Target is there but `down`, `404` | `METRICS=on` not set | `kubectl set env deploy/web METRICS=on` |
| `rate(…)` returns nothing | fewer than two samples in the window | wait 30 s, or use a window of at least four scrape intervals |
| A rule doesn't appear under **Alerts** | label `release: monitoring` missing, or a mistake in the expression | `kubectl describe prometheusrule web-alerts`; the Operator checks PromQL when you apply |
| No traces in Jaeger | wrong endpoint or port, or the Collector isn't running | `kubectl logs deploy/web \| grep -i transient`; `kubectl -n monitoring logs deploy/otel-opentelemetry-collector` |
| Pushed metrics missing, traces fine | the first export comes after 15 s; or the OTLP receiver is off in Prometheus | wait; `helm get values monitoring -n monitoring \| grep -i otlp` |
| `localhost:30090` or `30091` doesn't answer | another module left a Service on that NodePort | `kubectl get svc -A \| grep 3009` |
