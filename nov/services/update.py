"""GitHub Releases 自动更新：检查新版本、后台下载发布包并调用安装程序静默升级。"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

# 发布到 GitHub 后把仓库改为 "用户名/仓库名"，例如 "alice/Nov"；
# 也可以在已安装程序的 _internal/update_repo.txt 里填写，或设置环境变量 NOV_UPDATE_REPO 临时覆盖。
GITHUB_REPO = "Copper-X/Nov"
GITHUB_API_BASE = "https://api.github.com"
_VERSION_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")


class UpdateError(Exception):
    pass


@dataclass
class ReleaseInfo:
    version: str
    tag: str
    title: str
    notes: str
    page_url: str
    asset_name: str
    asset_url: str
    asset_size: int
    published_at: str = ""


def _normalize_repo(raw: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    match = re.search(r"github\.com/([^/\s]+)/([^/\s#?]+)", text, re.I)
    if match:
        text = f"{match.group(1)}/{match.group(2)}"
    else:
        text = text.strip("/")
    text = text.removesuffix(".git")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", text):
        return ""
    return text


def _read_repo_file() -> str:
    try:
        from ..config import project_root

        path = project_root() / "update_repo.txt"
        if not path.is_file():
            return ""
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            item = line.strip()
            if item and not item.startswith("#"):
                return item
    except Exception:  # noqa: BLE001
        pass
    return ""


def update_repo() -> str:
    for raw in (os.environ.get("NOV_UPDATE_REPO") or "", _read_repo_file(), GITHUB_REPO):
        repo = _normalize_repo(raw)
        if repo:
            return repo
    return ""


def is_configured() -> bool:
    return bool(update_repo())


def parse_version(text: str) -> tuple[int, int, int]:
    match = _VERSION_RE.search(str(text or ""))
    if not match:
        return (0, 0, 0)
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def is_newer(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def github_api_base() -> str:
    return (os.environ.get("NOV_UPDATE_API_BASE") or GITHUB_API_BASE).rstrip("/")


def _check_latest_release_api(repo: str, timeout: float) -> ReleaseInfo:
    url = f"{github_api_base()}/repos/{repo}/releases/latest"
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Nov-Updater", "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        raise UpdateError(f"更新服务器返回异常（HTTP {exc.code}）") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError(f"无法连接更新服务器：{exc}") from exc
    except ValueError as exc:
        raise UpdateError("更新信息格式错误") from exc
    if not isinstance(payload, dict):
        raise UpdateError("更新信息格式错误")

    tag = str(payload.get("tag_name") or payload.get("name") or "").strip()
    match = _VERSION_RE.search(tag)
    if not match:
        raise UpdateError("更新信息格式错误")
    version = f"{int(match.group(1))}.{int(match.group(2))}.{int(match.group(3))}"

    assets = payload.get("assets") if isinstance(payload.get("assets"), list) else []
    chosen: dict | None = None
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        url_value = str(asset.get("browser_download_url") or "")
        if not name.lower().endswith(".zip") or not url_value:
            continue
        if "win64" in name.lower() or version in name:
            chosen = asset
            break
        if chosen is None:
            chosen = asset
    if chosen is None:
        raise UpdateError("发布页面中未找到可自动更新的 zip 安装包")

    try:
        size = int(chosen.get("size") or 0)
    except (TypeError, ValueError):
        size = 0
    return ReleaseInfo(
        version=version,
        tag=tag,
        title=str(payload.get("name") or tag or version),
        notes=str(payload.get("body") or ""),
        page_url=str(payload.get("html_url") or f"https://github.com/{repo}/releases/latest"),
        asset_name=str(chosen.get("name") or f"Nov-{version}-win64.zip"),
        asset_url=str(chosen.get("browser_download_url") or ""),
        asset_size=size,
        published_at=str(payload.get("published_at") or ""),
    )


def _check_latest_release_page(repo: str, timeout: float) -> ReleaseInfo:
    """api.github.com 不可达时的备用通道：解析 github.com 最新 Release 重定向到的 tag。"""
    url = f"https://github.com/{repo}/releases/latest"
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Nov-Updater", "Accept": "text/html"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            final_url = response.geturl()
    except urllib.error.HTTPError as exc:
        raise UpdateError(f"更新服务器返回异常（HTTP {exc.code}）") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError(f"无法连接更新服务器：{exc}") from exc

    match = re.search(r"/releases/tag/([^/?#]+)", final_url)
    if not match:
        raise UpdateError("更新信息格式错误")
    tag = urllib.parse.unquote(match.group(1)).strip()
    version_match = _VERSION_RE.search(tag)
    if not version_match:
        raise UpdateError("更新信息格式错误")
    version = f"{int(version_match.group(1))}.{int(version_match.group(2))}.{int(version_match.group(3))}"
    asset_name = f"Nov-{version}-win64.zip"
    asset_url = (
        f"https://github.com/{repo}/releases/download/"
        f"{urllib.parse.quote(tag)}/{urllib.parse.quote(asset_name)}"
    )
    return ReleaseInfo(
        version=version,
        tag=tag,
        title=f"Nov v{version}",
        notes="",
        page_url=final_url,
        asset_name=asset_name,
        asset_url=asset_url,
        asset_size=0,
        published_at="",
    )


def check_latest_release(repo: str | None = None, timeout: float = 10.0) -> ReleaseInfo:
    repo = _normalize_repo(repo or "") or update_repo()
    if not repo:
        raise UpdateError("尚未配置更新地址")
    timeout = float(timeout)
    use_page_fallback = github_api_base() == GITHUB_API_BASE
    api_timeout = min(timeout, 3.5) if use_page_fallback else timeout
    try:
        return _check_latest_release_api(repo, api_timeout)
    except UpdateError as api_error:
        if not use_page_fallback:
            raise
        try:
            return _check_latest_release_page(repo, max(2.0, min(timeout, 6.0)))
        except UpdateError:
            raise api_error


def download_release_zip(
    release: ReleaseInfo,
    dest_dir: Path,
    timeout: float = 30.0,
    on_progress=None,
) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(release.asset_name).name or f"Nov-{release.version}-win64.zip"
    target = dest_dir / safe_name
    part = target.with_name(target.name + ".part")
    request = urllib.request.Request(release.asset_url, headers={"User-Agent": "Nov-Updater"})
    downloaded = 0
    total = int(release.asset_size or 0)
    last_emit = 0.0

    def _report(force: bool = False) -> None:
        nonlocal last_emit
        if on_progress is None:
            return
        now = time.monotonic()
        if not force and now - last_emit < 0.08:
            return
        last_emit = now
        try:
            on_progress(downloaded, total)
        except Exception:  # noqa: BLE001
            pass

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, open(part, "wb") as handle:
            if total <= 0:
                try:
                    total = int(response.headers.get("Content-Length") or 0)
                except (TypeError, ValueError):
                    total = 0
            _report(True)
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                downloaded += len(chunk)
                _report()
            _report(True)
        os.replace(part, target)
    except urllib.error.HTTPError as exc:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        raise UpdateError(f"下载失败（HTTP {exc.code}）") from exc
    except Exception as exc:  # noqa: BLE001
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        raise UpdateError(f"下载失败：{exc}") from exc
    return target


def extract_update_package(zip_path: Path, dest_dir: Path) -> Path:
    extract_root = dest_dir / "extracted"
    if extract_root.exists():
        shutil.rmtree(extract_root, ignore_errors=True)
    extract_root.mkdir(parents=True, exist_ok=True)
    root_resolved = extract_root.resolve()
    try:
        with zipfile.ZipFile(zip_path) as archive:
            for member in archive.infolist():
                target = (extract_root / member.filename).resolve()
                if target != root_resolved and root_resolved not in target.parents:
                    raise UpdateError("更新包内容异常")
            archive.extractall(extract_root)
    except UpdateError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise UpdateError(f"解压更新包失败：{exc}") from exc

    candidates: list[Path] = []
    for path in extract_root.rglob("*.exe"):
        if path.is_file() and (path.parent / "app" / "Nov.exe").is_file():
            candidates.append(path)
    if not candidates:
        raise UpdateError("更新包中未找到安装程序")
    preferred = next(
        (p for p in candidates if "安装" in p.name or "setup" in p.name.lower()),
        candidates[0],
    )
    return preferred


def download_and_extract(release: ReleaseInfo, work_dir: Path, on_progress=None) -> Path:
    zip_path = download_release_zip(release, work_dir, on_progress=on_progress)
    return extract_update_package(zip_path, work_dir)


def can_self_update() -> bool:
    return bool(getattr(sys, "frozen", False))


def launch_installer(installer_path: Path) -> None:
    installer = Path(installer_path)
    if not installer.is_file():
        raise UpdateError("未找到更新安装程序")
    env = os.environ.copy()
    env["NOV_UPDATE_RELAUNCH"] = "1"
    kwargs: dict = {
        "cwd": str(installer.parent),
        "env": env,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(installer), "/S"], **kwargs)


def cleanup_old_updates(keep: Path | None = None) -> None:
    base = Path(tempfile.gettempdir())
    keep_resolved = None
    if keep is not None:
        try:
            keep_resolved = Path(keep).resolve()
        except OSError:
            keep_resolved = None
    try:
        candidates = list(base.glob("NovUpdate_*"))
    except OSError:
        return
    for path in candidates:
        try:
            if keep_resolved is not None and path.resolve() == keep_resolved:
                continue
            shutil.rmtree(path, ignore_errors=True)
        except OSError:
            continue
