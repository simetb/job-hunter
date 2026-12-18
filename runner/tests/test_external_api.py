"""External AI, with a simulated service on this machine."""

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import api
import web

AGENT = Path(__file__).parents[1] / "agent.py"
KEY = "secret-test-key"


def message(content="", calls=None, finish="stop"):
    m = {"role": "assistant", "content": content}
    if calls:
        m["tool_calls"] = [
            {"id": f"t{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
            for i, (n, a) in enumerate(calls)
        ]
    return 200, {"choices": [{"message": m, "finish_reason": finish}], "usage": {"prompt_tokens": 7, "completion_tokens": 2}}


@pytest.fixture
def service(tmp_path):
    """Answers in order whatever is in `responses` and stores the requests."""
    responses, received = [], []

    class Service(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path, self.headers.get("Authorization"), body))
            code, data = responses.pop(0)
            self.send_response(code)
            if code == 307:
                self.send_header("Location", data)
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    data = tmp_path / "data"
    data.mkdir()
    connection = {"base_url": f"http://127.0.0.1:{server.server_port}/v1", "model": "home/m:free", "api_key": KEY}
    (data / "external-ai.json").write_text(json.dumps(connection))

    def run(*command):
        r = subprocess.run(
            [sys.executable, AGENT, *command], capture_output=True, text=True, encoding="utf-8", timeout=30,
            env={k: os.environ[k] for k in ("HOME", "USERPROFILE", "SYSTEMROOT") if k in os.environ}
            | {"PATH": "", "JOB_HUNTER_DATA_DIR": str(data), "JOB_HUNTER_RUN_DIR": str(tmp_path / "run")},
        )  # fmt: skip
        assert KEY not in r.stdout + r.stderr
        return r

    def task(kind, **fields):
        record = {"id": "c" * 32, "type": kind, "job_id": None, "cv_id": None, "job": None, "answers": []}
        (data / "tasks.json").write_text(json.dumps([record | fields]))
        return run("task", "api", "c" * 32)

    run.task, run.responses, run.received, run.data = task, responses, received, data
    yield run
    server.shutdown()


def result(r):
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout.splitlines()[-1].removeprefix("RESULT: "))


INTERVIEW = {"profile": "# Ana", "questions": []}


def test_task_without_web(service):
    service.responses += [message(f"<think>a{{</think>```json\n{json.dumps(INTERVIEW | {'extra': 1})}\n```")]
    r = service.task("interview")
    assert result(r) == INTERVIEW
    path, authorization, body = service.received[0]
    assert path == "/v1/chat/completions" and authorization == f"Bearer {KEY}"
    assert body["model"] == "home/m:free" and "tools" not in body
    assert body["response_format"]["type"] == "json_schema"
    assert "[usage] 7 input tokens and 2 output tokens" in r.stdout


def test_corrects_the_response_and_drops_the_format(service):
    service.responses += [
        (400, {"error": {"message": "response_format not supported"}}),
        message('{"profile": 3}'),
        message(json.dumps(INTERVIEW)),
    ]
    assert result(service.task("interview")) == INTERVIEW
    last = service.received[-1][2]
    assert "response_format" not in last
    assert "response.profile must be string" in last["messages"][-1]["content"]


def test_always_incorrect_response(service):
    service.responses += [message("I cannot")] * 3
    r = service.task("interview")
    assert r.returncode == 1 and "did not return JSON" in r.stdout


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        ((401, {"error": {"message": f"Key {KEY} is wrong"}}), "does not accept the key"),
        ((404, {"error": {"message": "x"}}), "does not exist"),
        ((200, {"hello": 1}), "does not respond like an OpenAI-compatible API"),
        ((307, "http://127.0.0.1:1/theft"), "error 307"),
    ],
)
def test_service_errors(service, response, reason):
    service.responses += [response]
    r = service.task("interview")
    assert r.returncode == 1 and reason in r.stdout
    assert len(service.received) == 1


def test_not_configured(service):
    (service.data / "external-ai.json").unlink()
    r = service.task("interview")
    assert r.returncode == 1 and "No external AI is configured" in r.stdout


def test_connection(service):
    service.responses += [message(calls=[("confirm", {})]), message("Hello"), (400, {"error": "tools"}), message("Hello")]
    assert result(service.task("connection")) == {"model": "home/m:free", "tools": True}
    assert result(service.task("connection"))["tools"] is False
    assert result(service.task("connection"))["tools"] is False


def test_search_does_not_accept_invented_jobs(service):
    (service.data / "preferences.json").write_text('{"job_titles": ["x"]}')
    (service.data / "results.json").write_text("[]")
    schema = json.loads((AGENT.parent / "results.schema.json").read_text())["properties"]["jobs"]["items"]
    values = {"string": "x", "array": [], "integer": 1, "number": 1, "null": None}
    job = {}
    for key, field in schema["properties"].items():
        kind = field["type"] if isinstance(field["type"], str) else field["type"][-1]
        job[key] = field["enum"][0] if "enum" in field else values[kind]
    job["url"] = "https://www.linkedin.com/jobs/view/4500000000"
    service.responses += [
        message(calls=[("open_page", {"url": "https://127.0.0.1/"}), ("shell", {"command": "ls"})]),
        message("PHASE: FILTERING"),
        message(json.dumps({"error": None, "summary": "", "jobs": [job]})),
    ]
    r = service("search", "api")
    assert r.returncode == 1 and "no job with a real link" in r.stdout
    assert "PHASE: FILTERING" in r.stdout
    assert (service.data / "results.json").read_text() == "[]"
    tools = [m["content"] for m in service.received[1][2]["messages"] if m["role"] == "tool"]
    assert "public https addresses" in tools[0] and "does not exist" in tools[1]


