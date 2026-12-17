# M2 · Images, Pods, Deployments, Services and configuration

Outline topics 1.4 and 1.6 to 1.9. You build the course's demo app into an image, run it in kind as a Pod, a Deployment and a two-tier app with Redis, configure it with a ConfigMap and a Secret, then push it to OCIR and run it on OKE.

> **Ticket KG-102** · from: the developers
>
> "The shop runs on a laptop. Make it run in Kubernetes, with its database and settings, and then in our cloud."
>
> **Done when:** the shop runs on kind with Redis, a ConfigMap and a Secret, and its image is in OCIR and running on OKE (Exercises 5-9).

**Time:** about 3.5 hours (Exercises 1 to 7 on kind: 2.5 hours; Exercises 8 and 9 on OKE: 1 hour).

Key terms: [GLOSSARY.md#m02](../GLOSSARY.md#m02)

**You need:** M1 done, and your sign-in slip (seat number, OCI user name, password) for Exercises 8 and 9.

## Before you start

**Starting state:** your kind cluster `lab` running (Metrics Server from M1 is fine to leave). Nothing else from M1 is needed.

```bash
lab status                         # cluster 'lab' with 4 of 4 nodes Ready? If it says none: lab cluster
echo $NN                           # your seat number, saved in M1 (empty? see M1 "Before you start", step 4)
cp -r ~/lab/course/m02 ~/lab/work/ && cd ~/lab/work/m02
```

**Why copy?** `~/lab/course` is the course's read-only copy; if the instructor announces a fix, `lab update` refreshes it. Your own edits live in `~/lab/work`, so an update never touches them.

> **Your track in this module:** Exercise 1: your track · Exercise 2: your track · Exercise 3: your track · Exercise 4: your track · Exercise 5: your track · Exercise 6: your track · Exercise 7: your track · Exercise 8: **OKE** · Exercise 9: **OKE**.
> OKE track: do Exercise 1 in full (including 1.5), then Exercises 8 and 9, then Exercises 2 to 7 on OKE (Exercise 1 says how). Exercises 2 to 7 then run in context `oke`.

## Exercise 1: Build the web image with Podman (1.4)

**Where:** your track (kind or OKE)

*In the story:* the developers' ticket starts here: the shop only runs on a laptop. First, put it in an image.

> **OKE track:** do all of Exercise 1, including 1.5: your kind cluster needs the image for the exercises marked "kind". Then do **Exercises 8 and 9** (connect to OKE, push to OCIR) and come back to Exercise 2. From then on, work in context `oke` for every exercise marked "your track", and add the course helper to your path once:
>
> ```bash
> echo 'export PATH=$PATH:~/lab/course/lib' >> ~/.bashrc && source ~/.bashrc
> oke-yaml --help
> ```
>
> `oke-yaml` prints a lab manifest ready for OKE: your OCIR image instead of `localhost/web`, the class mirror in OCIR for other images, your namespace, the `ocir-pull` Secret, RoleBindings that name your ServiceAccounts in your namespace, and no fixed node ports (on a shared cluster each port number can be used only once). The guides then say:
> - `kubectl apply -f X.yaml` → `oke-yaml X.yaml | kubectl apply -f -`
> - an image name on the command line, such as `localhost/web:1.1` → `$(oke-yaml --image localhost/web:1.1)`

**1.1 Read the Containerfile.**

```bash
cd ~/lab/course/app/web
cat Containerfile
less app/main.py                  # q to quit
```

Four things to notice:

- **Two stages.** `build` installs the Python packages; the final stage copies only the result, without pip's cache or build tools.
- **`USER 10001`.** The app never runs as root.
- **`EXPOSE 8080`.** This only documents the port; it opens nothing.
- **`ARG VERSION`.** It becomes `APP_VERSION` in the image, so each build can say which version it is.

**1.2 Build and inspect.**

```bash
podman build -t localhost/web:1.0 --build-arg VERSION=1.0 .
podman images localhost/web
podman image inspect localhost/web:1.0 \
  --format '{{.Config.User}} {{.Config.ExposedPorts}} {{index .Labels "org.opencontainers.image.version"}}'
```

**Expected:** the first build takes 1 to 2 minutes while pip downloads FastAPI, Uvicorn and redis-py. `podman images` shows `localhost/web  1.0`. The inspect line prints `10001 map[8080/tcp:{}] 1.0`.

**1.3 Look inside the image (optional, 5 minutes).**

```bash
dive --source podman localhost/web:1.0              # Tab switches panes, q quits
trivy image --image-src podman --severity HIGH,CRITICAL localhost/web:1.0
```

`dive` shows each layer and what it added: the app's own layers are tiny next to the base image. `trivy` downloads its vulnerability database on the first run (about a minute), then lists known CVEs in the OS packages and Python libraries. Image signing (cosign) and OCIR's own scanning follow the same idea: know what you ship before you ship it.

**1.4 Run it with Podman.**

```bash
podman run -d --name web -p 127.0.0.1:8080:8080 localhost/web:1.0
curl -s localhost:8080/healthz; echo
curl -s -o /dev/null -w 'readyz: %{http_code}\n' localhost:8080/readyz
curl -s localhost:8080/api/info | jq .
podman logs web | tail -3
podman rm -f web
```

**Why `127.0.0.1:`?** It publishes the port on the VM's loopback only, which is all you need. Published on all addresses, `localhost` (IPv6 `::1` first on these VMs) reaches the container over IPv6, where the app doesn't listen, and curl gets `Recv failure: Connection reset by peer`.

**Expected:** `{"status":"ok"}`, then `readyz: 503`. The JSON shows `"hits": null` and `"redis_error": "Redis unavailable: ConnectionError"`, because there's no Redis yet. The app still answers: liveness and readiness are different questions (M3).

**1.5 Load the image into kind.**

```bash
rm -f /tmp/web-1.0.tar          # podman save won't overwrite an existing archive
podman save localhost/web:1.0 -o /tmp/web-1.0.tar
kind load image-archive /tmp/web-1.0.tar --name lab
podman exec lab-worker crictl images | grep web
```

**Expected:** `localhost/web   1.0   ...` on the worker. `kind load` copies the image to every node.

**Why it matters:** each kind node is a container with its own containerd image store, so an image Podman built is invisible to it until you load it. `lab cluster` does the same for the pre-pulled images. A real cluster pulls from a registry instead: that's Exercise 9.

## Exercise 2: Your first Pod, and the kubectl you'll use all week (1.6)

**Where:** your track (kind or OKE)

*In the story:* run the shop's image in Kubernetes, and learn the commands you'll use all week.

> **On OKE:**
> - Apply: `oke-yaml 01-pod.yaml | kubectl apply -f -`.
> - Node names are OKE's (`10.0.x.x`), not `lab-worker*`, and Pod IPs come from OKE's pod network.
> - `kubectl run test`: use `--image=$(oke-yaml --image localhost/web:1.0)`.

**2.1 Create the Pod.**

```bash
cd ~/lab/work/m02
cat 01-pod.yaml
kubectl apply -f 01-pod.yaml
kubectl get pods -o wide -w          # Ctrl+C once it shows Running
```

**Expected:** `web-pod  1/1  Running` on one of `lab-worker`, `lab-worker2` or `lab-worker3`, with a Pod IP from `10.244.x.x`.

**2.2 Look at it four ways.**

```bash
kubectl describe pod web-pod | less      # read the Events at the bottom
kubectl logs web-pod
kubectl exec web-pod -- env | grep -E 'POD_|NODE_'
kubectl get pod web-pod -o yaml | less   # spec you wrote + status Kubernetes added
```

The Events show the full chain: Scheduled, then Pulled (the image was already present), then Created, then Started. The `env` output proves the Downward API worked: the Pod knows its own name, node and IP without you hard-coding them.

**2.3 Reach it.**

```bash
kubectl port-forward pod/web-pod 8080:8080 &
curl -s localhost:8080/api/info | jq '{pod, node, pod_ip, version}'
kill %1
```

Port-forward is a debugging tunnel through the API server. It is not how users reach an app: that's what a Service is for (Exercise 5).

**2.4 Let kubectl write the YAML for you.**

```bash
echo $do                                      # preset on the lab VMs: --dry-run=client -o yaml
kubectl run test --image=localhost/web:1.0 --port=8080 $do
kubectl explain pod.spec.containers.imagePullPolicy
kubectl explain deployment.spec --recursive | less
```

`$do` prints a manifest without creating anything, so it's the fastest way to start a new YAML file. `kubectl explain` is the API reference, built into the cluster and matched to its version.

**2.5 Delete it.**

```bash
kubectl delete pod web-pod
kubectl get pods
```

**Expected:** `No resources found`. Nothing brings a bare Pod back, because no controller owns it. Exercise 4 fixes that.

## Exercise 3: One Pod, three containers (1.6)

**Where:** your track (kind or OKE)

*In the story:* some parts of the shop belong together in one Pod; most don't.

> **On OKE:** `oke-yaml 02-pod-multi.yaml | kubectl apply -f -`, then `kubectl get pod web-multi -w` as below.

**3.1 Read it, then apply it and watch.**

```bash
cat 02-pod-multi.yaml
kubectl apply -f 02-pod-multi.yaml; kubectl get pod web-multi -w
```

**Expected status sequence:** `Init:0/2`, then `Init:1/2` (`prepare` has finished; the sidecar is starting), then `PodInitializing`, then `2/2 Running`. READY says 2/2 because the sidecar counts as a running container, but `prepare` doesn't: it has already exited.

**3.2 Each container has its own logs.**

```bash
kubectl logs web-multi -c prepare             # empty: it only wrote a file
kubectl logs web-multi -c health-reporter -f  # Ctrl+C after two lines
kubectl logs web-multi -c web | tail -3
```

**Expected:** the reporter prints a line every 10 seconds such as `10:42:07 {"status":"ok"}`. It reaches the web container on `localhost:8080` because every container in a Pod shares one network namespace.

**3.3 Prove they share storage.**

```bash
kubectl exec web-multi -c web -- cat /work/greeting.txt
kubectl port-forward pod/web-multi 8080:8080 &
curl -s localhost:8080/api/info | jq .greeting
kill %1
```

**Expected:** `Prepared by the init container at …`. `prepare` wrote the file into the `shared` emptyDir before `web` started, and `web` mounts it read-only.

**Why it matters:** init containers do one-off setup (fetch config, wait for a dependency, run migrations). Native sidecars (`restartPolicy: Always` on an init container) start first, stay up beside the app and stop after it. Istio's proxy works this way on Day 3.

```bash
kubectl delete pod web-multi
```

## Exercise 4: Deployments, self-healing and rollouts (1.7)

**Where:** your track (kind or OKE)

*In the story:* a crashed shop restarts by itself, and a new version rolls out without anyone logging in to a server.

> **On OKE:**
> - Create: `kubectl create deployment hello --image=localhost/web:1.0 --replicas=3 --dry-run=client -o yaml | oke-yaml - | kubectl apply -f -`.
> - For 1.1, push instead of `kind load`: `podman tag localhost/web:1.1 $(oke-yaml --image localhost/web:1.1) && podman push $(oke-yaml --image localhost/web:1.1)`.
> - Every `kubectl set image ... web=localhost/web:X` becomes `web=$(oke-yaml --image localhost/web:X)`.

**4.1 Create a Deployment and follow the owners.**

```bash
kubectl create deployment hello --image=localhost/web:1.0 --replicas=3
kubectl get deploy,rs,pods -l app=hello
POD=$(kubectl get pod -l app=hello -o name | head -1)
kubectl get $POD -o jsonpath='{.metadata.ownerReferences[0].kind}/{.metadata.ownerReferences[0].name}{"\n"}'
```

**Expected:** the chain Deployment, then ReplicaSet `hello-<hash>`, then three Pods `hello-<hash>-<id>`. The jsonpath prints `ReplicaSet/hello-<hash>`. Kubernetes named the container `web` after the image.

**4.2 Self-healing.** Use two terminals.

```bash
# terminal A
kubectl get pods -l app=hello -w
# terminal B
kubectl delete $POD
```

**Expected:** terminal A shows the old Pod Terminating and a new one Pending, then Running, within seconds. The ReplicaSet controller saw 2 of 3 and made one more.

**4.3 Scale.**

```bash
kubectl scale deployment hello --replicas=5
kubectl get pods -l app=hello -o wide       # spread across the three workers
kubectl scale deployment hello --replicas=3
```

**4.4 Roll out version 1.1.**

```bash
cd ~/lab/course/app/web
podman build -t localhost/web:1.1 --build-arg VERSION=1.1 .   # fast: layers are cached
podman images localhost/web                 # 1.0 and 1.1: different IMAGE IDs
rm -f /tmp/web-1.1.tar && podman save localhost/web:1.1 -o /tmp/web-1.1.tar && kind load image-archive /tmp/web-1.1.tar --name lab
cd ~/lab/work/m02

kubectl set image deployment/hello web=localhost/web:1.1
kubectl rollout status deployment/hello
kubectl get rs -l app=hello                 # old RS at 0, new RS at 3
kubectl annotate deployment/hello kubernetes.io/change-cause='web 1.1'
kubectl rollout history deployment/hello
```

**4.5 Roll back.**

```bash
kubectl rollout undo deployment/hello
kubectl rollout status deployment/hello
kubectl get deploy hello -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
```

**Expected:** `localhost/web:1.0`. The old ReplicaSet scales back up, so undo is fast: nothing is rebuilt.

**4.6 Break it on purpose.**

```bash
kubectl set image deployment/hello web=localhost/web:9.9
kubectl get pods -l app=hello
kubectl rollout status deployment/hello --timeout=30s
kubectl rollout undo deployment/hello
```

**Expected:** one new Pod is stuck in `ErrImagePull`, then `ImagePullBackOff`, while the three old Pods keep serving. The rolling update never takes away more than `maxUnavailable` (25%, rounded down to 0 here). A bad image costs you nothing until you notice it.

```bash
kubectl delete deployment hello
```

## Exercise 5: A two-tier app with Services (1.8)

**Where:** your track (kind or OKE)

*In the story:* the shop and its Redis find each other by name, and customers reach the shop from outside.

> **On OKE:**
> - Apply: `oke-yaml 04-redis.yaml 05-web-config.yaml 06-web.yaml | kubectl apply -f -`.
> - OKE's nodes are on a private network, so `localhost:30080` (kind's port) doesn't reach them. Run `kubectl port-forward svc/web 8081:80 &` once, and use **`localhost:8081`** wherever this module says `localhost:30080` (also in Chrome). Stop it with `kill %1` when you finish Exercise 7.
> - The curl Pod (5.4): `--image=$(oke-yaml --image docker.io/curlimages/curl:latest)`, and `web.default.svc` becomes `web.student$NN.svc`.
> - The LoadBalancer Service (`web-lb`) is real on OKE: OCI creates a load balancer and `EXTERNAL-IP` changes from `<pending>` to a public IP in 1-2 minutes. It costs money and your namespace may have only one, so delete it as soon as you've seen the IP, as below.

