"""Codex user-prompt event. Never log the prompt or contact a network endpoint."""

import json
import sys


def main():
    try:
        from search import context

        event = json.loads(sys.stdin.buffer.read(1024 * 1024).decode("utf-8-sig"))
        if event.get("hook_event_name", "UserPromptSubmit") != "UserPromptSubmit":
            return
        ctx = context(event.get("prompt", ""))
        if ctx:
            print(
                json.dumps(
                    {
                        "hookSpecificOutput": {
                            "hookEventName": "UserPromptSubmit",
                            "additionalContext": ctx,
                        }
                    }
                )
            )
    except Exception:
        return


if __name__ == "__main__":
    main()
