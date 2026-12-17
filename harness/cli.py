"""Run one issue unattended and write its patch, JSONL trace, and metrics."""

import argparse
import json
import signal
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from .base_agent import MiniAgent, OllamaModelClient, SessionStore, WorkspaceContext, now
from .repo_map import build_repo_map, render_for_prompt as render_map
from .retrieval import index_repo, render_for_prompt as render_snippets, retrieve


class TaskTimeoutError(RuntimeError):
    pass


class TrackedModelClient:
    def __init__(self, client, emit):
        self.client = client
        self.emit = emit
        self.calls = []

    @staticmethod
    def _estimate_tokens(text):
        return (len(str(text)) + 3) // 4

    def complete(self, prompt, max_new_tokens):
        started = time.perf_counter()
        response = None
        error = None
        try:
            response = self.client.complete(prompt, max_new_tokens)
            return response
        except Exception as exc:
            error = str(exc)
            raise
        finally:
            wall_seconds = time.perf_counter() - started
            usage = getattr(self.client, "last_usage", None)
            if usage is None:
                prompt_tokens = self._estimate_tokens(prompt)
                completion_tokens = self._estimate_tokens(response or "")
                token_source = "estimated"
            else:
                prompt_tokens = int(usage.get("prompt_tokens", 0))
                completion_tokens = int(usage.get("completion_tokens", 0))
                token_source = "model"
            call = {
                "step": len(self.calls) + 1,
                "layer": "edit",
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "api_calls": 1,
                "wall_seconds": wall_seconds,
                "token_source": token_source,
                "error": error,
            }
            self.calls.append(call)
            self.emit(
                "model_call",
                prompt=str(prompt),
                raw_output=response,
                **call,
            )

    def summary(self):
        return {
            "prompt_tokens": sum(call["prompt_tokens"] for call in self.calls),
            "completion_tokens": sum(call["completion_tokens"] for call in self.calls),
            "total_tokens": sum(call["prompt_tokens"] + call["completion_tokens"] for call in self.calls),
            "api_calls": len(self.calls),
            "failed_api_calls": sum(call["error"] is not None for call in self.calls),
            "model_wall_seconds": sum(call["wall_seconds"] for call in self.calls),
            "cost_usd": 0.0,
            "calls": self.calls,
        }


@contextmanager
def _time_limit(seconds):
    if not seconds or seconds <= 0 or not hasattr(signal, "setitimer"):
        yield
        return
    try:
        previous_handler = signal.getsignal(signal.SIGALRM)

        def raise_timeout(signum, frame):
            raise TaskTimeoutError(f"Task exceeded the {seconds}-second timeout.")

        signal.signal(signal.SIGALRM, raise_timeout)
        signal.setitimer(signal.ITIMER_REAL, float(seconds))
    except ValueError:
        yield
        return
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)


def _run_git(root, args, allowed_returncodes=(0,)):
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode not in allowed_returncodes:
        raise RuntimeError(result.stderr.strip() or f"git command failed: {' '.join(args)}")
    return result.stdout


def _untracked_files(root):
    output = _run_git(root, ["ls-files", "--others", "--exclude-standard", "-z"])
    return {item for item in output.split("\0") if item and not item.startswith(".mini-coding-agent/")}


def collect_patch(root, initially_untracked):
    patch = _run_git(root, ["diff", "--no-ext-diff", "--binary", "--no-color", "--"])
    new_files = sorted(_untracked_files(root) - initially_untracked)
    for relative_path in new_files:
        if relative_path.endswith(".bak"):
            continue
        patch += _run_git(
            root,
            ["diff", "--no-index", "--no-ext-diff", "--binary", "--no-color", "--", "/dev/null", relative_path],
            allowed_returncodes=(0, 1),
        )
    return patch


def build_arg_parser():
    parser = argparse.ArgumentParser(
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        description="Run the mini coding agent on one issue without interactive input.",
    )
    parser.add_argument("--task", required=True, help="Path to a UTF-8 issue text file.")
    parser.add_argument("--cwd", required=True, help="Target repository directory.")
    parser.add_argument("--config", default="configs/default.json", help="Run configuration JSON.")
    parser.add_argument("--output", default="results/patch.diff", help="Patch output path.")
    parser.add_argument("--model", help="Override the configured Ollama model.")
    parser.add_argument("--host", help="Override the configured Ollama host.")
    parser.add_argument("--approval", choices=("auto", "never"), default="auto", help="Risky tool approval policy.")
    parser.add_argument("--max-steps", type=int, help="Override the tool-step budget.")
    parser.add_argument("--max-new-tokens", type=int, default=512, help="Maximum generated tokens per model call.")
    parser.add_argument("--ollama-timeout", type=float, default=300, help="Timeout for each Ollama request.")
    parser.add_argument("--timeout", type=float, help="Whole-task timeout in seconds; zero disables it.")
    parser.add_argument("--no-map", action="store_true", help="Disable repository-map prompt injection.")
    parser.add_argument("--no-retrieval", action="store_true", help="Disable BM25 snippet prompt injection.")
    return parser


