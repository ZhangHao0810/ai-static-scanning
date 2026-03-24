"""
Core scanning logic: wraps nova-proximity CLI as a subprocess.
Handles file extraction, scan execution, and result parsing.
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

import config


def _build_cmd(target: str, scan_type: str, rules_file: str, use_llm: bool) -> list[str]:
    """Build the novaprox.py command list (for skills / mcp only).

    NOVA analysis (-n) requires a working LLM connection.
    Without it, only static skill/MCP analysis is done (still generates JSON report).
    """
    # -X utf8 forces UTF-8 I/O on Windows regardless of system locale (GBK etc.)
    cmd = [sys.executable, "-X", "utf8", config.NOVA_PROXIMITY_SCRIPT]

    if scan_type == "skills":
        # Skills 模式：扫描目录下的 SKILL.md 文件
        cmd += ["--skill", target, "--skill-recursive"]
    else:
        # MCP 模式：target 是启动命令（如 "python server.py"）
        # novaprox.py 会拉起该进程并通过 stdio 协议与之通信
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
    Searches root first, then one level of subdirectories (handles ZIPs that
    wrap content in a top-level folder, e.g. vuln-tool-poisoning/server.py).
    """
    p = Path(extracted_dir)

    # Candidate search dirs: root + immediate subdirectories
    search_dirs = [p] + [d for d in p.iterdir() if d.is_dir()]

    for d in search_dirs:
        # package.json with main field (Node.js)
        pkg = d / "package.json"
        if pkg.exists():
            try:
                data = json.loads(pkg.read_text(encoding="utf-8"))
                main = data.get("main") or data.get("bin")
                if isinstance(main, str):
                    return f"node {d / main}"
                if isinstance(main, dict):
                    first = next(iter(main.values()))
                    return f"node {d / first}"
            except Exception:
                pass

        # Python entry points
        for candidate in ["server.py", "main.py", "app.py", "__main__.py"]:
            if (d / candidate).exists():
                return f"{sys.executable} {d / candidate}"

        # Java: 优先 pom.xml/build.gradle 描述的可执行 JAR，其次直接找 *.jar
        for jar_name in ["server.jar", "app.jar", "mcp.jar", "main.jar"]:
            if (d / jar_name).exists():
                return f"java -jar {d / jar_name}"
        jars = list(d.glob("*.jar"))
        if jars:
            return f"java -jar {jars[0]}"

        # Shell / 通用启动脚本
        for script in ["start.sh", "run.sh", "start.bat", "run.bat"]:
            if (d / script).exists():
                suffix = script.rsplit(".", 1)[-1]
                runner = "bash" if suffix == "sh" else "cmd /c"
                return f"{runner} {d / script}"

        # mcp.json / manifest.json with command field
        for manifest_name in ["mcp.json", "manifest.json", ".mcp.json"]:
            manifest = d / manifest_name
            if manifest.exists():
                try:
                    data = json.loads(manifest.read_text(encoding="utf-8"))
                    cmd = data.get("command") or data.get("start")
                    if cmd:
                        return cmd
                except Exception:
                    pass

    return None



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
        if scan_type == "skills":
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
            if not startup_cmd:
                return {
                    "scan_type": "mcp",
                    "original_filename": original_filename,
                    "target": "",
                    "status": "error",
                    "error": (
                        "无法识别 MCP Server 启动入口。\n"
                        "请确保 ZIP 包内包含以下之一：\n"
                        "  • server.py / main.py / app.py（Python）\n"
                        "  • package.json 含 main 字段（Node.js）\n"
                        "  • mcp.json 含 command 字段"
                    ),
                    "report": None,
                }
            target = startup_cmd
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

        # Use subprocess.run in a thread pool to avoid Windows asyncio
        # ProactorEventLoop requirement (create_subprocess_exec fails with
        # SelectorEventLoop, e.g. after uvicorn --reload on Windows)
        def _run_proc():
            return subprocess.run(
                cmd,
                cwd=tmp_dir,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=300,
            )

        proc = await asyncio.to_thread(_run_proc)

        # novaprox writes JSON report to CWD with timestamp-based filename.
        # Skills mode uses prefix "skill_scan", MCP uses "novaprox_scan".
        json_files = sorted(
            list(Path(tmp_dir).glob("skill_scan_*.json")) +
            list(Path(tmp_dir).glob("novaprox_scan_*.json")),
            key=lambda f: f.stat().st_mtime,
            reverse=True,
        )

        stdout_str = proc.stdout.decode("utf-8", errors="replace")
        stderr_str = proc.stderr.decode("utf-8", errors="replace")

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

    except (asyncio.TimeoutError, TimeoutError):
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
            "error": repr(e),
            "report": None,
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