**5.1 Create the Redis password, then the app.**

```bash
kubectl create secret generic redis-auth --from-literal=REDIS_PASSWORD="$(openssl rand -hex 12)"
kubectl apply -f 04-redis.yaml -f 05-web-config.yaml -f 06-web.yaml
kubectl get deploy,pods,svc -o wide
kubectl wait --for=condition=Available deploy/web deploy/redis --timeout=120s
```

The password is random and lives only in the cluster: no file holds it.

**5.2 Open it.** Open **http://localhost:30080** in Chrome on the desktop, or run `curl -s localhost:30080/api/info | jq` from a terminal. Refresh a few times.

**Expected:** a blue header saying *Platform Engineering Shop*, the greeting from the ConfigMap, and a visit counter that goes up on every refresh. The Pod name changes between refreshes.

```bash
for i in $(seq 1 9); do curl -s localhost:30080/api/info | jq -r '"\(.pod)  hits=\(.hits)"'; done
```

**Expected:** three different Pod names in no fixed order, and one counter shared across all of them. The state lives in Redis, not in the web Pods.

**5.3 How the Service finds Pods.**

```bash
kubectl get svc web web-nodeport redis
kubectl get endpointslices -l kubernetes.io/service-name=web
kubectl get pods -l app=web -o wide
```