def run_task(args, model_client=None):
    output_path = Path(args.output).expanduser().resolve()
    log_path = output_path.with_suffix(".log")
    metrics_path = output_path.with_suffix(".json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("", encoding="utf-8")
    log_path.write_text("", encoding="utf-8")

    run_id = uuid.uuid4().hex
    started_at = now()
    started = time.perf_counter()
    status = "running"
    error = None
    final_response = None
    config = {}
    layers = {}
    tracked = None
    agent = None
    session_path = None

    def emit(event_type, **fields):
        event = {"event": event_type, "created_at": now(), **fields}
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")

    emit("run_started", run_id=run_id, task=str(args.task), cwd=str(args.cwd), output=str(output_path))

    try:
        config_path = Path(args.config).expanduser().resolve()
        config = json.loads(config_path.read_text(encoding="utf-8"))
        issue_path = Path(args.task).expanduser().resolve()
        issue_text = issue_path.read_text(encoding="utf-8")
        if not issue_text.strip():
            raise ValueError(f"Issue file is empty: {issue_path}")
        cwd = Path(args.cwd).expanduser().resolve()
        if not cwd.is_dir():
            raise ValueError(f"Target repository is not a directory: {cwd}")

        layers = dict(config.get("layers", {}))
        if args.no_map:
            layers["map"] = False
        if args.no_retrieval:
            layers["retrieval"] = False
        budgets = config.get("budgets", {})
        decoding = config.get("decoding", {})

        workspace = WorkspaceContext.build(str(cwd))
        store = SessionStore(Path(workspace.repo_root) / ".mini-coding-agent" / "sessions")
        if model_client is None:
            model_client = OllamaModelClient(
                model=args.model or config.get("model", "qwen3:8b"),
                host=args.host or config.get("host", "http://127.0.0.1:11434"),
                temperature=float(decoding.get("temperature", 0.2)),
                top_p=float(decoding.get("top_p", 0.9)),
                timeout=float(args.ollama_timeout),
                num_ctx=int(decoding.get("num_ctx", 16384)),
            )
        tracked = TrackedModelClient(model_client, emit)
        agent = MiniAgent(
            model_client=tracked,
            workspace=workspace,
            session_store=store,
            approval_policy=args.approval,
            max_steps=args.max_steps if args.max_steps is not None else int(budgets.get("max_steps", 8)),
            max_new_tokens=int(args.max_new_tokens),
        )
        run_id = agent.session["id"]
        session_path = str(agent.session_path)
        initially_untracked = _untracked_files(workspace.repo_root)

        contexts = []
        if layers.get("map", False):
            try:
                map_text = build_repo_map(
                    workspace.repo_root,
                    token_budget=int(budgets.get("map_tokens", 800)),
                    issue_text=issue_text,
                )
                context = render_map(map_text)
                contexts.append(context)
                emit("map_built", characters=len(map_text), content=map_text)
            except Exception as exc:
                emit("map_error", error=str(exc))
        if layers.get("retrieval", False):
            try:
                index = index_repo(workspace.repo_root)
                snippets = retrieve(issue_text, index, top_k=int(budgets.get("retrieval_top_k", 8)))
                context = render_snippets(snippets, token_budget=int(budgets.get("retrieval_tokens", 2000)))
                contexts.append(context)
                emit(
                    "retrieval_built",
                    indexed_documents=len(index),
                    snippets=snippets,
                )
            except Exception as exc:
                emit("retrieval_error", error=str(exc))
        if contexts:
            agent.prefix = "\n\n".join([agent.prefix, *contexts])

        emit("agent_started", run_id=run_id, session_path=session_path, layers=layers)
        timeout = args.timeout if args.timeout is not None else float(budgets.get("task_timeout_seconds", 1800))
        with _time_limit(timeout):
            final_response = agent.ask(issue_text)

        patch = collect_patch(workspace.repo_root, initially_untracked)
        output_path.write_text(patch, encoding="utf-8")
        status = "completed" if patch.strip() else "empty_patch"
        if status == "empty_patch":
            emit("empty_patch", message="Agent finished without producing a workspace diff.")
    except TaskTimeoutError as exc:
        status = "timeout"
        error = str(exc)
        emit("run_error", status=status, error=error)
    except RuntimeError as exc:
        status = "model_error"
        error = str(exc)
        emit("run_error", status=status, error=error)
    except Exception as exc:
        status = "error"
        error = f"{type(exc).__name__}: {exc}"
        emit("run_error", status=status, error=error)

    if agent is not None:
        for sequence, item in enumerate(agent.session["history"]):
            emit("session_event", sequence=sequence, item=item)

    wall_seconds = time.perf_counter() - started
    metrics = tracked.summary() if tracked is not None else {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "api_calls": 0,
        "failed_api_calls": 0,
        "model_wall_seconds": 0.0,
        "cost_usd": 0.0,
        "calls": [],
    }
    result = {
        "run_id": run_id,
        "status": status,
        "error": error,
        "task": str(Path(args.task).expanduser()),
        "cwd": str(Path(args.cwd).expanduser()),
        "model": args.model or config.get("model", "qwen3:8b"),
        "layers": layers,
        "started_at": started_at,
        "finished_at": now(),
        "wall_seconds": wall_seconds,
        "patch_path": str(output_path),
        "log_path": str(log_path),
        "session_path": session_path,
        "final_response": final_response,
        "metrics": metrics,
    }
    metrics_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    emit("run_finished", status=status, wall_seconds=wall_seconds, error=error)
    return result


def main(argv=None):
    args = build_arg_parser().parse_args(argv)
    try:
        result = run_task(args)
    except Exception as exc:
        print(f"Could not initialize run outputs: {exc}", file=sys.stderr)
        return 0
    print(
        json.dumps(
            {
                "run_id": result["run_id"],
                "status": result["status"],
                "patch": result["patch_path"],
                "log": result["log_path"],
                "metrics": str(Path(result["patch_path"]).with_suffix(".json")),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