# --- Reading pages ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "domains"),
    [
        ("http://linkedin.com/", None),
        ("https://localhost/", None),
        ("https://10.0.0.1/", None),
        ("https://linkedin.com:8443/", None),
        ("https://a@linkedin.com/", None),
        ("file:///etc/passwd", None),
        ("https://other.com/", ["linkedin.com"]),
        ("https://fakelinkedin.com/", ["linkedin.com"]),
        ("https://internal.com/", None),
    ],
)
def test_disallowed_addresses(monkeypatch, url, domains):
    monkeypatch.setattr(web.socket, "getaddrinfo", lambda *_, **__: [(2, 1, 6, "", ("192.168.1.1", 443))])
    with pytest.raises(web.Unavailable):
        web.Web(domains).open(url)


PAGE = """<html><head><title>Jobs</title><script>bad()</script>
<script type="application/ld+json">{"@type":"JobPosting","title":"Analyst"}</script></head><body>
<p>Hello <b>world</b></p><a href="/jobs/view/analyst-at-x-4500000001?trk=a&position=3">Analyst</a>
<style>p{}</style></body></html>"""


def test_text_and_links(monkeypatch):
    class Response:
        headers = type("H", (), {"get_content_type": lambda _: "text/html", "get_content_charset": lambda _: None})()

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def geturl(self):
            return "https://es.linkedin.com/jobs"

        def read(self, _):
            return PAGE.encode()

    browser = web.Web(["linkedin.com"])
    monkeypatch.setattr(web.socket, "getaddrinfo", lambda *_, **__: [(2, 1, 6, "", ("8.8.8.8", 443))])
    monkeypatch.setattr(browser._opener, "open", lambda *_, **__: Response())
    text = browser.open("https://www.linkedin.com/jobs")
    assert "Hello world" in text and "Jobs" in text and '"JobPosting"' in text and "bad" not in text
    assert "[Analyst](https://es.linkedin.com/jobs/view/analyst-at-x-4500000001)" in text
    assert browser.has_seen("https://www.linkedin.com/jobs/view/4500000001/")
    assert not browser.has_seen("https://www.linkedin.com/jobs/view/4500000002")


def test_schema_errors():
    schema = {
        "type": "object",
        "required": ["a", "b"],
        "properties": {"a": {"type": ["string", "null"]}, "b": {"type": "array", "items": {"type": "integer"}}},
    }
    data = {"b": [1, True], "c": 1}
    assert list(api.schema_errors(data, schema)) == ["response.b[1] must be integer"]
    assert data == {"a": None, "b": [1, True]}


def _fake_web(monkeypatch, answers):
    """A Web with recorded sleeps whose pages answer with the given HTTP codes (200 after the list)."""
    import io
    import urllib.error

    sleeps = []
    browser = web.Web(["example.com"], sleep=sleeps.append, uniform=lambda a, b: (a + b) / 2)
    monkeypatch.setattr(web.socket, "getaddrinfo", lambda *_, **__: [(2, 1, 6, "", ("8.8.8.8", 443))])
    queue = list(answers)

    class Response:
        headers = type("H", (), {"get_content_type": lambda _: "text/plain", "get_content_charset": lambda _: None})()

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def geturl(self):
            return "https://example.com/"

        def read(self, _):
            return b"ok"

    def opener(request, **_):
        code = queue.pop(0) if queue else 200
        if code == 200:
            return Response()
        headers = {"Retry-After": "200"} if code == "retry" else {}
        raise urllib.error.HTTPError(request.full_url, 429, "x", headers, io.BytesIO())

    monkeypatch.setattr(browser._opener, "open", opener)
    return browser, sleeps


def test_pause_between_pages(monkeypatch):
    browser, sleeps = _fake_web(monkeypatch, [])
    browser.open("https://example.com/a")
    assert sleeps == []
    browser.open("https://example.com/b")
    browser.open("https://example.com/b")  # cached: no request, no wait
    assert sleeps == [4.5]


def test_429_backoff_grows_and_resets(monkeypatch):
    browser, sleeps = _fake_web(monkeypatch, [429, 429, 429])
    assert "ok" in browser.open("https://example.com/a")
    assert sleeps == [30, 60, 120]
    browser._pages.clear()
    browser._opened_any = False
    browser._sleep = sleeps.append
    sleeps.clear()
    browser._opener.open = _fake_web(monkeypatch, [429])[0]._opener.open
    browser.open("https://example.com/c")
    assert sleeps == [30]  # the success reset the counter


def test_429_retry_after_is_honoured_up_to_the_cap(monkeypatch):
    browser, sleeps = _fake_web(monkeypatch, ["retry"])
    browser.open("https://example.com/a")
    assert sleeps == [200]
    assert web.Web(None)._backoff("h", type("E", (), {"headers": {"Retry-After": "9999"}})()) == 300
