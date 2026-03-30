"""ZIP 安全处理辅助模块 (Phase 1.4)。

提供路径穿越拦截、entry 数量限制、解压总大小限制、临时目录管理。
不直接调用 extractall()，逐 entry 安全校验后再写出。
"""
from __future__ import annotations

import io
import os
import shutil
import tempfile
import zipfile
from dataclasses import dataclass

# ── 默认安全限制 ──────────────────────────────────────

MAX_ZIP_ENTRIES: int = 1000
MAX_ZIP_UNCOMPRESSED_SIZE: int = 200 * 1024 * 1024  # 200 MB


# ── 错误类 ────────────────────────────────────────────


class ZipSecurityError(Exception):
    """ZIP 安全校验失败。"""

    def __init__(self, error_code: str, message: str):
        super().__init__(message)
        self.error_code = error_code


# ── 结果类 ────────────────────────────────────────────


@dataclass
class SafeExtractResult:
    """安全解压结果。"""

    tmp_dir: str         # 临时根目录（ZIP 文件 + extract_dir 都在这里）
    extract_dir: str     # 实际解压路径（供引擎扫描）
    entry_count: int
    total_uncompressed: int


# ── 内部辅助 ──────────────────────────────────────────


def _check_entries(
    entries: list[zipfile.ZipInfo],
    max_entries: int,
    max_uncompressed: int,
) -> int:
    """检查 entry 数量和解压总大小，返回 total_uncompressed。"""
    if len(entries) > max_entries:
        raise ZipSecurityError(
            "ZIP_ENTRY_LIMIT_EXCEEDED",
            f"ZIP contains {len(entries)} entries, exceeds limit of {max_entries}",
        )

    total_size = 0
    for entry in entries:
        total_size += entry.file_size
        if total_size > max_uncompressed:
            raise ZipSecurityError(
                "ZIP_UNCOMPRESSED_SIZE_EXCEEDED",
                f"Total uncompressed size exceeds limit of {max_uncompressed} bytes",
            )
    return total_size


def _check_path_traversal(entry_filename: str, extract_dir: str) -> str:
    """归一化路径并检查路径穿越，返回安全的绝对路径。"""
    # 统一分隔符，去掉开头的 /
    norm = entry_filename.replace("\\", "/").lstrip("/")
    safe_path = os.path.realpath(os.path.join(extract_dir, norm))
    real_root = os.path.realpath(extract_dir)
    if not (safe_path == real_root or safe_path.startswith(real_root + os.sep)):
        raise ZipSecurityError(
            "ZIP_PATH_TRAVERSAL_BLOCKED",
            f"Path traversal detected in entry: {entry_filename!r}",
        )
    return safe_path


# ── 公共接口 ──────────────────────────────────────────


def check_zip(
    zip_bytes: bytes,
    max_entries: int = MAX_ZIP_ENTRIES,
    max_uncompressed: int = MAX_ZIP_UNCOMPRESSED_SIZE,
) -> None:
    """校验 ZIP 安全性，不解压到磁盘。如有问题抛出 ZipSecurityError。

    检查项：
    - ZIP 合法性
    - entry 数量限制
    - 解压后总大小限制
    - 路径穿越
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except Exception as exc:
        raise ZipSecurityError("INVALID_ARCHIVE", f"Invalid or corrupted ZIP archive: {exc}")

    try:
        entries = zf.infolist()
        _check_entries(entries, max_entries, max_uncompressed)

        # 路径穿越检查：使用虚拟根目录（不实际写磁盘）
        virtual_root = os.path.join(tempfile.gettempdir(), "_zipcheck_probe_")
        for entry in entries:
            _check_path_traversal(entry.filename, virtual_root)
    finally:
        zf.close()


def validate_and_extract(
    zip_bytes: bytes,
    max_entries: int = MAX_ZIP_ENTRIES,
    max_uncompressed: int = MAX_ZIP_UNCOMPRESSED_SIZE,
) -> SafeExtractResult:
    """安全解压 ZIP 到临时目录，返回 SafeExtractResult。

    调用方必须在使用完 extract_dir 后调用 cleanup()，无论成功或失败。
    校验失败时抛出 ZipSecurityError，不遗留临时目录。
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except Exception as exc:
        raise ZipSecurityError("INVALID_ARCHIVE", f"Invalid or corrupted ZIP archive: {exc}")

    tmp_dir = tempfile.mkdtemp(prefix="ai_scanner_skills_")
    extract_dir = os.path.join(tmp_dir, "extracted")
    os.makedirs(extract_dir, exist_ok=True)

    try:
        entries = zf.infolist()
        total_size = _check_entries(entries, max_entries, max_uncompressed)

        for entry in entries:
            safe_path = _check_path_traversal(entry.filename, extract_dir)

            if entry.filename.endswith("/"):
                os.makedirs(safe_path, exist_ok=True)
            else:
                parent = os.path.dirname(safe_path)
                if parent:
                    os.makedirs(parent, exist_ok=True)
                with zf.open(entry) as src, open(safe_path, "wb") as dst:
                    dst.write(src.read())

    except ZipSecurityError:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise ZipSecurityError("INVALID_ARCHIVE", f"Failed to extract ZIP: {exc}")
    finally:
        zf.close()

    return SafeExtractResult(
        tmp_dir=tmp_dir,
        extract_dir=extract_dir,
        entry_count=len(entries),
        total_uncompressed=total_size,
    )


def cleanup(result: SafeExtractResult) -> None:
    """清理临时目录（tmp_dir 及其下所有内容）。"""
    shutil.rmtree(result.tmp_dir, ignore_errors=True)
