"""External AI with an OpenAI-compatible API: a paid service or a model on this machine.

Offers the same functions as `cli.py`. There is no agent here to bring its own tools: the only one
the model gets, and only in jobs that browse the web, is `open_page`.
"""

import base64
import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import web
from cli import WAITING, Failure, _paragraphs, one_line
from system import DATA, ROOT

CONFIG = DATA / "external-ai.json"
MAX_PAGES = 40  # each one is resent in later calls: this caps the cost
MAX_CORRECTIONS = 2
CALL_TIMEOUT_S = 600
OPEN_PAGE_TOOL = {
    "type": "function",
    "function": {
        "name": "open_page",
        "description": "Opens a public web page and returns its text with the links.",
        "parameters": {
            "type": "object",
            "required": ["url"],
            "properties": {
                "url": {"type": "string", "description": "Full address, including https://"},
                "part": {"type": "integer", "description": "To keep reading a long page: 2, 3…"},
            },
        },
    },
}


def load_config() -> dict[str, str]:
    try:
        data = json.loads(CONFIG.read_text("utf-8"))
        return {"base_url": data["base_url"], "model": data["model"], "api_key": data.get("api_key") or ""}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise Failure("No external AI is configured. Add one in Settings.") from exc


def check(_: str = "api") -> None:
    load_config()


# --- Web access, with the same functions as cli.py -------------------------------------


def limited_web(_: str, domains: Iterable[str]) -> web.Web:
    return web.Web(domains)


def open_web(_: str) -> web.Web:
    return web.Web(None)


def no_web(_: str) -> None:
    return None


# --- Calls -----------------------------------------------------------------------------


class Rejected(Failure):
    """The service rejects the content of the request (400 or 422)."""


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """A redirect would resend the key and the data to another address."""

    def redirect_request(self, *_: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirects)


def _reason(exc: urllib.error.HTTPError) -> str:
    body = exc.read(20_000).decode("utf-8", "replace")
    try:
        data = json.loads(body)
        data = data[0] if isinstance(data, list) else data
        error = data.get("error", data)
        body = error.get("message") or body if isinstance(error, dict) else error
    except (ValueError, AttributeError, IndexError):
        pass
    return one_line(body)[:400]


def _call(config: dict[str, str], body: dict) -> dict:
    """One model response. Waits and retries if the service is overloaded."""
    headers = {"Content-Type": "application/json", "User-Agent": web.USER_AGENT}
    if config["api_key"]:
        headers["Authorization"] = f"Bearer {config['api_key']}"
    request = urllib.request.Request(
        f"{config['base_url']}/chat/completions", json.dumps(body).encode(), headers
    )
    for attempt in range(4):
        try:
            with _OPENER.open(request, timeout=CALL_TIMEOUT_S) as response:
                data = json.loads(response.read())
            if isinstance(data, dict) and data.get("error"):  # some services answer 200 with an error
                raise Failure(f"The external AI returned an error: {one_line(data['error'])[:400]}")
            if not isinstance(data["choices"][0]["message"], dict):
                raise TypeError
            return data
        except urllib.error.HTTPError as exc:
            reason = _reason(exc)
            if config["api_key"]:
                reason = reason.replace(config["api_key"], "***")
            if exc.code in (400, 422):
                raise Rejected(f"The external AI rejected the request: {reason}") from exc
            if exc.code in (401, 403):
                raise Failure(f"The external AI does not accept the key or does not give access to the model: {reason}") from exc
            if exc.code == 404:
                raise Failure(f"The address or the model does not exist on the external AI: {reason}") from exc
            if (exc.code != 429 and exc.code < 500) or attempt == 3:
                raise Failure(f"The external AI answered with error {exc.code}: {reason}") from exc
            print(f"[wait] The external AI answered {exc.code}: pausing for {10 * (attempt + 1)} seconds")
            time.sleep(10 * (attempt + 1))
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise Failure("The address does not respond like an OpenAI-compatible API.") from exc
        except OSError as exc:
            raise Failure(f"Cannot connect to the external AI: {getattr(exc, 'reason', exc)}") from exc
    raise AssertionError


def test_connection() -> dict[str, Any]:
    """Check the key, the model and whether it can use tools, which searching requires."""
    config = load_config()
    tool = {
        "type": "function",
        "function": {
            "name": "confirm",
            "description": "Confirms that the connection works.",
            "parameters": {"type": "object", "properties": {}},
        },
    }
    messages = [{"role": "user", "content": "Call the `confirm` tool."}]
    body = {"model": config["model"], "messages": messages}
    print(f"[start] External AI, model {config['model']}")
    try:
        data = _call(config, body | {"tools": [tool]})
    except Rejected as exc:
        print(f"[warning] {exc}")
        _call(config, body)
        return {"model": config["model"], "tools": False}
    return {"model": config["model"], "tools": bool(data["choices"][0]["message"].get("tool_calls"))}


# --- Answer in the requested format ------------------------------------------------------

_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int, "number": (int, float)}


def _is(value: Any, type_: str) -> bool:
    if type_ == "null":
        return value is None
    return isinstance(value, _TYPES[type_]) and (type_ == "boolean" or not isinstance(value, bool))


