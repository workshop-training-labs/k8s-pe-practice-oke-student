#!/usr/bin/env bash
# lab start m10 - the platform this module builds on: web 1.0, 1.1 and 1.2 in kind, Prometheus (M7), Envoy Gateway (M9).
source "$(dirname "$0")/../lib/catchup.sh"
HERE="$(cd "$(dirname "$0")" && pwd)"
cu_context
cu_metrics_server
cu_web_image 1.0
cu_web_image 1.1
cu_web_image 1.2 0.2            # 1.2 is built to fail one request in five
if helm status monitoring -n monitoring >/dev/null 2>&1; then say "Prometheus already installed"; else
  say "installing Prometheus from ~/lab/charts"
  helm upgrade --install monitoring "$HOME"/lab/charts/kube-prometheus-stack-*.tgz -n monitoring --create-namespace \
    -f "$HERE/monitoring-values.yaml" --wait --timeout 10m >/dev/null
fi
if helm status eg -n envoy-gateway-system >/dev/null 2>&1; then say "Envoy Gateway already installed"; else
  say "installing Envoy Gateway from ~/lab/charts"
  helm upgrade --install eg "$HOME"/lab/charts/gateway-helm-*.tgz -n envoy-gateway-system --create-namespace --wait --timeout 10m >/dev/null
fi
kubectl apply -f "$HERE/00-gateway.yaml" >/dev/null
kubectl wait --for=condition=Programmed gateway/shop --timeout=180s >/dev/null
say "Gateway shop is ready on localhost:30080"
cu_done
