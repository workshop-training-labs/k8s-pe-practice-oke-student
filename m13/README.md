# M13 · RBAC, ServiceAccounts and NetworkPolicy

Outline topic 4.3. You find out who you are to the API server, give a ServiceAccount exactly the rights a deploy pipeline needs, create a human user with a certificate, let a Pod call the API with its own short-lived token, and fence a namespace with NetworkPolicies so only the frontend can reach the database.

> **Ticket KG-113** · from: the auditors
>
> "Our CI pipeline is cluster-admin, and every service can reach Redis."
>
> **Done when:** the pipeline has exactly the rights it needs, a person signs in with a certificate, and only the web tier reaches Redis (Exercises 2-6).

**Time:** about 1 hour 45 minutes.

Key terms: [GLOSSARY.md#m13](../GLOSSARY.md#m13)

**You need:** the kind cluster. No catch-up script: this module creates everything it uses.

## Before you start

```bash
lab status
cp -r ~/lab/course/m13 ~/lab/work/ && cd ~/lab/work/m13
```

**The three questions the API server asks about every request:** **Authentication**, who are you (client certificate, bearer token, OIDC)? **Authorization**, may you do this verb on this resource here (RBAC)? **Admission**, is the object acceptable (quotas, policies, webhooks, M3 and M14)? Kubernetes has no user database: users exist only as names inside certificates or tokens. ServiceAccounts are the one kind of identity Kubernetes stores itself.

> **Your track in this module:** Exercise 1: your track · Exercise 2: your track · Exercise 3: **kind** · Exercise 4: your track · Exercise 5: **kind** · Exercise 6: your track · Break-fix challenge: your track.
> OKE track: exercises marked **kind** run in context `kind-lab` (`kubectl config use-context kind-lab`); switch back with `kubectl config use-context oke`. Your prompt shows the context.

## Exercise 1: Who am I?

**Where:** your track (kind or OKE)

*In the story:* the auditors start with one question: who are you to this cluster, and what may you do?

> **On OKE:** `kubectl auth whoami` shows your OCI user (OKE signs you in with an OCI token, `oci ce cluster generate-token`, not a client certificate). You can't list ClusterRoleBindings: that's cluster-wide. See what you may do instead: `kubectl auth can-i --list | head -20` and `kubectl get rolebinding` (your namespace's `admin` binding is the reason).

```bash
kubectl auth whoami
kubectl config view --minify -o jsonpath='{.users[0].name}{"\n"}'
kubectl get clusterrolebinding -o wide | grep -E 'cluster-admin|kubeadm:cluster-admins'
kubectl auth can-i '*' '*' --all-namespaces
```

**Expected:**

```
ATTRIBUTE                                           VALUE
Username                                            kubernetes-admin
Groups                                              [kubeadm:cluster-admins system:authenticated]
Extra: authentication.kubernetes.io/credential-id   [X509SHA256=da13ad59…]
kind-lab
cluster-admin            ClusterRole/cluster-admin   8h   system:masters
kubeadm:cluster-admins   ClusterRole/cluster-admin   8h   kubeadm:cluster-admins
yes
```

You authenticate with a client certificate (`X509SHA256=…`) whose subject says user `kubernetes-admin`, group `kubeadm:cluster-admins`. The **group**, not the user, is bound to `cluster-admin`: that's why `can-i '*' '*'` says `yes`. On OKE (M2), your identity was your OCI user, mapped by OKE, and bound only in `student$NN`.

## Exercise 2: A ServiceAccount for a deploy pipeline (4.3)

**Where:** your track (kind or OKE)

*In the story:* the audit finding: "the CI pipeline is cluster-admin". Give it only what it needs.

> **On OKE:**
> - `oke-yaml 01-storefront.yaml | kubectl apply -f -`: the pipeline's ServiceAccount, Role and RoleBinding go in your namespace. Drop `-n storefront` from every command, and set `SA=system:serviceaccount:student$NN:deployer`.
> - For the "another namespace" test, `-n default` still works: the answer is `no`.
> - The context: `kubectl config set-context deployer@oke --cluster=$(kubectl config view --minify --context oke -o jsonpath='{.clusters[0].name}') --user=deployer --namespace=student$NN`, and use `--context deployer@oke`. Use `--image=$(oke-yaml --image docker.io/library/nginx:stable)` for `hello` (and the pull secret: `kubectl --context deployer@oke create deployment hello ... --dry-run=client -o yaml | oke-yaml - | kubectl --context deployer@oke apply -f -`).

**2.1 Role and RoleBinding.**

```bash
cat 01-storefront.yaml
kubectl apply -f 01-storefront.yaml
SA=system:serviceaccount:storefront:deployer
kubectl auth can-i create deployments -n storefront --as=$SA
kubectl auth can-i delete pods -n storefront --as=$SA
kubectl auth can-i create deployments -n default --as=$SA
kubectl auth can-i get secrets -n storefront --as=$SA
kubectl auth can-i --list -n storefront --as=$SA | head -12
```

**Expected:** `yes`, `no`, `no`, `no`, then:

```
Resources                                       Non-Resource URLs   Resource Names   Verbs
selfsubjectreviews.authentication.k8s.io        []                  []               [create]
selfsubjectaccessreviews.authorization.k8s.io   []                  []               [create]
selfsubjectrulesreviews.authorization.k8s.io    []                  []               [create]
deployments.apps                                []                  []               [get list watch create update patch delete]
replicasets.apps                                []                  []               [get list watch create update patch delete]
pods/log                                        []                  []               [get list watch]
pods                                            []                  []               [get list watch]
                                                [/api/*]            []               [get]
...
```

The Role's rules plus a few that every authenticated identity gets (self-subject reviews, discovery URLs). A **Role** is a list of allowed verbs on resources in one namespace; a **RoleBinding** gives it to subjects. There is no "deny": RBAC only adds permissions.

**2.2 Use it for real, with a short-lived token.**

```bash
TOKEN=$(kubectl -n storefront create token deployer --duration=1h)
echo $TOKEN | cut -d. -f2 | base64 -d 2>/dev/null | jq '{sub, aud, exp: (.exp|todate)}'
kubectl --token=$TOKEN auth whoami | head -2
```

**Expected:**

```
{
  "sub": "system:serviceaccount:storefront:deployer",
  "aud": [
    "https://kubernetes.default.svc.cluster.local"
  ],
  "exp": "2026-12-04T00:36:47Z"
}
ATTRIBUTE   VALUE
Username    kubernetes-admin
```

The token is a JWT for the ServiceAccount, valid 1 hour. But `whoami` with `--token` still says **kubernetes-admin**: your kubeconfig user also has a client certificate, kubectl presents it during the TLS handshake, and the API server authenticates the certificate first. Tested this way, the deployer would seem to have every right. Put the token in a kubeconfig user of its own:

```bash
kubectl config set-credentials deployer --token=$TOKEN
kubectl config set-context deployer@lab --cluster=kind-lab --user=deployer --namespace=storefront
kubectl --context deployer@lab auth whoami | head -2
kubectl --context deployer@lab create deployment hello --image=docker.io/library/nginx:stable
kubectl --context deployer@lab rollout status deploy/hello
kubectl --context deployer@lab get secrets
kubectl --context deployer@lab get nodes
```

**Expected:**

```
Username    system:serviceaccount:storefront:deployer
deployment.apps/hello created
deployment "hello" successfully rolled out
Error from server (Forbidden): secrets is forbidden: User "system:serviceaccount:storefront:deployer" cannot list resource "secrets" in API group "" in the namespace "storefront"
Error from server (Forbidden): nodes is forbidden: User "system:serviceaccount:storefront:deployer" cannot list resource "nodes" in API group "" at the cluster scope
```

Read the error: it names the identity, verb, resource and namespace (or cluster scope), exactly what a missing rule needs. Check `auth whoami` whenever a permission test surprises you.

**Why it matters:** a CI/CD system (or Argo CD on Day 5) should never hold your admin kubeconfig. Give it a ServiceAccount scoped to the namespaces it deploys to, with short-lived tokens (`kubectl create token`, or OIDC federation from GitHub Actions/OCI DevOps) instead of long-lived secrets.

## Exercise 3: A human user with a client certificate (4.3)

**Where:** kind, whatever your track

*In the story:* a new colleague, Jane, needs read access with her own name on it, not a shared admin file.

```bash
openssl genrsa -out jane.key 2048
openssl req -new -key jane.key -out jane.csr -subj "/CN=jane/O=dev"
cat <<EOF | kubectl apply -f -
apiVersion: certificates.k8s.io/v1
kind: CertificateSigningRequest
metadata: {name: jane}
spec:
  request: $(base64 -w0 < jane.csr)
  signerName: kubernetes.io/kube-apiserver-client
  expirationSeconds: 86400
  usages: [client auth]
EOF
kubectl get csr jane
kubectl certificate approve jane
kubectl get csr jane -o jsonpath='{.status.certificate}' | base64 -d > jane.crt
openssl x509 -in jane.crt -noout -subject -issuer -enddate
```

**Expected:**

```
NAME   AGE   SIGNERNAME                            REQUESTOR          REQUESTEDDURATION   CONDITION
jane   0s    kubernetes.io/kube-apiserver-client   kubernetes-admin   24h                 Pending
certificatesigningrequest.certificates.k8s.io/jane approved
subject=O=dev, CN=jane
issuer=CN=kubernetes
notAfter=Dec  4 23:32:13 2026 GMT
```

The CSR goes from `Pending` to `Approved,Issued` (`kubectl get csr jane` again shows it). The certificate is issued by the cluster CA (`CN=kubernetes`) and valid 24 hours. **CN becomes the user name, O the group.**

```bash
kubectl config set-credentials jane --client-key=jane.key --client-certificate=jane.crt --embed-certs
kubectl config set-context jane@lab --cluster=kind-lab --user=jane --namespace=storefront
kubectl --context jane@lab get pods
kubectl create rolebinding dev-view --clusterrole=view --group=dev -n storefront
kubectl --context jane@lab get pods
kubectl --context jane@lab auth whoami
```

**Expected:**

```
Error from server (Forbidden): pods is forbidden: User "jane" cannot list resource "pods" in API group "" in the namespace "storefront"
rolebinding.rbac.authorization.k8s.io/dev-view created
NAME                     READY   STATUS    RESTARTS   AGE
hello-77f4776d96-67l5d   1/1     Running   0          2m
Username   jane
Groups     [dev system:authenticated]
```

First `Forbidden`: Jane is authenticated, not authorized. Then the Pod list, once the **group** `dev` has `view` in `storefront`. Binding groups rather than users means onboarding someone is just issuing them a credential with the right group.

**Why certificates are a poor fit for people:** they can't be revoked before they expire (Kubernetes has no CRL), and anyone with the key is Jane. Real clusters use OIDC (Keycloak in M15, OCI IAM on OKE) with short-lived tokens. Keep client certificates for break-glass admin access.

## Exercise 4: A Pod that calls the API (4.3)

**Where:** your track (kind or OKE)

*In the story:* some of the shop's own Pods call the API. Give them the least they need, and see the token they carry.

> **On OKE:** `oke-yaml 02-pod-reader.yaml | kubectl apply -f -`, and drop `-n storefront` from the commands. The Pod's token is the same kind of projected token; only the issuer (`iss`) is OKE's.

```bash
kubectl apply -f 02-pod-reader.yaml
kubectl -n storefront wait --for=condition=Ready pod/inspector
kubectl -n storefront exec inspector -- ls /var/run/secrets/kubernetes.io/serviceaccount/
kubectl -n storefront exec inspector -- sh -c 'T=$(cat /var/run/secrets/kubernetes.io/serviceaccount/token); \
  curl -s --cacert /var/run/secrets/kubernetes.io/serviceaccount/ca.crt -H "Authorization: Bearer $T" \
  https://kubernetes.default.svc/api/v1/namespaces/storefront/pods | grep -o "\"kind\": \"PodList\""'
kubectl -n storefront exec inspector -- sh -c 'T=$(cat /var/run/secrets/kubernetes.io/serviceaccount/token); \
  curl -s -o /dev/null -w "%{http_code}\n" --cacert /var/run/secrets/kubernetes.io/serviceaccount/ca.crt -H "Authorization: Bearer $T" \
  https://kubernetes.default.svc/api/v1/namespaces/storefront/secrets'
kubectl -n storefront get pod inspector -o jsonpath='{.spec.volumes[0].projected.sources[0].serviceAccountToken}{"\n"}'
kubectl -n storefront exec inspector -- cat /var/run/secrets/kubernetes.io/serviceaccount/token | cut -d. -f2 | base64 -d 2>/dev/null | jq -c '{sub, exp: (.exp|todate), pod: .["kubernetes.io"].pod.name}'
```

**Expected:**

```
ca.crt
namespace
token
"kind": "PodList"
403
{"expirationSeconds":3607,"path":"token"}
{"sub":"system:serviceaccount:storefront:inspector","exp":"2027-12-03T23:37:23Z","pod":"inspector"}
```

The Pod list works (ClusterRole `view` bound in `storefront`); Secrets give `403` (`view` deliberately excludes Secrets). The token is **projected** and **bound** to this Pod: useless once the Pod is deleted. It asks for 3607 seconds, yet `exp` is a year away: the API server extends projected tokens by default (`--service-account-extend-token-expiration`) so that old clients which never re-read the file keep working, and it logs any use after the first hour. The kubelet still refreshes the file well before that: once 80% of the requested lifetime has passed (about 48 minutes here).

**Why it matters:** every Pod gets a token by default, even if it never calls the API. For workloads that don't need it set `automountServiceAccountToken: false`: one less credential to steal if the container is compromised. On OKE, the same projected tokens are what **workload identity** exchanges for OCI credentials (no API keys in Pods).

## Exercise 5: Built-in and aggregated ClusterRoles

**Where:** kind, whatever your track

*In the story:* how the built-in roles grow when you add a new kind of object.

```bash
kubectl get clusterrole view edit admin cluster-admin
kubectl get clusterrole view -o jsonpath='{.aggregationRule}{"\n"}' | jq .
kubectl describe clusterrole view | grep -E 'secrets|pods ' 
kubectl get clusterrole edit -o yaml | grep -B2 -A2 'secrets' | head
kubectl get clusterrole -l rbac.authorization.k8s.io/aggregate-to-view=true -o name
```

**Expected:** the four roles exist; `view`'s aggregation rule is `{"clusterRoleSelectors":[{"matchLabels":{"rbac.authorization.k8s.io/aggregate-to-view":"true"}}]}`; `describe` lists `pods [get list watch]` and no `secrets`; `edit` lists `secrets`; and two roles carry the label: `system:aggregate-to-view` and `system:metrics-server-aggregated-reader`.

`view`, `edit` and `admin` are **aggregated**: their rules are collected from other ClusterRoles carrying labels like `rbac.authorization.k8s.io/aggregate-to-view: "true"`, so add-ons can extend them: Metrics Server (M4) added `pods.metrics.k8s.io` to `view` this way, and KEDA, Istio and Argo CD do the same. `view` has no Secrets; `edit` can read and write them, which is why `edit` effectively includes reading every ServiceAccount token in the namespace.

## Exercise 6: NetworkPolicy (4.3)

**Where:** your track (kind or OKE)

*In the story:* the second finding: "every service can reach Redis". Only the storefront may.

> **On OKE:**
> - Start from a namespace with nothing else running: `default-deny` cuts off **every** Pod in your namespace, not only this exercise's.
> - `oke-yaml 03-netpol-app.yaml | kubectl apply -f -` and later `oke-yaml 04-netpol.yaml | kubectl apply -f -`; drop `-n shop`, and write `backend` for `backend.shop`.
> - Skip the `outsider` lines: you have no second namespace. (Another student's namespace would do, with their permission; it's blocked the same way.)
> - The class cluster enforces NetworkPolicy with Calico in policy-only mode next to Flannel. If `intruder` still gets `PONG` after `04-netpol.yaml`, tell the instructor: with Flannel alone, OKE stores the policies and enforces none of them, which is worth knowing before an audit.

**6.1 Wide open first.**

```bash
kubectl apply -f 03-netpol-app.yaml
kubectl -n shop wait --for=condition=Ready pod/frontend pod/intruder --timeout=90s
kubectl -n shop rollout status deploy/backend
until kubectl -n shop exec frontend -- redis-cli -h backend PING; do sleep 1; done
kubectl -n shop exec intruder -- redis-cli -h backend PING
kubectl -n default run outsider --image=docker.io/library/redis:7 -- sleep infinity
kubectl -n default wait --for=condition=Ready pod/outsider
kubectl -n default exec outsider -- redis-cli -h backend.shop PING
```

**Expected:** three `PONG`s. The first one may follow a `Could not connect to Redis at backend:6379: Connection refused`: for a second after the backend is Ready, kube-proxy's rules for the Service have no endpoint yet and reject the connection (M9); the loop retries. By default every Pod can reach every other Pod in the cluster, across namespaces.

**6.2 Default deny, then allow exactly what's needed.**

```bash
cat 04-netpol.yaml
kubectl apply -f 04-netpol.yaml
kubectl -n shop get networkpolicy
kubectl -n shop exec frontend -- redis-cli -h backend PING
kubectl -n shop exec intruder -- timeout 5 redis-cli -h backend PING; echo "exit $?"
kubectl -n default exec outsider -- timeout 5 redis-cli -h backend.shop PING; echo "exit $?"
kubectl -n shop exec frontend -- timeout 5 redis-cli -h kube-dns.kube-system PING; echo "exit $?"
```

**Expected:**

```
NAME                    POD-SELECTOR    AGE
allow-dns               <none>          0s
backend-from-frontend   tier=backend    0s
default-deny            <none>          0s
frontend-to-backend     tier=frontend   0s
PONG
command terminated with exit code 124
exit 124
command terminated with exit code 124
exit 124
command terminated with exit code 124
exit 124
```

`PONG` only from `frontend`. `intruder` and `outsider` time out (`exit 124` from `timeout`): their packets are dropped, not refused. `frontend` can resolve names (DNS is allowed) but can't open anything else: the last test, to CoreDNS on port 6379, times out too.

| Policy | Selects | Effect |
|---|---|---|
| `default-deny` | every Pod in `shop` | nothing in, nothing out, unless another policy allows it |
| `allow-dns` | every Pod in `shop` | egress to CoreDNS on 53 |
| `backend-from-frontend` | backend | ingress from frontend Pods on 6379 |
| `frontend-to-backend` | frontend | egress to backend Pods on 6379 |

Policies are **additive allow-lists** per Pod: once any policy selects a Pod for a direction, only what some policy allows gets through. Both ends need a matching rule (egress on the client, ingress on the server) when both are under default deny.

**Why it matters:** NetworkPolicy is enforced by the **CNI plugin**, not by Kubernetes itself. kindnet (kind's CNI) enforces it, as you just saw; on OKE, flannel does **not**, so you install Calico to enforce NetworkPolicy (Oracle documents this setup). The OCI VCN-Native Pod Networking CNI gives Pods VCN IP addresses, so network security groups (NSGs) can filter their traffic, but that is coarse filtering at the VCN level, not NetworkPolicy. A NetworkPolicy object on a cluster whose CNI ignores it is silently a no-op.

## Break-fix challenge

**Where:** your track (kind or OKE)

*In the story:* after a policy "clean-up", the storefront can't find Redis any more.

> **On OKE:** drop `-n shop`. The break-fix only breaks where NetworkPolicy is enforced (see Exercise 6).

```bash
kubectl -n shop delete networkpolicy allow-dns
kubectl -n shop exec frontend -- timeout 10 redis-cli -h backend PING; echo "exit $?"
```

The frontend can no longer reach the backend (`exit 124` after 10 seconds), although `backend-from-frontend` and `frontend-to-backend` are unchanged. Explain why, and fix it **without** using an IP address.

<details><summary>Hint, then the fix</summary>

`redis-cli -h backend` has to resolve `backend` first, and DNS (UDP/TCP 53 to CoreDNS in `kube-system`) is egress like anything else. Under default deny, no DNS means no connection, whatever the other policies say. `kubectl -n shop exec frontend -- timeout 5 getent hosts backend` times out too, while the same `PING` to the Service's ClusterIP (`kubectl -n shop get svc backend`) answers `PONG`. Put the DNS policy back: `kubectl apply -f 04-netpol.yaml`. "Default deny broke everything" is almost always DNS.

</details>

**Close the ticket (KG-113):** answer both audit findings with evidence: `kubectl auth can-i --list --as=$SA` for the pipeline (Exercise 2), and the three `redis-cli` results after `04-netpol.yaml` (Exercise 6).

## Clean-up

```bash
kubectl -n default delete pod outsider
kubectl delete ns shop storefront
kubectl delete csr jane
kubectl config delete-context jane@lab; kubectl config delete-user jane
kubectl config delete-context deployer@lab; kubectl config delete-user deployer
rm -f jane.key jane.csr jane.crt
kubectl config current-context
```

> **On OKE:** in context `oke`: `oke-yaml 04-netpol.yaml 03-netpol-app.yaml 02-pod-reader.yaml 01-storefront.yaml | kubectl delete --ignore-not-found -f -`, `kubectl delete deploy hello --ignore-not-found` and `kubectl config delete-context deployer@oke`. Skip the namespace and CSR lines there.

**Expected** (about 45 seconds): the last line says `kind-lab`. Deleting a namespace deletes its Roles, RoleBindings, ServiceAccounts (and their tokens) and NetworkPolicies with it.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| A ServiceAccount token seems to have admin rights | `kubectl --token=…` still sends your admin client certificate | `kubectl --token=… auth whoami`; use a kubeconfig user with only the token |
| `can-i` says `yes` but the real call is `Forbidden` | you tested a different namespace or subresource (`pods/log`, `pods/exec`) | `kubectl auth can-i --list -n <ns> --as=<subject>` |
| `error: You must be logged in to the server (Unauthorized)` with `--token` | token expired, or copied with a line break | create a new one |
| CSR stays `Pending` | not approved yet | `kubectl certificate approve jane` |
| `jane@lab` uses your admin rights | context points at the wrong user | `kubectl config view --minify --context jane@lab` |
| NetworkPolicy has no effect | the CNI doesn't enforce it, or the policy's `podSelector` matches nothing | `kubectl -n shop describe networkpolicy`; check labels |
| Everything times out after default deny | DNS egress missing | the `allow-dns` policy |
| `Connection refused` from `backend` right after apply | Redis not listening yet | `kubectl -n shop rollout status deploy/backend` (it has a readiness probe) |
