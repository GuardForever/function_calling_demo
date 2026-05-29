import json
import os
import time
from typing import Any

import httpx
import requests
from openai import OpenAI


# Ollama OpenAI-compatible endpoint.
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1")
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY", "ollama")
MODEL_NAME = os.getenv("OLLAMA_MODEL_NAME", "qwen2.5:14b")

# Local tool server.
TOOL_SERVER_URL = os.getenv("TOOL_SERVER_URL", "http://127.0.0.1:8000")

# Reliability controls.
MAX_TOOL_ROUNDS = int(os.getenv("MAX_TOOL_ROUNDS", "3"))
MAX_HTTP_RETRIES = int(os.getenv("MAX_HTTP_RETRIES", "2"))
RETRY_BACKOFF_SECONDS = float(os.getenv("RETRY_BACKOFF_SECONDS", "0.8"))
MAX_MODEL_RETRIES = int(os.getenv("MAX_MODEL_RETRIES", "2"))

client = OpenAI(
    base_url=OLLAMA_BASE_URL,
    api_key=OLLAMA_API_KEY,
    http_client=httpx.Client(trust_env=False, timeout=60.0),
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": (
                "Get weather for a city and date. "
                "Use this tool for weather questions and do not fabricate results."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "City name, for example Shanghai",
                    },
                    "date": {
                        "type": "string",
                        "description": "Date in YYYY-MM-DD format",
                    },
                },
                "required": ["city", "date"],
            },
        },
    }
]

SYSTEM_RULES = """You are a tool-using assistant.
Follow these rules strictly:
1) For weather requests, call function get_weather first.
2) Never fabricate tool outputs.
3) date must be YYYY-MM-DD, and city must be non-empty.
4) If parameters are missing or invalid, ask user or correct and retry.
5) If tool returns an error, fix arguments and retry up to 2 times.
6) Always answer in Simplified Chinese.
"""


def call_local_tool(function_name: str, arguments: str) -> dict[str, Any]:
    try:
        args = json.loads(arguments or "{}")
    except json.JSONDecodeError as exc:
        return {
            "ok": False,
            "error_code": "INVALID_TOOL_ARGUMENTS_JSON",
            "message": str(exc),
            "raw_arguments": arguments,
        }

    if function_name != "get_weather":
        return {
            "ok": False,
            "error_code": "UNKNOWN_FUNCTION",
            "message": f"Unsupported function: {function_name}",
        }

    last_error = "unknown error"
    for attempt in range(MAX_HTTP_RETRIES + 1):
        try:
            resp = requests.post(
                f"{TOOL_SERVER_URL}/tools/get_weather",
                json=args,
                timeout=15,
            )
            if resp.status_code >= 400:
                return {
                    "ok": False,
                    "error_code": "TOOL_HTTP_ERROR",
                    "status_code": resp.status_code,
                    "message": resp.text[:1000],
                }
            data = resp.json()
            if isinstance(data, dict):
                return data
            return {"ok": False, "error_code": "INVALID_TOOL_RESPONSE", "message": str(data)}
        except requests.RequestException as exc:
            last_error = str(exc)
            if attempt < MAX_HTTP_RETRIES:
                time.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))

    return {
        "ok": False,
        "error_code": "TOOL_NETWORK_ERROR",
        "message": last_error,
    }


def create_completion_with_retry(**kwargs):
    last_error: Exception | None = None
    for attempt in range(MAX_MODEL_RETRIES + 1):
        try:
            return client.chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt < MAX_MODEL_RETRIES:
                time.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))
                continue
            raise
    raise RuntimeError(f"Model request failed: {last_error}")


def main() -> None:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_RULES},
        {"role": "user", "content": "Help me check weather in Shanghai on 2026-05-29."},
    ]

    for _ in range(MAX_TOOL_ROUNDS):
        first = create_completion_with_retry(
            model=MODEL_NAME,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=0.1,
        )

        msg = first.choices[0].message
        tool_calls = msg.tool_calls or []

        assistant_message: dict[str, Any] = {
            "role": "assistant",
            "content": msg.content or "",
        }
        if tool_calls:
            assistant_message["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": tc.type,
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in tool_calls
            ]
        messages.append(assistant_message)

        if not tool_calls:
            print(msg.content)
            return

        has_tool_error = False
        for tc in tool_calls:
            tool_result = call_local_tool(tc.function.name, tc.function.arguments)
            if not tool_result.get("ok", False):
                has_tool_error = True
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": tc.function.name,
                    "content": json.dumps(tool_result, ensure_ascii=False),
                }
            )

        if has_tool_error:
            messages.append(
                {
                    "role": "system",
                    "content": (
                        "The previous tool call failed. "
                        "Please correct tool arguments and retry. "
                        "Always respond in Simplified Chinese."
                    ),
                }
            )
            continue

        second = create_completion_with_retry(
            model=MODEL_NAME,
            messages=messages,
            temperature=0.1,
        )
        print(second.choices[0].message.content)
        return

    print("工具连续失败，已达到最大重试次数。")


if __name__ == "__main__":
    main()
