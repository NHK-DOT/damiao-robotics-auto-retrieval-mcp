"""Inspect official app-server state without creating a thread or calling a model."""

import json, os, shutil, subprocess
from pathlib import Path
from threading import Timer


def inspect():
    exe = shutil.which("codex.cmd") or shutil.which("codex")
    p = subprocess.Popen(
        [exe, "app-server", "--stdio"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
    )

    def request(i, method, params):
        req = {"method": method, "params": params, "jsonrpc": "2.0"}
        if i is not None:
            req["id"] = i
        print(json.dumps(req), file=p.stdin, flush=True)
        if i is None:
            return
        for line in p.stdout:
            msg = json.loads(line)
            if msg.get("id") == i:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg["result"]
        raise RuntimeError("Codex app-server closed")

    timeout = Timer(35, p.kill)
    timeout.start()
    try:
        request(
            1,
            "initialize",
            {
                "clientInfo": {"name": "robotics_kb_check", "version": "1.0.0"},
                "capabilities": {"experimentalApi": True},
            },
        )
        request(None, "initialized", {})
        data = request(2, "hooks/list", {"cwds": [os.getcwd()]})["data"]
        for entry in data:
            print("configuration", entry["errors"], entry["warnings"])
            for h in entry["hooks"]:
                if "hook.py" in h.get("command", "") and any(
                    k in h.get("command", "").lower()
                    for k in (
                        "roboticskb",
                        "robotics-kb",
                        "robotics_kb",
                        "damiao-robotics-auto-retrieval-mcp",
                    )
                ):
                    print("hook", h["eventName"], h["enabled"], h["trustStatus"], h["sourcePath"])
        result = request(3, "mcpServerStatus/list", {})
        print(
            "servers",
            [
                (s["name"], list(s.get("tools", {})))
                for s in result["data"]
                if s["name"] == "robotics_kb"
            ],
        )
    finally:
        timeout.cancel()
        p.stdin.close()
        try:
            p.wait(timeout=4)
        except subprocess.TimeoutExpired:
            p.kill()


if __name__ == "__main__":
    inspect()