The EndpointSlice lists the three web Pod IPs on port 8080. The selector `app: web` builds that list, and kube-proxy turns the Service's ClusterIP into rules that spread traffic across it. Scale the Deployment to 5 and look again: the list updates by itself.

**5.4 DNS from inside the cluster.**

```bash
kubectl run tmp --rm -it --image=docker.io/curlimages/curl:latest --restart=Never -- sh
# inside the pod:
nslookup web
curl -s web/api/info            # port 80 on the Service, 8080 on the Pod
curl -s web.default.svc.cluster.local/healthz
exit
```

**Expected:** `web` resolves to the Service's ClusterIP. The short name works inside the same namespace; from another namespace you'd use `web.default`.

**5.5 The three Service types side by side.**

```bash
kubectl expose deployment web --name=web-lb --type=LoadBalancer --port=80 --target-port=8080
kubectl get svc web-lb
```

**Expected:** `EXTERNAL-IP` shows `<pending>` for a few seconds, then an address such as `10.89.0.6`. A small controller on your VM, cloud-provider-kind, plays the part a cloud plays: it sees the LoadBalancer Service and starts a load balancer container for it. That address lives on your VM's Podman network, so only your VM can reach it. On OKE, the same YAML creates a real OCI Load Balancer with a public IP (Day 3, M9).

