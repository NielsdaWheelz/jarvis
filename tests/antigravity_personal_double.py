"""Temporary ACP/stdio double for Jarvis acceptance. No account or provider."""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path


def output(payload):
    print(json.dumps({"jsonrpc": "2.0", **payload}), flush=True)


model, effort = "neon", "low"
relay = None
for line in sys.stdin:
    incoming = json.loads(line)
    identifier, method = incoming.get("id"), incoming["method"]
    params = incoming.get("params", {})
    if method == "initialize":
        result = {
            "protocolVersion": 1,
            "agentCapabilities": {
                "_meta": {"antigravity": {"systemPrompt": {"append": True}}},
                "sessionCapabilities": {"resume": {}},
            },
            "authMethods": [{"id": "oauth-personal"}],
        }
    elif method == "authenticate":
        assert params == {"methodId": "oauth-personal"}
        result = {}
    elif method in ("session/new", "session/resume", "session/set_config_option"):
        if method in ("session/new", "session/resume"):
            workspace = Path(params["cwd"])
            if (workspace / "hold-opening").exists():
                (workspace / "opening").touch()
                for _ in range(300):
                    if (workspace / "release-opening").exists():
                        break
                    time.sleep(0.01)
                else:
                    raise TimeoutError("the fixture did not release opening")
            (declaration,) = params["mcpServers"]
            env = {
                **os.environ,
                "PYTHONPATH": Path(__file__).with_suffix(".path").read_text(),
            }
            relay = subprocess.Popen(
                [declaration["command"], *declaration["args"]],
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
            )
            instructions = params["_meta"]["antigravity"]["systemPrompt"]["append"]
            turn_id = re.search(r"Jarvis request ID is ([0-9a-f-]+)", instructions)[1]
            if method == "session/resume":
                assert params["sessionId"] == "wire-native"
                output(
                    {
                        "method": "session/update",
                        "params": {
                            "sessionId": "wire-native",
                            "update": {
                                "sessionUpdate": "agent_message_chunk",
                                "content": {"type": "text", "text": "must never show"},
                            },
                        },
                    }
                )
        elif params["configId"] == "model":
            model = params["value"]
        else:
            effort = params["value"]
        result = {
            "sessionId": "wire-native",
            "_meta": {"antigravity": {"tier": "fixture"}},
            "configOptions": [
                {
                    "id": "model",
                    "category": "model",
                    "type": "select",
                    "currentValue": model,
                    "options": [{"value": "neon"}, {"value": "carbon"}],
                },
                {
                    "id": "effort",
                    "category": "thought_level",
                    "type": "select",
                    "currentValue": effort,
                    "options": [{"value": "low"}, {"value": "high"}],
                },
            ],
        }
    elif method == "session/prompt":
        assert relay is not None and model == "carbon" and effort == "high"
        prompt = params["prompt"][0]["text"]
        if prompt == "lose the connection":
            relay.stdin.close()
            relay.wait(timeout=3)
            sys.exit(0)
        if prompt == "ask first":
            output(
                {
                    "id": "native-approval",
                    "method": "session/request_permission",
                    "params": {
                        "sessionId": "wire-native",
                        "toolCall": {
                            "toolCallId": "tool1",
                            "title": "edit",
                            "locations": [{"path": "outline.md"}],
                        },
                        "options": [
                            {
                                "optionId": "yes",
                                "name": "allow once",
                                "kind": "allow_once",
                            },
                            {
                                "optionId": "no",
                                "name": "deny once",
                                "kind": "reject_once",
                            },
                            {
                                "optionId": "always",
                                "name": "allow always",
                                "kind": "allow_always",
                            },
                        ],
                    },
                }
            )
            decision = json.loads(sys.stdin.readline())
            assert decision["id"] == "native-approval"
            assert decision["result"] == {
                "outcome": {"outcome": "selected", "optionId": "no"}
            }
        finish = {
            "response": {
                "type": "answered",
                "text": "answer to " + prompt,
                "todo_result": None,
                "send_request": None,
                "present": None,
                "artifact_links": [],
            },
            "sources": [],
            "input_outcomes": [
                {
                    "input_id": turn_id,
                    "disposition": "complete",
                    "wait_reason": None,
                    "action_refs": [],
                }
            ],
        }
        for rid, name, options in [
            (1, "initialize", {"protocolVersion": "2025-11-25"}),
            (2, "tools/call", {"name": "jarvis_history", "arguments": {}}),
            (3, "tools/call", {"name": "finish", "arguments": finish}),
        ]:
            relay.stdin.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": rid,
                        "method": name,
                        "params": options,
                    }
                ).encode()
                + b"\n"
            )
            relay.stdin.flush()
            result = json.loads(relay.stdout.readline())["result"]
            if rid == 2:
                assert prompt in result["content"][0]["text"]
        receipt = result["content"][0]["text"]
        for part in (receipt[:7], receipt[7:]):
            output(
                {
                    "method": "session/update",
                    "params": {
                        "sessionId": "wire-native",
                        "update": {
                            "sessionUpdate": "agent_message_chunk",
                            "content": {"type": "text", "text": part},
                        },
                    },
                }
            )
        relay.stdin.close()
        relay.wait(timeout=3)
        result = {"stopReason": "end_turn"}
    else:
        raise ValueError(method)
    output({"id": identifier, "result": result})