def schema_errors(value: Any, schema: dict, path: str = "response") -> Iterator[str]:
    """What breaks the schema. Fills in missing nulls and drops extra fields."""
    types = schema.get("type", [])
    types = [types] if isinstance(types, str) else types
    if types and not any(_is(value, t) for t in types):
        yield f"{path} must be {' or '.join(types)}"
        return
    if "enum" in schema and value not in schema["enum"]:
        yield f"{path} must be one of {schema['enum']}"
    if isinstance(value, dict) and "properties" in schema:
        properties = schema["properties"]
        for extra in value.keys() - properties.keys():
            del value[extra]
        for key in schema.get("required", []):
            if key not in value:
                if "null" not in properties[key].get("type", []):
                    yield f"{path}.{key} is missing"
                    continue
                value[key] = None
        for key, content in value.items():
            yield from schema_errors(content, properties[key], f"{path}.{key}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            yield from schema_errors(item, schema["items"], f"{path}[{i}]")


def extract_json(text: str) -> Any:
    """The JSON object in the response, even with reasoning, comments or a code block around it."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("there is no JSON object")
    return json.loads(text[start : end + 1], strict=False)


def _text(message: dict) -> str:
    content = message.get("content") or ""
    if isinstance(content, list):
        content = "".join(p.get("text") or "" for p in content if isinstance(p, dict))
    return str(content)


def _use_tool(call: dict, browser: web.Web) -> str:
    try:
        function = call["function"]
        data = json.loads(function.get("arguments") or "{}")
        if function["name"] != "open_page" or not isinstance(data, dict):
            return "Error: that tool does not exist. You can only use open_page."
        url, part = str(data.get("url") or ""), int(data.get("part") or 1)
    except (KeyError, TypeError, ValueError):
        return "Error: the arguments are not valid."
    if browser.pages_opened >= MAX_PAGES:
        return "Error: the maximum number of pages has been reached. Answer now with what you have read."
    print(f"[open] {one_line(url)[:500]}")
    try:
        return browser.open(url, part, on_wait=lambda: print(WAITING))
    except web.Unavailable as exc:
        print(f"[warning] {exc}")
        return f"Error: {exc}"


def run(
    _: str,
    prompt: str,
    schema: Path,
    run_dir: Path,
    browser: web.Web | None,
    model: str = "",
    images: list[Path] | None = None,
) -> Any:
    """Same as `cli.run`: shows progress and returns the answer, or None if it is not valid."""
    config = load_config()
    model = model or config["model"]
    format_ = json.loads(schema.read_text("utf-8"))
    if browser:
        prompt += "\n" + (ROOT / "prompts" / "api-prompt.md").read_text("utf-8")
    prompt += (
        "\nYour final answer is only a JSON object, with no text around it, that complies with this schema:\n"
        f"<schema>\n{json.dumps(format_, ensure_ascii=False)}\n</schema>\n"
    )
    (run_dir / "prompt.md").write_text(prompt, "utf-8", newline="\n")
    print(f"[start] External AI, model {model}")

    content: Any = prompt
    if images:
        content = [{"type": "text", "text": prompt}]
        for image in images:
            data = base64.b64encode(image.read_bytes()).decode()
            content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}})
    body: dict[str, Any] = {"model": model, "messages": [{"role": "user", "content": content}]}
    with_format = {
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "response", "strict": True, "schema": format_},
        }
    }
    if browser:
        body["tools"] = [OPEN_PAGE_TOOL]
    else:
        body |= with_format

    spent = [0, 0]
    corrections = out_of_pages = 0
    warned = False
    with open(run_dir / "events.jsonl", "w", encoding="utf-8", newline="\n") as events:
        while True:
            try:
                data = _call(config, body)
            except Rejected:
                # Not every service supports strict format, nor every model, images.
                if body.pop("response_format", None):
                    with_format = {}
                    continue
                if isinstance(body["messages"][0]["content"], list):
                    print("[warning] The model does not support images: only the template text is used.")
                    body["messages"][0]["content"] = prompt
                    continue
                raise
            events.write(json.dumps(data, ensure_ascii=False) + "\n")
            usage = data.get("usage") or {}
            spent[0] += usage.get("prompt_tokens") or 0
            spent[1] += usage.get("completion_tokens") or 0
            message = data["choices"][0]["message"]
            # Returned whole: some models need to receive their own fields again.
            own = {k: v for k, v in message.items() if v is not None}
            body["messages"].append({"role": "assistant", "content": ""} | own)
            text = _text(message)

            if browser and (calls := message.get("tool_calls")):
                for line in _paragraphs(text):
                    print(line)
                exhausted = browser.pages_opened >= MAX_PAGES
                for call in calls:
                    answer = _use_tool(call, browser)
                    body["messages"].append(
                        {"role": "tool", "tool_call_id": call.get("id") or "", "content": answer}
                    )
                out_of_pages += exhausted
                if out_of_pages > 3:
                    raise Failure("The model did not finish after opening the maximum number of pages.")
                continue

            if data["choices"][0].get("finish_reason") == "length":
                raise Failure("The model reached its length limit before finishing. Try another model.")
            try:
                output = extract_json(text)
                problems = list(schema_errors(output, format_))
            except ValueError as exc:
                output, problems = None, [f"it is not valid JSON: {exc}"]
            if not problems or corrections == MAX_CORRECTIONS:
                break
            if browser and output is None and not warned:  # an intermediate message, not the answer
                warned = True
                for line in _paragraphs(text):
                    print(line)
                request = "Continue. If you lack information, use open_page; if you are done, answer only with the JSON."
            else:
                corrections += 1
                print("[warning] The response does not have the expected format; asking again")
                request = "Answer only with the complete JSON object of the schema. Problems: " + "; ".join(problems[:20])
                body |= with_format
            body["messages"].append({"role": "user", "content": request})

    print(f"[usage] {spent[0]} input tokens and {spent[1]} output tokens")
    if problems:
        print(f"[warning] {one_line('; '.join(problems[:5]))[:500]}")
        return None
    (run_dir / "output.json").write_text(json.dumps(output, ensure_ascii=False), "utf-8")
    return output