| Type | Reachable from | In this lab |
|---|---|---|
| ClusterIP | inside the cluster | `web`, `redis` |
| NodePort | every node's IP, port 30000–32767 | `web-nodeport` on 30080, mapped to your VM |
| LoadBalancer | outside, via a cloud LB | `web-lb` gets an address from cloud-provider-kind on kind |

```bash
kubectl delete svc web-lb
```

Keep `web`, `redis` and `web-config` running: Exercises 6 and 7 use them.

## Exercise 6: Secrets, and what they do and don't protect (1.9)

**Where:** your track (kind or OKE)

*In the story:* the Redis password leaves the code. Know what a Secret protects, and what it doesn't.

> **On OKE:** everything except step 6.3 (reading etcd). On OKE the control plane, and etcd with it, is managed by Oracle and not reachable: read 6.3 and do it on kind if you want to see it. Use `localhost:8081` for `localhost:30080`; the port-forward from Exercise 5 must still run.

**6.1 A Secret is encoded, not encrypted.**

```bash
cat 03-secret.example.yaml                  # the YAML form; you used 'kubectl create' instead
kubectl get secret redis-auth -o yaml | grep -A1 '^data'
kubectl get secret redis-auth -o jsonpath='{.data.REDIS_PASSWORD}' | base64 -d; echo
```

**Expected:** the value under `data:` is base64; `base64 -d` turns it back into your random password. Anyone who can `get secrets` in a namespace can read every Secret in it.

**6.2 Where the value ends up.**

```bash
kubectl exec deploy/web -- printenv REDIS_PASSWORD
curl -s localhost:30080/config | jq .redis_password_set
```

**Expected:** the plain password, then `true`. Inside the container it's an ordinary environment variable; the app chooses not to print it.

**6.3 Where it is stored.** etcd is the cluster's database. On kind you are cluster admin, so you can look directly:

```bash
kubectl -n kube-system exec etcd-lab-control-plane -- etcdctl \
  --cacert /etc/kubernetes/pki/etcd/ca.crt \
  --cert /etc/kubernetes/pki/etcd/server.crt \
  --key /etc/kubernetes/pki/etcd/server.key \
  get /registry/secrets/default/redis-auth | cat -v | grep -ao 'REDIS_PASSWORD.\{0,40\}'
```

**Expected:** your password in plain text inside the stored record. kind does not encrypt Secrets at rest.

**6.4 Who may read them.**

```bash
kubectl auth can-i get secrets                                                  # you: yes
kubectl auth can-i get secrets --as=system:serviceaccount:default:default       # the Pods' identity: no
```

