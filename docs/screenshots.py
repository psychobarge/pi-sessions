"""Regenerate the README screenshots from fake sessions: python docs/screenshots.py"""

import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

DOCS = Path(__file__).resolve().parent
tmp = Path(tempfile.mkdtemp())
os.environ["HOME"] = str(tmp)  # isolate settings, aliases and cache before importing the app
root = tmp / "sessions"
os.environ["PI_SESSIONS_ROOT"] = str(root)
os.environ["PI_SESSIONS_REFRESH_SECONDS"] = "0"

U = lambda i, p, t, ts: {
    "type": "message",
    "id": i,
    "parentId": p,
    "timestamp": ts,
    "message": {"role": "user", "content": [{"type": "text", "text": t}]},
}


QWEN, GEMMA = "unsloth/Qwen3.8-27B-GGUF", "unsloth/gemma-4-26B-A4B-GGUF"


def A(i, p, blocks, ts, n, model):
    usage = {
        "input": n,
        "output": n // 8,
        "cacheRead": n * 3,
        "cacheWrite": 0,
        "totalTokens": n * 4,
        "cost": {"total": 0},  # local inference
    }
    return {
        "type": "message",
        "id": i,
        "parentId": p,
        "timestamp": ts,
        "message": {
            "role": "assistant",
            "content": blocks,
            "provider": "llama.cpp",
            "model": model,
            "usage": usage,
        },
    }


T = lambda t: {"type": "text", "text": t}
C = lambda name, **a: {"type": "toolCall", "name": name, "arguments": a}


def session(cwd, day, sid, turns, age=0, model=QWEN):
    Path(cwd).mkdir(parents=True, exist_ok=True)  # so Details shows no "does not exist"
    proj = root / ("--" + cwd.strip("/").replace("/", "-") + "--")
    proj.mkdir(parents=True, exist_ok=True)
    ts = f"2026-11-{day:02d}T09:{sid:02d}:00.000Z"
    objs = [
        {"type": "session", "version": 3, "id": f"0000000{sid}-demo", "timestamp": ts, "cwd": cwd}
    ]
    parent = None
    for k, (q, blocks, n) in enumerate(turns):
        objs += [U(f"u{k}", parent, q, ts), A(f"a{k}", f"u{k}", blocks, ts, n, model)]
        parent = f"a{k}"
    f = proj / f"{ts.replace(':', '-').replace('.', '-')}_{sid}.jsonl"
    f.write_text("\n".join(map(json.dumps, objs)) + "\n")
    t = time.time() - age
    os.utime(f, (t, t))


home = str(tmp / "code")
session(
    f"{home}/llama-server",
    18,
    1,
    [
        (
            "Prompt processing crawls at 32k context on my 3090, why?",
            [
                C("bash", command="nvidia-smi --query-gpu=memory.used,memory.total --format=csv"),
                C("read", path="run-qwen.sh"),
                C("bash", command="llama-bench -m Qwen3.8-27B-UD-Q4_K_XL.gguf -p 4096 -n 128"),
                T(
                    "Only **40 of 65 layers** are offloaded and flash attention is off, so the KV cache spills to RAM.\n\n"
                    "```bash\nllama-server -m Qwen3.8-27B-UD-Q4_K_XL.gguf -ngl 99 -fa on \\\n"
                    "  --ctx-size 32768 --cache-type-k q8_0 --cache-type-v q8_0\n```\n\n"
                    "Fits in 23.1 GB. Prompt processing: **380 → 2,140 t/s**."
                ),
            ],
            12000,
        ),
        (
            "Nice. Can we speed up generation with a draft model?",
            [
                C("edit", path="run-qwen.sh"),
                C("bash", command="./bench.sh --runs 5"),
                T(
                    "Added `-md Qwen3.8-0.6B-Q8_0.gguf --draft-max 16`: generation **34 → 57 t/s**, "
                    "acceptance rate 71% on the coding prompts."
                ),
            ],
            18000,
        ),
    ],
    age=30,
)
session(
    f"{home}/llama-server",
    16,
    2,
    [
        (
            "Write a systemd unit that restarts llama-server on crash",
            [
                C("write", path="llama-server.service"),
                T("Added `Restart=on-failure` and a health check."),
            ],
            9000,
        )
    ],
    age=2 * 86400,
)
session(
    f"{home}/obsidian-rag",
    17,
    3,
    [
        (
            "Embed my vault with nomic-embed and store it in sqlite-vec",
            [C("write", path="ingest.py"), T("4,812 notes chunked and embedded, 100% offline.")],
            15000,
        )
    ],
    age=86400,
    model=GEMMA,
)
session(
    f"{home}/dotfiles",
    12,
    4,
    [
        (
            "Add a zsh alias to swap models with llama-swap",
            [
                C("edit", path="zsh/aliases.zsh"),
                T("`lsw qwen` and `lsw gemma` hot-swap the model."),
            ],
            4000,
        )
    ],
    age=6 * 86400,
    model=GEMMA,
)
session(
    f"{home}/quant-bench",
    9,
    5,
    [
        (
            "Compare Q4_K_M, UD-Q4_K_XL and Q6_K on perplexity and t/s",
            [
                C("bash", command="llama-perplexity -m gemma-4-26B-A4B-Q6_K.gguf -f wiki.test.raw"),
                T("UD-Q4_K_XL is within 0.3% PPL of Q6_K at 1.6x the speed."),
            ],
            30000,
        )
    ],
    age=9 * 86400,
    model=GEMMA,
)
session(
    f"{home}/quant-bench",
    8,
    6,
    [("Download the unsloth GGUFs with huggingface-cli", [T("3 quants downloaded.")], 3000)],
    age=10 * 86400,
)

sys.path.insert(0, str(DOCS.parent))
from pi_sessions.ui.app import PiSessionsApp  # noqa: E402 — after the sys.path insert


async def shoot(size, name):
    app = PiSessionsApp()
    async with app.run_test(size=size) as pilot:
        await pilot.pause(1.5)
        await pilot.press("tab")  # focus the sessions pane
        await pilot.pause(0.5)
        app.save_screenshot(str(DOCS / name))


if __name__ == "__main__":  # demo_gif.py imports the fake sessions only
    asyncio.run(shoot((160, 42), "screenshot-wide.svg"))
    asyncio.run(shoot((110, 48), "screenshot-narrow.svg"))
