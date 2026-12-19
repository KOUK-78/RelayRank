"""The backend can either generate locally or replay an exact prompt record."""
from pathlib import Path
from contextlib import contextmanager
from hashlib import sha256
import json
import os
import subprocess
import time
from relay_smoke import request, MODELS

ROOT = Path(__file__).resolve().parent
RECORDS = ROOT / "pilot.jsonl"
DIGESTS = json.loads((ROOT / "smoke_results.jsonl").read_text(encoding="utf8").splitlines()[0])["models"]
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 2048, "num_predict": 160}
SQL_FORMAT = {"type": "object", "properties": {"sql": {"type": "string"}},
              "required": ["sql"], "additionalProperties": False}


def fingerprint(text):
    return sha256(text.encode("utf8")).hexdigest()


def installed(port, timeout=2):
    result = request(port, "/api/tags", timeout=timeout)
    return {m["name"]: m["digest"] for m in result["models"]}


def generate(port, model, prompt_text, timeout=300):
    start = time.perf_counter()
    if model not in MODELS or installed(port, min(5, timeout)).get(model) != DIGESTS[model]:
        raise RuntimeError("Local model missing or digest changed")
    body = {"model": model, "prompt": prompt_text, "format": SQL_FORMAT,
            "stream": False, "options": OPTIONS, "keep_alive": "5m"}
    if model == "qwen3:8b":
        body["think"] = False
    remaining = timeout - (time.perf_counter() - start)
    if remaining <= 0:
        raise TimeoutError
    result = request(port, "/api/generate", body, timeout=remaining)
    try:
        value = json.loads(result["response"])
        sql = value["sql"] if isinstance(value, dict) and set(value) == {"sql"} else ""
    except (ValueError, KeyError, TypeError):
        sql = ""
    if not isinstance(sql, str) or result.get("done_reason") == "length":
        sql = ""
    return {
        "model": model, "digest": DIGESTS[model], "prompt_hash": fingerprint(prompt_text),
        "sql": sql, "wall_ms": round((time.perf_counter()-start)*1000, 2),
        "load_ms": round(result["load_duration"]/1e6, 2),
        "decode_ms": round(result["eval_duration"]/1e6, 2), "output_tokens": result["eval_count"]
    }


def replay_index():
    data = {}
    for line in RECORDS.read_text(encoding="utf8").splitlines():
        row = json.loads(line)
        if row["digest"] != DIGESTS[row["model"]]:
            raise ValueError("Unknown recorded model digest")
        data[row["model"], row["prompt_hash"]] = row
    return data


@contextmanager
def private_server(port):
    """Start and close an isolated loopback Ollama listener. No model downloads."""
    import socket
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", port))
    env = dict(os.environ, OLLAMA_HOST=f"127.0.0.1:{port}", OLLAMA_NO_CLOUD="1",
               OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="1")
    child = subprocess.Popen(["ollama", "serve"], env=env, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        for _ in range(20):
            time.sleep(1)
            if child.poll() is not None:
                raise RuntimeError("Ollama stopped during startup. Check the port and installation.")
            try:
                tags = installed(port)
            except OSError:
                continue
            if any(tags.get(m) != DIGESTS[m] for m in MODELS):
                raise RuntimeError("Expected the pinned Qwen versions. Use replay if your tags differ.")
            break
        else:
            raise RuntimeError("Could not reach local Ollama")
        yield
    finally:
        if child.poll() is None:
            try:
                running = request(port, "/api/ps", timeout=3)["models"]
                for model in running:
                    if model["name"] in MODELS:
                        request(port, "/api/generate",
                                {"model": model["name"], "stream": False, "keep_alive": 0}, timeout=5)
            except (OSError, KeyError, RuntimeError, ValueError):
                pass
            child.terminate()
            child.wait(timeout=10)