**Why it matters:** protecting Secrets is three separate jobs. RBAC decides who can read them (M4). Encryption at rest protects etcd: on OKE, you give the cluster an OCI Vault key and Secrets are stored encrypted with it. Keeping them out of Git is the third: Day 4 moves `redis-auth` into OCI Vault and syncs it with External Secrets.

**6.5 Rotate the password (and see what breaks).**

```bash
kubectl create secret generic redis-auth --from-literal=REDIS_PASSWORD="$(openssl rand -hex 12)" $do | kubectl apply -f -
kubectl rollout restart deployment/redis && kubectl rollout status deployment/redis
curl -s localhost:30080/api/info | jq '{hits, redis_error}'
```

**Expected:** `"redis_error": "Redis unavailable: AuthenticationError"`. Redis restarted with the new password, but the web Pods still hold the old one: environment variables are read once, when a container starts.

```bash
kubectl rollout restart deployment/web && kubectl rollout status deployment/web
curl -s localhost:30080/api/info | jq '{hits, redis_error}'
```

**Expected:** `hits` counting again from 1 (this Redis keeps no data on disk; M20 adds a volume) and `redis_error: null`.

## Exercise 7: ConfigMaps, env vs files, and when changes arrive (1.9)

**Where:** your track (kind or OKE)

*In the story:* the shop's settings change without a new image.

> **On OKE:** as written, with `localhost:8081` for `localhost:30080` and the port-forward from Exercise 5 still running (`jobs` shows it; if not, start it again).

**7.1 See the current config.**

```bash
curl -s localhost:30080/config | jq '{title: .env_at_startup.APP_TITLE, color: .env_at_startup.APP_COLOR, greeting: .greeting_file_now}'
kubectl exec deploy/web -- ls -la /etc/web
```

The listing shows `greeting.txt` as a symlink into a hidden `..data` folder. The kubelet writes each new version into a fresh folder, then switches the `..data` link in one step, so the app never reads a half-written file.

**7.2 Change the ConfigMap and watch.** Use two terminals.

```bash
# terminal A
watch -n5 "curl -s localhost:30080/config | jq -c '{title: .env_at_startup.APP_TITLE, greeting: .greeting_file_now}'"

# terminal B
kubectl patch configmap web-config --type merge -p \
  '{"data":{"APP_TITLE":"Shop v2","APP_COLOR":"#c05621","greeting.txt":"Updated without a restart!\n"}}'
```

**Expected:** within about a minute (up to two), the greeting in terminal A changes. The title does not, however long you wait.

**7.3 Apply the env change.**

```bash
kubectl rollout restart deployment/web
kubectl rollout status deployment/web
```

**Expected:** terminal A now shows `Shop v2`, and the page header at http://localhost:30080 turns orange.

| ConfigMap used as | When a change shows up | Notes |
|---|---|---|
| environment variable | after the Pod restarts | `rollout restart`; Helm and Kustomize automate this with a config hash |
| volume (whole folder) | after the kubelet syncs, about 1 minute | the app must re-read the file |
| volume with `subPath` | never, until the Pod restarts | no `..data` link to switch |

**7.4 Immutable ConfigMaps.**

```bash
kubectl create configmap frozen --from-literal=mode=prod $do | yq '.immutable = true' | kubectl apply -f -
kubectl patch configmap frozen --type merge -p '{"data":{"mode":"dev"}}'
kubectl delete configmap frozen
```

**Expected:** the patch fails with `field is immutable`. To change it you create a new ConfigMap (often with a version in its name) and point the Deployment at it. The kubelet also stops watching immutable ConfigMaps, which matters on large clusters.

**7.5 Clean up the two-tier app.** Exercise 9 deploys the web tier again, on OKE.

```bash
kubectl delete -f 06-web.yaml -f 05-web-config.yaml -f 04-redis.yaml
kubectl delete secret redis-auth
```

## Exercise 8: Connect to OCI and the shared OKE cluster

**Where:** OKE, whatever your track

*In the story:* the second half of the ticket: our cloud. Connect to the shared OKE cluster.

Until now everything ran on your own kind cluster. From here you also work on the class's shared OKE cluster in Hyderabad, in your own namespace `student$NN`.

**8.1 Create an API signing key.**

```bash
mkdir -p ~/.oci && chmod 700 ~/.oci
oci setup keys            # type N/A at both passphrase prompts (lab only)
cat ~/.oci/oci_api_key_public.pem
```

The CLI asks `Enter a passphrase for your private key ("N/A" for no passphrase)` and then `Repeat for confirmation`. Type `N/A` both times. Pressing Enter either asks again or leaves you with a key protected by a passphrase, and then every `oci` call fails with `Password was not given but private key is encrypted`. Check:

```bash
if grep -q ENCRYPTED ~/.oci/oci_api_key.pem; then echo "FAIL: key has a passphrase - redo 8.1 and type N/A at both prompts"; else openssl pkey -in ~/.oci/oci_api_key.pem -noout -passin pass:x && echo "OK: no passphrase"; fi
```

**Expected:** `OK: no passphrase`.

**Run `oci setup keys` only once.** Running it again replaces the key pair, so the key you uploaded in 8.2 stops working (new fingerprint, `401 NotAuthenticated`). To make a new key on purpose, use the re-key recipe in Troubleshooting.

