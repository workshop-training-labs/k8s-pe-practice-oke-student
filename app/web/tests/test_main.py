import time
import importlib, os
import fakeredis, pytest, redis
from fastapi.testclient import TestClient

@pytest.fixture
def client(tmp_path, monkeypatch):
    g = tmp_path / "greeting.txt"; g.write_text("Hello from a ConfigMap")
    monkeypatch.setenv("GREETING_FILE", str(g))
    monkeypatch.setenv("APP_TITLE", "Lab <b>web</b>")
    monkeypatch.setenv("APP_COLOR", "red;}</style><script>x</script>")
    monkeypatch.setenv("POD_NAME", "web-abc")
    import app.main as m; importlib.reload(m)
    m._redis = fakeredis.FakeRedis(decode_responses=True)
    return TestClient(m.app), m, g

def test_index_counts_and_escapes(client):
    c, m, g = client
    r1 = c.get("/"); r2 = c.get("/")
    assert r1.status_code == 200 and "Visits: <b>2</b>" in r2.text
    assert "Hello from a ConfigMap" in r2.text and "web-abc" in r2.text
    assert "<b>web</b>" not in r2.text and "&lt;b&gt;web&lt;/b&gt;" in r2.text     # title escaped
    assert "<script>" not in r2.text and "background:#2b6cb0" in r2.text            # bad colour rejected

def test_greeting_file_is_live_env_is_snapshot(client, monkeypatch):
    c, m, g = client
    g.write_text("Changed without restart")
    monkeypatch.setenv("APP_TITLE", "changed env")
    j = c.get("/config").json()
    assert j["greeting_file_now"] == "Changed without restart"
    assert j["env_at_startup"]["APP_TITLE"] == "Lab <b>web</b>"
    assert j["redis_password_set"] is False

def test_health_and_ready(client):
    c, m, g = client
    assert c.get("/healthz").json() == {"status": "ok"}
    assert c.get("/readyz").status_code == 200

def test_redis_down(client):
    c, m, g = client
    m._redis = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2, socket_timeout=0.2)
    assert c.get("/healthz").status_code == 200          # liveness ignores Redis
    r = c.get("/readyz"); assert r.status_code == 503
    assert "Redis unavailable" in c.get("/").text and c.get("/").status_code == 200
    assert c.get("/api/info").json()["hits"] is None

def test_redis_down_fails_fast(client):
    # the app's own client (no injected one): no Redis on 127.0.0.1:1 -> answer well under 1 s
    c, m, g = client
    m._redis = None
    m.SETTINGS["REDIS_HOST"], m.SETTINGS["REDIS_PORT"] = "127.0.0.1", "1"
    t = time.monotonic()
    assert c.get("/api/info").json()["hits"] is None
    assert time.monotonic() - t < 1.0

def test_api_info_delay(client):
    c, m, g = client
    t = time.monotonic(); assert c.get("/api/info?delay=0.3").status_code == 200
    assert time.monotonic() - t >= 0.3
    t = time.monotonic(); c.get("/api/info"); assert time.monotonic() - t < 0.3

def test_missing_greeting_file(client, monkeypatch):
    c, m, g = client
    g.unlink()
    assert c.get("/api/info").json()["greeting"] == "(no greeting file mounted)"

def test_chaos_liveness_breaks_healthz_only(client):
    c, m, g = client
    assert c.post("/chaos/liveness").json()["healthz"] == 500
    r = c.get("/healthz")
    assert r.status_code == 500 and r.json()["status"] == "broken"
    assert c.get("/readyz").status_code == 200          # readiness is a separate question

def test_chaos_alloc_holds_memory(client):
    c, m, g = client
    assert c.post("/chaos/alloc?mb=2").json()["held_mib"] == 2
    assert c.post("/chaos/alloc?mb=3").json()["held_mib"] == 5

def test_chaos_burn_returns_at_once(client):
    c, m, g = client
    assert c.post("/chaos/burn?seconds=1").json()["burning_seconds"] == 1


# --- M06 / M11 hooks ---------------------------------------------------------------
def _reload(monkeypatch, tmp_path, **env):
    for k in ("METRICS", "ERROR_RATE", "OTEL_EXPORTER_OTLP_ENDPOINT"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("GREETING_FILE", str(tmp_path / "none.txt"))
    from prometheus_client import REGISTRY     # a reload would register the same metrics twice
    for col in [c for c in list(REGISTRY._collector_to_names) if type(c).__name__ in ("Counter", "Histogram")]:
        REGISTRY.unregister(col)
    import app.main as m; importlib.reload(m)
    m._redis = fakeredis.FakeRedis(decode_responses=True)
    return TestClient(m.app), m

def test_hooks_off_by_default(monkeypatch, tmp_path):
    c, m = _reload(monkeypatch, tmp_path)
    assert c.get("/metrics").status_code == 404
    assert all(c.get("/api/info").status_code == 200 for _ in range(50))
    assert not m.OTEL

def test_metrics_counts_by_route_template(monkeypatch, tmp_path):
    c, m = _reload(monkeypatch, tmp_path, METRICS="on")
    c.get("/"); c.get("/api/info"); c.get("/api/info?delay=0")
    body = c.get("/metrics").text
    assert 'http_requests_total{method="GET",route="/api/info",status="200"} 2.0' in body
    assert 'http_request_duration_seconds_bucket{le="0.005",method="GET",route="/"}' in body
    assert 'route="/metrics"' not in body

def test_error_rate_one_always_fails_and_is_counted(monkeypatch, tmp_path):
    c, m = _reload(monkeypatch, tmp_path, ERROR_RATE="1", METRICS="on")
    assert c.get("/").status_code == 500 and c.get("/api/info").status_code == 500
    assert c.get("/healthz").status_code == 200 and c.get("/readyz").status_code == 200   # probes stay green
    assert 'route="/api/info",status="500"} 1.0' in c.get("/metrics").text

def test_error_rate_fraction(monkeypatch, tmp_path):
    c, m = _reload(monkeypatch, tmp_path, ERROR_RATE="0.2")
    bad = sum(c.get("/api/info").status_code == 500 for _ in range(500))
    assert 50 <= bad <= 150

def test_otel_on_app_still_works_without_collector(monkeypatch, tmp_path):
    c, m = _reload(monkeypatch, tmp_path, OTEL_EXPORTER_OTLP_ENDPOINT="http://127.0.0.1:9", OTEL_SERVICE_NAME="web")
    assert m.OTEL and c.get("/api/info").status_code == 200   # nothing listens on :9: export fails, app doesn't
