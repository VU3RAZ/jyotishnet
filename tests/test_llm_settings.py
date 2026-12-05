"""The model settings (URL, model, key) and the prompt fixes: one topic's statements only,
no yoga names in the chart facts, and a checker that flags a yoga named by the model."""

import io
import json
import urllib.error

import pytest

from fastapi.testclient import TestClient

import jyotishnet_engine.classical_writer as w
from jyotishnet_api.main import app
from jyotishnet_engine import classical
from jyotishnet_engine.chart import build_chart
from jyotishnet_engine.timeutil import BirthData
from datetime import datetime

client = TestClient(app)
GANDHI = {"local_datetime": "1869-10-02T07:20:00", "latitude": 21.6167, "longitude": 69.8167,
          "utc_offset_hours": 4.654444}
REPLY = {"model": "m", "choices": [{"message": {"content": "## T\nText [bphs.24.1]."}, "finish_reason": "stop"}]}


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _used(topic=None):
    b = BirthData(datetime.fromisoformat(GANDHI["local_datetime"]), GANDHI["latitude"], GANDHI["longitude"],
                  utc_offset_hours=GANDHI["utc_offset_hours"])
    used = classical.for_reading(classical.match_all(build_chart(b)))
    return [u for u in used if topic in u["topics"]] if topic else used


def test_ask_sends_model_and_key(monkeypatch):
    monkeypatch.setenv("JYOTISHNET_LLM_MODEL", "some-model")
    monkeypatch.setenv("JYOTISHNET_LLM_KEY", "sk-test")
    sent = []

    def fake_open(req, timeout):
        sent.append(req)
        return _Resp(json.dumps(REPLY).encode())
    monkeypatch.setattr(w.urllib.request, "urlopen", fake_open)
    text, meta = w.ask("https://api.example.com/v1/", "sys", "user")
    assert text.startswith("## T") and meta["model"] == "m"
    req = sent[0]
    assert req.full_url == "https://api.example.com/v1/chat/completions"
    assert req.get_header("Authorization") == "Bearer sk-test"
    assert json.loads(req.data)["model"] == "some-model"


def test_no_key_no_header(monkeypatch):
    monkeypatch.delenv("JYOTISHNET_LLM_KEY", raising=False)
    monkeypatch.delenv("JYOTISHNET_LLM_MODEL", raising=False)
    sent = []
    monkeypatch.setattr(w.urllib.request, "urlopen", lambda req, timeout: sent.append(req) or _Resp(json.dumps(REPLY).encode()))
    w.ask("http://localhost:1/v1", "sys", "user")
    assert sent[0].get_header("Authorization") is None and "model" not in json.loads(sent[0].data)


def test_ask_again_for_reasoning_models(monkeypatch):
    bodies = []

    def fake_open(req, timeout):
        body = json.loads(req.data)
        bodies.append(body)
        if "max_tokens" in body:
            raise urllib.error.HTTPError(req.full_url, 400, "bad", {}, io.BytesIO(
                b'{"error": {"message": "Unsupported parameter: max_tokens; use max_completion_tokens"}}'))
        return _Resp(json.dumps(REPLY).encode())
    monkeypatch.setattr(w.urllib.request, "urlopen", fake_open)
    w.ask("https://api.example.com/v1", "sys", "user", max_tokens=1000)
    assert len(bodies) == 2
    assert bodies[1]["max_completion_tokens"] == 4000 and "temperature" not in bodies[1]


def test_other_refusals_are_not_retried(monkeypatch):
    calls = []

    def fake_open(req, timeout):
        calls.append(1)
        raise urllib.error.HTTPError(req.full_url, 401, "no", {}, io.BytesIO(b'{"error": "invalid api key"}'))
    monkeypatch.setattr(w.urllib.request, "urlopen", fake_open)
    with pytest.raises(w.LLMRefused) as e:
        w.ask("https://api.example.com/v1", "sys", "user")
    assert e.value.code == 401 and "invalid api key" in e.value.detail
    assert calls == [1]