**8.2 Upload it in the Console.** Sign in to the OCI Console as `$BATCH-$NN` (identity domain **training**, password on your slip) and select the **India South (Hyderabad)** region. Open the profile menu (top right), then **User settings**, then **Tokens and keys**. Under **API keys**, choose **Add API key**, then **Paste a public key**, paste the PEM from 8.1, and choose **Add**.

The Console shows a **Configuration file preview**. Copy it into `~/.oci/config`, then fix two lines:

```bash
nano ~/.oci/config
#   key_file=~/.oci/oci_api_key.pem
#   region=ap-hyderabad-1
```

**Check the region line.** The preview shows the region the Console was on when you opened it, often the home region (for example `us-ashburn-1`). `region` in the config is where the CLI sends its requests, not your home region, and it must be `ap-hyderabad-1`. With Ashburn, `oci os ns get` still works, but 9.1 fails with 404 and 9.2 creates your repository in Ashburn's registry.

Only you may read the file:

```bash
chmod 600 ~/.oci/config
ls -l ~/.oci
oci os ns get
```

**Expected:** `config` and `oci_api_key.pem` show `-rw-------` (otherwise the CLI prints a permissions warning), and `oci os ns get` prints `{"data": "<tenancy-namespace>"}`. A new API key can take 1-2 minutes to work: a `401` straight after uploading usually goes away if you wait and retry. A `401` after a re-key usually means a stale `fingerprint=` line (see the re-key recipe in Troubleshooting).

**8.3 Get the kubeconfig command from the Console.** Go to **Developer Services**, then **Kubernetes Clusters (OKE)**. Pick the compartment **k8s-pe** (under **training › courses**), open the class cluster, and choose **Access Cluster**, then **Local Access**. Use the **Copy** link next to the `oci ce cluster create-kubeconfig` command, and paste it with right-click → Paste (selecting it by hand often copies only the first line, and you get `Missing option '--cluster-id'`). It looks like this:

```bash
oci ce cluster create-kubeconfig --cluster-id ocid1.cluster.oc1.ap-hyderabad-1.aaaa... \
  --file $HOME/.kube/config --region ap-hyderabad-1 --token-version 2.0.0 \
  --kube-endpoint PUBLIC_ENDPOINT
```

If copying doesn't work, look up the cluster with the CLI instead:

```bash
TEN=$(awk -F= '/^tenancy=/{print $2}' ~/.oci/config)
COMP=$(oci iam compartment list --compartment-id "$TEN" --compartment-id-in-subtree true --all --name k8s-pe --query 'data[0].id' --raw-output)
CID=$(oci ce cluster list --compartment-id "$COMP" --name "$BATCH-oke" --lifecycle-state ACTIVE --query 'data[0].id' --raw-output)
oci ce cluster create-kubeconfig --cluster-id "$CID" --file "$HOME/.kube/config" --region ap-hyderabad-1 --token-version 2.0.0 --kube-endpoint PUBLIC_ENDPOINT
```

**Careful:** this adds OKE to your existing kubeconfig *and makes it the current context*. Give it a short name and your namespace, then check your prompt:

```bash
kubectl config rename-context "$(kubectl config current-context)" oke
kubectl config set-context oke --namespace=student$NN
kubectl config get-contexts
```

Look inside: `kubectl config view --minify` shows the `server`, your namespace and, under `users`, an `exec` section that runs `oci ce cluster generate-token`. There's no password in the file: each `kubectl` call gets a fresh short-lived token from your API key, which is why the file is useless on another machine.

**8.4 What you may do there.**

```bash
kubectl get nodes -o wide                              # allowed: read-only view of nodes
kubectl auth can-i create deployments                  # yes: admin in student$NN
kubectl auth can-i create deployments -n kube-system   # no
kubectl auth can-i delete nodes                        # no
kubectl describe resourcequota,limitrange              # your namespace's guard rails
```

**Expected:** three nodes with `10.0.10.x` internal IPs, version `v1.36.4`; `yes`, then `no`, `no`. On OKE a refusal reads `no - . Opc-Request-Id: <nil>`: the extra text comes from OKE's authorizer, and it still means no. The quota shows `requests.cpu 2`, `requests.memory 4Gi`, `pods 12`, `services.loadbalancers 1`.

Every `kubectl` call against OKE runs `oci ce cluster generate-token` to get a short-lived token from your API key, so it's slower than kind by about a second. Switching back is one command: `kubectl config use-context kind-lab`. Always look at the context in your prompt before you run `delete`.

> **Optional: see it in Headlamp.** Your desktop has a graphical viewer: **Applications → Development → Headlamp** (or the desktop icon; if XFCE asks, click **Launch Anyway**). It reads the same `~/.kube/config`, so `kind-lab` and `oke` both appear. On `oke` you may only see your own namespace, so add it once: gear icon (top right) → **Cluster** → `oke` → **Allowed namespaces** → type `student$NN` (your number, e.g. `student07`) → **+**. Then **Workloads → Pods** shows your Pods. It's only a viewer: the exercises stay with `kubectl`.

## Exercise 9: Push to OCIR and run on OKE (1.4, 1.7)

**Where:** OKE, whatever your track

