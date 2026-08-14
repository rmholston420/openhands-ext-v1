"""config/cli.py — CLI wrapper for OpenHands-Ext v1.

Wraps the upstream openhands-sdk Agent, applies the openhands-ext-v1
hardening pipeline, and emits a JSONL event stream on stdout matching
the I/O contract the Hermes openhands skill expects.

Usage:
    openhands-ext --headless --json --override-with-envs \\
        --exit-without-confirmation -t "Your task here"

Or with task file:
    openhands-ext --headless --json --override-with-envs \\
        --exit-without-confirmation -f task.md
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Optional

from openhands.sdk.event.base import Event
from openhands.sdk.conversation import LocalConversation

from config.agent import build_agent

# Default retry/timeout policy (used by single-LLM fallback when build_agent() fails)
_NUM_RETRIES = 3
_RETRY_MIN_WAIT = 10
_RETRY_MAX_WAIT = 60


# ---------------------------------------------------------------------------
# Event → JSONL serialization
# ---------------------------------------------------------------------------

def _event_to_jsonl(evt: Event) -> Optional[str]:
    """Convert an SDK Event to a JSONL string for stdout.

    Returns None for events that should be silenced (e.g. raw token/streaming
    events that would flood the output).
    """
    kind = evt.__class__.__name__

    # Silence: raw token/streaming events (too verbose for JSONL stream)
    if kind in ("TokenEvent", "StreamingDeltaEvent"):
        return None

    # Silence: LLM completion logs (internal telemetry)
    if kind == "LLMCompletionLogEvent":
        return None

    # Silence: condenser requests (internal)
    if kind == "CondensationRequest":
        return None

    # Silence: pause/interrupt events (internal)
    if kind in ("PauseEvent", "InterruptEvent"):
        return None

    # Silence: hook execution events (internal)
    if kind == "HookExecutionEvent":
        return None

    try:
        dump = evt.model_dump()
    except Exception:
        # Fallback: try model_dump_json() and parse
        try:
            dump = json.loads(evt.model_dump_json())
        except Exception:
            dump = {"kind": kind, "_raw": str(evt)}

    # Tag with event class name
    dump["kind"] = kind
    # Add event ID for traceability
    if hasattr(evt, "id") and evt.id is not None:
        dump["event_id"] = str(evt.id)

    return json.dumps(dump)


# ---------------------------------------------------------------------------
# CLI argument parsing
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments per the Phase 1 contract."""
    parser = argparse.ArgumentParser(
        prog="openhands-ext",
        description="OpenHands-Ext v1: production-hardened OpenHands SDK wrapper",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="No interactive UI; auto-approve all actions.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_stream",
        help="Emit JSONL event stream to stdout.",
    )
    task_group = parser.add_mutually_exclusive_group(required=True)
    task_group.add_argument(
        "-t",
        "--task",
        type=str,
        help="Task prompt string.",
    )
    task_group.add_argument(
        "-f",
        "--task-file",
        type=str,
        help="Read task from file.",
    )
    parser.add_argument(
        "--override-with-envs",
        action="store_true",
        help="Read LLM_MODEL, LLM_BASE_URL, LLM_API_KEY from environment.",
    )
    parser.add_argument(
        "--exit-without-confirmation",
        action="store_true",
        help="Skip exit confirmation dialog.",
    )
    parser.add_argument(
        "--resume",
        nargs="?",
        const=True,
        default=None,
        metavar="ID",
        help="Resume a prior conversation by ID (accepts dashed UUID form).",
    )
    parser.add_argument(
        "--last",
        action="store_true",
        help="Resume most recent conversation.",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"openhands-ext CLI 1.0.0",
        help="Print version and exit.",
    )
    parser.add_argument(
        "--persistence-dir",
        type=str,
        default=None,
        help="Directory to persist conversation state.",
    )
    parser.add_argument(
        "--workspace",
        type=str,
        default=None,
        help="Working directory for the agent workspace.",
    )

    return parser.parse_args(argv)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    """Main CLI entry point.

    Returns 0 on success, 1 on error.
    """
    args = parse_args(argv)

    # --- Environment overrides ---
    if args.override_with_envs:
        llm_model = os.environ.get("LLM_MODEL")
        llm_base_url = os.environ.get("LLM_BASE_URL")
        llm_api_key = os.environ.get("LLM_API_KEY")
        if not llm_model or not llm_base_url:
            print(
                "ERROR: --override-with-envs requires LLM_MODEL and LLM_BASE_URL set",
                file=sys.stderr,
            )
            return 1
    else:
        llm_model = None
        llm_base_url = None
        llm_api_key = None

    # --- Task ---
    task = args.task
    if args.task_file:
        task_path = Path(args.task_file)
        if not task_path.exists():
            print(f"ERROR: Task file not found: {args.task_file}", file=sys.stderr)
            return 1
        task = task_path.read_text()

    # --- Build agent (with single-LLM fallback) ---
    agent = None
    build_error = None
    try:
        agent = build_agent()
    except Exception as e:
        build_error = e
        agent = None

    # If build_agent() failed and we have env-based LLM config, fall back
    # to a simple single-LLM agent (useful when the full router is unavailable).
    if agent is None and args.override_with_envs and llm_model and llm_base_url:
        try:
            from openhands.sdk import LLM, Agent
            llm = LLM(
                model=llm_model,
                base_url=llm_base_url,
                api_key=llm_api_key or "local",
                num_retries=_NUM_RETRIES,
                retry_min_wait=_RETRY_MIN_WAIT,
                retry_max_wait=_RETRY_MAX_WAIT,
            )
            agent = Agent(llm=llm)
            print("INFO: build_agent() failed, using single-LLM fallback agent", file=sys.stderr)
        except Exception as e2:
            print(f"ERROR: Single-LLM fallback failed: {e2}", file=sys.stderr)
            return 1

    if agent is None:
        print(
            f"ERROR: Failed to build agent: {build_error or 'no fallback available'}",
            file=sys.stderr,
        )
        return 1

    # --- Workspace ---
    workspace = args.workspace or str(Path.home() / "openhands-ext-workspace")

    # --- Create conversation ---
    event_callback = None
    if args.json_stream:
        events_collected: list[str] = []

        def event_callback(evt: Event) -> None:
            line = _event_to_jsonl(evt)
            if line is not None:
                events_collected.append(line)
                print(line, flush=True)

    conversation_kwargs: dict[str, Any] = dict(
        agent=agent,
        workspace=workspace,
    )
    if event_callback is not None:
        conversation_kwargs["callbacks"] = [event_callback]
    if args.persistence_dir:
        conversation_kwargs["persistence_dir"] = args.persistence_dir
    if args.headless:
        # Headless mode: reduce visualizer overhead
        from openhands.sdk.conversation.visualizer import ConversationVisualizerBase
        class NoOpVisualizer(ConversationVisualizerBase):
            """Visualizer that produces no output."""
            def update(self, *args, **kwargs) -> None:
                pass
            def close(self) -> None:
                pass
            def on_event(self, *args, **kwargs) -> None:
                pass
        conversation_kwargs["visualizer"] = NoOpVisualizer

    try:
        conversation = LocalConversation(**conversation_kwargs)
    except Exception as e:
        print(f"ERROR: Failed to create conversation: {e}", file=sys.stderr)
        return 1

    try:
        # --- Run agent ---
        conversation.send_message(task)
        conversation.run()
    except KeyboardInterrupt:
        # Handle Ctrl-C gracefully
        if args.json_stream and event_callback is not None:
            # Emit an interrupt event marker
            print(
                json.dumps({"kind": "InterruptEvent", "message": "User interrupted"}),
                flush=True,
            )
    except Exception as e:
        # Emit error as JSONL and continue to post-run output
        if args.json_stream and event_callback is not None:
            error_data = {
                "kind": "ConversationErrorEvent",
                "message": str(e),
                "conversation_id": str(conversation.id),
            }
            print(json.dumps(error_data), flush=True)
        # Print error to stderr for debugging
        print(f"ERROR: Conversation failed: {e}", file=sys.stderr)
    finally:
        conversation.close()

    # --- Post-run output ---
    if args.json_stream:
        conv_id = str(conversation.id).replace("-", "")
        dashed_id = str(conversation.id)
        print(f"Conversation ID: {conv_id}", flush=True)
        print(f"Hint: openhands-ext --resume {dashed_id}", flush=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