def test_api_says_refused(monkeypatch):
    def refuse(*a, **k):
        raise w.LLMRefused(401, "invalid api key")
    monkeypatch.setattr(w, "ask", refuse)
    r = client.post("/v1/classical/reading", json={"birth": GANDHI, "topic": "career"})
    assert r.status_code == 502 and "refused" in r.json()["detail"] and "401" in r.json()["detail"]


def test_key_never_reaches_the_browser(monkeypatch):
    monkeypatch.setenv("JYOTISHNET_LLM_URL", "https://api.example.com/v1")
    monkeypatch.setenv("JYOTISHNET_LLM_MODEL", "some-model")
    monkeypatch.setenv("JYOTISHNET_LLM_KEY", "sk-secret-123")
    r = client.post("/v1/classical", json={"birth": GANDHI})
    assert "sk-secret-123" not in r.text
    assert r.json()["llm"] == {"endpoint": "https://api.example.com/v1", "host": "api.example.com",
                               "model": "some-model", "local": False}
    monkeypatch.setenv("JYOTISHNET_LLM_URL", "http://localhost:18889/v1")
    assert w.llm_public()["local"] is True
    monkeypatch.setenv("JYOTISHNET_LLM_URL", "http://192.168.1.5:8000/v1")
    assert w.llm_public()["local"] is True


def test_one_topic_prompt_lists_only_that_topic():
    used = _used("career")
    prompt = w.build_prompt(used, "career")
    headings = [line for line in prompt.splitlines() if line.startswith("## ")]
    assert headings == ["## Career direction"]
    assert sum(line.startswith("- bphs.") or line.startswith("- pd.") for line in prompt.splitlines()) == len(used)
    assert f"at most {max(120, min(900, 8 * len(used)))} words" in prompt


def test_chart_facts_name_no_yoga():
    prompt = w.build_prompt(_used())
    facts = prompt.split("Statements by topic")[0]
    assert "yoga" not in facts.lower()
    assert "Lord of the 11th in the 6th, 8th or 12th." in facts     # Daridra yoga's condition, without its name


def test_api_sends_the_topic(monkeypatch):
    seen = {}

    def fake_ask(endpoint, system, user, timeout=900, max_tokens=4096):
        seen["user"] = user
        card = user.split("\n- ")[1].split(" |")[0]
        return f"## Career direction\nThe texts indicate it [{card}].", {"seconds": 0.1}
    monkeypatch.setattr(w, "ask", fake_ask)
    d = client.post("/v1/classical/reading", json={"birth": GANDHI, "topic": "career"}).json()
    assert [x for x in seen["user"].splitlines() if x.startswith("## ")] == ["## Career direction"]
    assert d["check"]["sentences"] == 1


def test_checker_flags_a_yoga():
    used = [{"card": "bphs.24.1", "weight": 1.0}]
    c = w.check("This forms Gajakesari yoga [bphs.24.1].", used)
    assert any(p.startswith("names a yoga") for p in c["problems"])


# --- saved settings (the desktop app's Model dialog) -------------------------------------

from jyotishnet_engine import llm_store

H = {"X-JyotishNet": "1"}