*In the story:* the shop's image goes to the company registry, and the shop runs on OKE.

> **OKE track:** in 9.8, skip `kubectl config use-context kind-lab`: stay on `oke` and go back to Exercise 2.

**9.1 Set the registry details.**

```bash
NS=$(oci os ns get --query data --raw-output)
REG=ocir.ap-hyderabad-1.oci.oraclecloud.com
CLUSTER=$(kubectl config view --minify --context oke -o jsonpath='{.users[0].user.exec.args}' | grep -o 'ocid1.cluster[^"]*')
COMP=$(oci ce cluster get --cluster-id "$CLUSTER" --query 'data."compartment-id"' --raw-output)
echo "$NS  $COMP"
```

**9.2 Create your repository.** OCIR only creates repositories automatically in the root compartment, so you create yours in **k8s-pe**:

```bash
oci artifacts container repository create --compartment-id "$COMP" --display-name "$BATCH/student$NN/web"
```

(Console alternative: **Developer Services**, then **Container Registry**, compartment **k8s-pe**, **Create repository**, name `$BATCH/student$NN/web`, Private.)

**9.3 Generate an auth token and log in.** In the Console: profile menu, then **User settings**, then **Tokens and keys**. Under **Auth tokens**, choose **Generate token**, enter a description, and copy the token. It is shown only once.

```bash
read -rsp 'Auth token: ' TOKEN; echo
printf '%s' "$TOKEN" | podman login "$REG" -u "$NS/training/$BATCH-$NN" --password-stdin
unset TOKEN
```

