"""
Core scanning logic: wraps nova-proximity CLI as a subprocess.
Handles file extraction, scan execution, and result parsing.
"""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

import config


def _build_cmd(target: str, scan_type: str, rules_file: str, use_llm: bool) -> list[str]:
    """Build the novaprox.py command list.

    NOVA analysis (-n) requires a working LLM connection.
    Without it, only static skill/MCP analysis is done (still generates JSON report).
    """
    # -X utf8 forces UTF-8 I/O on Windows regardless of system locale (GBK etc.)
    cmd = [sys.executable, "-X", "utf8", config.NOVA_PROXIMITY_SCRIPT]

    if scan_type in ("skills", "prompt"):
        cmd += ["--skill", target]
        if scan_type == "skills":
            cmd += ["--skill-recursive"]
    else:
        # MCP stdio: target is the command string extracted from ZIP
        cmd.append(target)

    # Only enable NOVA scan when an LLM API key is actually configured
    llm_ready = use_llm and bool(config.OPENAI_API_KEY)
    if llm_ready:
        cmd += ["-n", "-r", rules_file, "--evaluator", config.LLM_EVALUATOR]

    cmd += ["--json-report"]

    return cmd


def _extract_zip(zip_path: str, dest_dir: str) -> None:
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(dest_dir)


def _find_mcp_startup_cmd(extracted_dir: str) -> Optional[str]:
    """
    Try to find the MCP stdio startup command from extracted ZIP.
    Looks for common patterns: package.json (main), pyproject.toml, *.py entry points.
    Falls back to scanning the directory as a skill if not found.
    """
    p = Path(extracted_dir)

    # Check for package.json with main field
    pkg = p / "package.json"
    if pkg.exists():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
            main = data.get("main") or data.get("bin")
            if isinstance(main, str):
                return f"node {main}"
            if isinstance(main, dict):
                first = next(iter(main.values()))
                return f"node {first}"
        except Exception:
            pass

    # Check for server.py / main.py / app.py
    for candidate in ["server.py", "main.py", "app.py", "__main__.py"]:
        if (p / candidate).exists():
            return f"{sys.executable} {p / candidate}"

    # Check for mcp.json / manifest.json with command field
    for manifest_name in ["mcp.json", "manifest.json", ".mcp.json"]:
        manifest = p / manifest_name
        if manifest.exists():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
                cmd = data.get("command") or data.get("start")
                if cmd:
                    return cmd
            except Exception:
                pass

    return None


def _build_prompt_skill_dir(prompt_file_path: str, tmp_dir: str) -> str:
    """
    Create a minimal skill-compatible directory from a plain prompt text file.
    nova-proximity --skill expects a directory with YAML manifests or scripts.
    We wrap the prompt text as a plain text file in a temp dir so NOVA rules
    can still pattern-match against it.
    """
    skill_dir = os.path.join(tmp_dir, "prompt_skill")
    os.makedirs(skill_dir, exist_ok=True)
    dest = os.path.join(skill_dir, "prompt.txt")
    shutil.copy2(prompt_file_path, dest)
    return skill_dir


async def run_scan(
    file_bytes: bytes,
    original_filename: str,
    scan_type: str,
    use_llm: bool = True,
) -> dict:
    """
    Run a nova-proximity scan and return structured results.

    Returns a dict with keys:
      scan_type, target, status, report (the raw JSON from novaprox), error
    """
    tmp_dir = tempfile.mkdtemp(prefix="novascan_")
    try:
        # Write uploaded file to disk
        upload_path = os.path.join(tmp_dir, original_filename)
        with open(upload_path, "wb") as f:
            f.write(file_bytes)

        # Determine target path and rules
        if scan_type == "prompt":
            target = _build_prompt_skill_dir(upload_path, tmp_dir)
            rules = config.NOVA_SKILL_RULES
        elif scan_type == "skills":
            extracted = os.path.join(tmp_dir, "skills")
            os.makedirs(extracted, exist_ok=True)
            _extract_zip(upload_path, extracted)
            target = extracted
            rules = config.NOVA_SKILL_RULES
        elif scan_type == "mcp":
            extracted = os.path.join(tmp_dir, "mcp")
            os.makedirs(extracted, exist_ok=True)
            _extract_zip(upload_path, extracted)
            startup_cmd = _find_mcp_startup_cmd(extracted)
            if startup_cmd:
                target = startup_cmd
            else:
                # Fall back: scan as skills directory
                target = extracted
                scan_type = "skills"
            rules = config.NOVA_MCP_RULES
        else:
            raise ValueError(f"Unknown scan_type: {scan_type}")

        # Build command and output file path
        report_file = os.path.join(tmp_dir, "report.json")
        cmd = _build_cmd(target, scan_type, rules, use_llm)

        # Run nova-proximity in subprocess
        env = os.environ.copy()
        # Force UTF-8 output so emoji in nova-proximity output doesn't crash on Windows GBK terminals
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        if config.OPENAI_API_KEY:
            env["OPENAI_API_KEY"] = config.OPENAI_API_KEY
        if config.OPENAI_API_BASE:
            env["OPENAI_BASE_URL"] = config.OPENAI_API_BASE  # openai SDK reads this

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=tmp_dir,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)

        # novaprox writes JSON report to CWD with timestamp-based filename.
        # Skills mode uses prefix "skill_scan", MCP uses "novaprox_scan".
        json_files = sorted(
            list(Path(tmp_dir).glob("skill_scan_*.json")) +
            list(Path(tmp_dir).glob("novaprox_scan_*.json")),
            key=lambda f: f.stat().st_mtime,
            reverse=True,
        )

        stdout_str = stdout.decode("utf-8", errors="replace")
        stderr_str = stderr.decode("utf-8", errors="replace")

        if json_files:
            report_data = json.loads(json_files[0].read_text(encoding="utf-8"))
            return {
                "scan_type": scan_type,
                "original_filename": original_filename,
                "target": str(target),
                "status": "completed",
                "report": report_data,
                "stdout": stdout_str[-3000:],
            }
        else:
            # novaprox failed — surface the error
            err_msg = stderr_str.strip().split("\n")[-1] if stderr_str.strip() else "No JSON report generated"
            return {
                "scan_type": scan_type,
                "original_filename": original_filename,
                "target": str(target),
                "status": "error",
                "error": err_msg,
                "report": {
                    "stdout": stdout_str[-2000:],
                    "stderr": stderr_str[-2000:],
                    "returncode": proc.returncode,
                },
            }

    except asyncio.TimeoutError:
        return {
            "scan_type": scan_type,
            "original_filename": original_filename,
            "target": "",
            "status": "error",
            "error": "Scan timed out after 300 seconds",
            "report": None,
        }
    except Exception as e:
        return {
            "scan_type": scan_type,
            "original_filename": original_filename,
            "target": "",
            "status": "error",
            "error": str(e),
            "report": None,
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