@pytest.fixture
def saved(tmp_path, monkeypatch):
    for v in ("JYOTISHNET_LLM_URL", "JYOTISHNET_LLM_MODEL", "JYOTISHNET_LLM_KEY", "JYOTISHNET_LLM_TIMEOUT"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("JYOTISHNET_LLM_SETTINGS", str(tmp_path / "llm.json"))
    monkeypatch.setattr(llm_store, "_session_key", None)
    yield tmp_path
    llm_store._session_key = None


def test_saved_settings_used_and_key_never_returned(saved):
    r = client.put("/v1/llm/settings", headers=H, json={"url": "https://api.example.com/v1", "model": "m1",
                                                       "timeout": 120, "key_action": "set", "key": "sk-secret"})
    assert r.status_code == 200, r.text
    assert "sk-secret" not in r.text and r.json()["key"] == "session"
    st = w.llm_settings()
    assert (st["url"], st["model"], st["key"], st["timeout"]) == ("https://api.example.com/v1", "m1", "sk-secret", 120)
    assert "sk-secret" not in (saved / "llm.json").read_text()
    g = client.get("/v1/llm/settings").json()
    assert g["editable"] and g["url"] == "https://api.example.com/v1" and g["active"]["local"] is False
    assert "sk-secret" not in json.dumps(g)


def test_environment_wins_and_is_locked(saved, monkeypatch):
    client.put("/v1/llm/settings", headers=H, json={"url": "https://a.example/v1", "model": "m1"})
    monkeypatch.setenv("JYOTISHNET_LLM_MODEL", "env-model")
    assert w.llm_settings()["model"] == "env-model" and w.llm_settings()["url"] == "https://a.example/v1"
    assert client.get("/v1/llm/settings").json()["locked"] == ["model"]


def test_changing_the_address_clears_the_key(saved):
    client.put("/v1/llm/settings", headers=H, json={"url": "https://a.example/v1", "key_action": "set", "key": "k1"})
    assert w.llm_settings()["key"] == "k1"
    client.put("/v1/llm/settings", headers=H, json={"url": "https://a.example/v1", "model": "x"})
    assert w.llm_settings()["key"] == "k1"                     # same address: key kept
    r = client.put("/v1/llm/settings", headers=H, json={"url": "https://evil.example/v1"})
    assert r.json()["key"] == "none" and w.llm_settings()["key"] is None


def test_settings_need_the_header_and_a_settings_file(saved, monkeypatch):
    assert client.put("/v1/llm/settings", json={"url": "https://a.example/v1"}).status_code == 403
    assert client.delete("/v1/llm/settings").status_code == 403
    monkeypatch.delenv("JYOTISHNET_LLM_SETTINGS")
    assert client.put("/v1/llm/settings", headers=H, json={}).status_code == 409
    assert client.get("/v1/llm/settings").json()["editable"] is False


def test_bad_address_refused_and_reset(saved):
    assert client.put("/v1/llm/settings", headers=H, json={"url": "file:///etc/passwd"}).status_code == 422
    client.put("/v1/llm/settings", headers=H, json={"url": "https://a.example/v1", "key_action": "set", "key": "k"})
    r = client.delete("/v1/llm/settings", headers=H).json()
    assert r["url"] is None and r["key"] == "none" and w.llm_settings()["url"] == w.DEFAULT_LLM_URL


def test_remember_without_dpapi_stays_in_memory(saved, monkeypatch):
    monkeypatch.setattr(llm_store, "DPAPI", False)
    client.put("/v1/llm/settings", headers=H, json={"key_action": "set", "key": "k", "remember": True})
    assert llm_store.key_state() == "session" and not (saved / "llm.key").exists()


def test_connection_check(saved, monkeypatch):
    client.put("/v1/llm/settings", headers=H, json={"url": "https://a.example/v1", "model": "m2",
                                                   "key_action": "set", "key": "k"})
    seen = []

    def fake_open(req, timeout):
        seen.append(req)
        return _Resp(json.dumps({"data": [{"id": "m1"}, {"id": "m2"}]}).encode())
    monkeypatch.setattr(w.urllib.request, "urlopen", fake_open)
    r = client.post("/v1/llm/test", json={}).json()
    assert r["ok"] and r["models"] == ["m1", "m2"] and r["has_model"] is True
    assert seen[0].full_url == "https://a.example/v1/models" and seen[0].get_header("Authorization") == "Bearer k"

    def refuse(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "no", {}, io.BytesIO(b""))
    monkeypatch.setattr(w.urllib.request, "urlopen", refuse)
    r = client.post("/v1/llm/test", json={}).json()
    assert not r["ok"] and "refused the key" in r["error"]