**Expected:** `Login Succeeded!`. The username has three parts: tenancy namespace, identity domain, user name. The token never touches a file you own: Podman keeps the login in `$XDG_RUNTIME_DIR/containers/auth.json`, which is in memory. It lasts until the VM reboots or you run `podman logout "$REG"` (your user keeps running services after you log out, so logging out of the desktop doesn't clear it).

**9.4 Tag and push.**

```bash
podman tag localhost/web:1.0 "$REG/$NS/$BATCH/student$NN/web:1.0"
podman push "$REG/$NS/$BATCH/student$NN/web:1.0"
oci artifacts container image list --compartment-id "$COMP" --repository-name "$BATCH/student$NN/web" --query 'data.items[]."display-name"'
```

**Expected:** the push uploads only the layers OCIR doesn't have yet, and the list shows `$BATCH/student$NN/web:1.0`.

**9.5 Give the cluster a pull secret.** The repository is private, so OKE's nodes need credentials too. Reuse Podman's login instead of typing the token again. The Secret copies the whole `auth.json`, so it holds every registry you're logged in to; check first that it's only OCIR:

```bash
podman login --get-login "$REG"          # your OCIR user name; you should be logged in to no other registry
kubectl --context oke create secret generic ocir-pull \
  --type=kubernetes.io/dockerconfigjson \
  --from-file=.dockerconfigjson="$XDG_RUNTIME_DIR/containers/auth.json"
```

**9.6 Deploy.**

```bash
cd ~/lab/work/m02
sed -e "s#<REGISTRY>#$REG/$NS#" -e "s#<NN>#$NN#" oke/web-oke.yaml > oke/web-oke.mine.yaml
grep image: oke/web-oke.mine.yaml
kubectl --context oke apply -f oke/web-oke.mine.yaml
kubectl --context oke get pods -o wide -w        # Ctrl+C when 2/2 are Running
kubectl --context oke port-forward svc/web 8081:80 &
curl -s localhost:8081/api/info | jq '{title, pod, node, namespace, redis_error}'
kill %1
```

**Expected:** `"title": "Running on OKE"`, a node name from the OKE node pool (`10.0.x.x`) and `"namespace": "student07"` (your seat). `redis_error` is set because there's no Redis here: the page still works. The same image you built on your VM runs unchanged on a managed cluster.

**9.7 Break it, then fix it.** For each break, find the cause using only `kubectl get`, `describe` and `get events`, then roll back.

```bash
# Break 1: a tag that doesn't exist
kubectl --context oke set image deployment/web web=$REG/$NS/$BATCH/student$NN/web:9.9
kubectl --context oke rollout status deployment/web --timeout=40s     # gives up: the new Pod never starts
kubectl --context oke get events --field-selector reason=Failed --sort-by=.lastTimestamp | tail -3
kubectl --context oke rollout undo deployment/web

# Break 2: no pull secret
kubectl --context oke patch deployment web --type=json -p '[{"op":"remove","path":"/spec/template/spec/imagePullSecrets"}]'
kubectl --context oke rollout status deployment/web --timeout=40s
kubectl --context oke get events --field-selector reason=Failed --sort-by=.lastTimestamp | tail -3
kubectl --context oke rollout undo deployment/web
```

**Expected:** both end in `ImagePullBackOff`, but the events differ:
- Break 1: `manifest unknown: Manifest at path '<namespace>/$BATCH/student$NN/web/9.9' unknown`. The tag doesn't exist.
- Break 2: `denied: Anonymous users are only allowed read access on public repos`. There are no credentials. This happens even on a node that already has the image cached.

The old Pods keep serving in both cases. `rollout undo` may print a warning about `last-applied-configuration`; it's harmless. `rollout status --timeout` stops by itself, so you don't need Ctrl+C as with `get pods -w`.

**9.8 Clean up OKE, keep the image.**

```bash
kubectl --context oke delete -f oke/web-oke.mine.yaml
kubectl config use-context kind-lab
```

Keep `localhost/web:1.0` in kind, the OCIR repository and the `ocir-pull` Secret: later modules start from them.

**Close the ticket (KG-102):** show the developers the shop answering on kind with its Redis (Exercise 5), and the same image, pulled from OCIR, answering on OKE (Exercise 9).

## End of Day 1 at Kestrel Goods

> At 17:50 a message arrives from the storefront team: "Today's release dropped 14 orders in the 40 seconds it took. And the cloud team patches every node tomorrow night. Will the shop survive both?"
>
> **Tomorrow's first ticket:** KG-103.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `podman build` hangs or fails at `pip install` | no route to PyPI from the VM | `curl -sI https://pypi.org/simple/ \| head -1`; if that fails, tell the instructor (egress/NAT) |
| `podman save` says `docker-archive doesn't support modifying existing images` | the `.tar` from an earlier run is still there | `rm -f /tmp/web-1.0.tar` (or `web-1.1.tar`), then save again |
| Pod on kind: `ErrImagePull` for `localhost/web:x` | image not loaded into kind, or `imagePullPolicy: Always` | `podman save` + `kind load image-archive` (Ex 1.5); keep `IfNotPresent` |
| kind was recreated and the web image is gone | `lab cluster` loads only the pre-pulled images | load `localhost/web:1.0` (and 1.1) again |
| http://localhost:30080 refuses the connection | `web-nodeport` missing, or Pods not Ready | `kubectl get svc web-nodeport`; `kubectl get pods -l app=web` |
| `/api/info` returns `Internal Server Error`; `kubectl logs` shows `invalid literal for int() ... 'tcp://10.96...:6379'` | Kubernetes injects `REDIS_PORT=tcp://<ClusterIP>:6379` into every Pod because a Service is named `redis` (service links), and an old copy of `06-web.yaml` or of the app doesn't override it | `lab update`, copy `m02/06-web.yaml` again (it sets `REDIS_PORT: "6379"`), rebuild and reload `localhost/web:1.0`, then `kubectl apply -f 06-web.yaml` |
| Page shows `Redis unavailable: AuthenticationError` | Secret changed, web not restarted | `kubectl rollout restart deployment/web` |
| Greeting doesn't change after editing the ConfigMap | still within the sync delay, or a `subPath` mount | wait 2 minutes; check `kubectl exec deploy/web -- cat /etc/web/greeting.txt` |
| `TypeError: Password was not given but private key is encrypted` | the key was made with a passphrase in 8.1 | make a new key with the re-key recipe below, typing `N/A` at both prompts |
| `oci setup keys` crashes with `FileNotFoundError` | `~/.oci/config` exists but its key file was deleted; the CLI reads `key_file` first | re-key recipe below |
| Re-key recipe (new API key) | | `mv ~/.oci/config ~/.oci/config.keep; oci setup keys; mv ~/.oci/config.keep ~/.oci/config` (N/A at both prompts). Upload the new public key in the Console and delete the old one. Then fix the fingerprint: `FP=$(openssl rsa -pubin -in ~/.oci/oci_api_key_public.pem -outform DER 2>/dev/null \| openssl md5 -c \| awk '{print $NF}'); sed -i "s/^fingerprint=.*/fingerprint=$FP/" ~/.oci/config` |
| `oci ce cluster get` 404, or the repository is in the wrong region | `region=` in `~/.oci/config` isn't `ap-hyderabad-1` | set `region=ap-hyderabad-1` (8.2) |
| `oci` says `NotAuthenticated` (401) | wrong fingerprint, key_file path, or user OCID in `~/.oci/config` | compare with the Console's configuration preview; `oci setup repair-file-permissions --file ~/.oci/config` |
| `kubectl` on OKE: `Unauthorized` | as above (the token comes from your API key), or the OCI CLI can't reach Hyderabad | `oci ce cluster generate-token --cluster-id <ocid> --region ap-hyderabad-1` and read the error |
| `kubectl` on OKE: `forbidden` | wrong namespace | `kubectl config get-contexts` shows `student$NN` on `oke` |
| `podman login` returns `unauthorized` | username format or an old token | `<namespace>/training/$BATCH-$NN`; generate a new token (a user can hold at most two) |
| `podman push` returns `denied` or `NAME_UNKNOWN` | repository missing, or in the wrong compartment | redo 9.2; the repo name must match `$BATCH/student$NN/web` exactly |
| OKE Pod `ImagePullBackOff` | tag typo, no `ocir-pull`, or the Secret was created with an expired login | `kubectl describe pod`; recreate `ocir-pull` after a fresh `podman login` |
| `lab: command not found`, or `lab-update` says `No lab repository configured` | Your VM was set up before 4 Dec 2026 (older lab tools) | Use the old names: `lab-update`, `lab-kind`. No `~/lab/course`? `git clone https://github.com/workshop-training-labs/k8s-pe-student ~/lab/course` |
