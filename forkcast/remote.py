"""Fetch GitHub repositories over the network for morphometry scoring.

Stdlib only (urllib + tarfile). Optional git clone fallback.
Auth: FORKCAST_GITHUB_TOKEN or GITHUB_TOKEN (never logged).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

USER_AGENT = "dup-forkcast-remote/0.3 (+https://github.com/Gruver87/dup-forkcast)"
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_REF_RE = re.compile(r"^[A-Za-z0-9._/\-]{1,200}$")


class RemoteError(ValueError):
    """Invalid remote spec or fetch failure."""


@dataclass
class GithubRef:
    owner: str
    repo: str
    ref: str = "HEAD"
    host: str = "github.com"

    @property
    def slug(self) -> str:
        return f"{self.owner}/{self.repo}"

    @property
    def html_url(self) -> str:
        return f"https://{self.host}/{self.owner}/{self.repo}"

    def to_dict(self) -> Dict[str, str]:
        return {
            "owner": self.owner, "repo": self.repo, "ref": self.ref,
            "host": self.host, "slug": self.slug, "html_url": self.html_url,
        }


def github_token() -> Optional[str]:
    for key in ("FORKCAST_GITHUB_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        val = (os.environ.get(key) or "").strip()
        if val:
            return val
    return None


def parse_github_ref(spec: str, default_ref: str = "HEAD") -> GithubRef:
    """Parse owner/repo[@ref] or https://github.com/owner/repo[/tree/ref]."""
    raw = (spec or "").strip()
    if not raw:
        raise RemoteError("empty GitHub spec")
    ref = default_ref
    host = "github.com"

    if "://" in raw or raw.startswith("git@"):
        if raw.startswith("git@"):
            # git@github.com:owner/repo.git
            m = re.match(r"git@([^:]+):([^/]+)/([^/]+?)(?:\.git)?$", raw)
            if not m:
                raise RemoteError(f"unsupported git SSH URL: {spec}")
            host, owner, repo = m.group(1), m.group(2), m.group(3)
        else:
            parsed = urlparse(raw)
            host = parsed.hostname or "github.com"
            if host not in ("github.com", "www.github.com"):
                raise RemoteError(
                    f"only github.com is supported (got host {host!r}) — "
                    "refuse arbitrary hosts to avoid SSRF"
                )
            host = "github.com"
            parts = [p for p in (parsed.path or "").split("/") if p]
            if len(parts) < 2:
                raise RemoteError(f"need owner/repo in URL: {spec}")
            owner, repo = parts[0], parts[1]
            if repo.endswith(".git"):
                repo = repo[:-4]
            if len(parts) >= 4 and parts[2] in ("tree", "commit", "releases", "blob"):
                ref = "/".join(parts[3:])
            elif parsed.fragment:
                ref = parsed.fragment
    else:
        # owner/repo[@ref] or owner/repo#ref
        body = raw
        if "@" in body:
            body, ref = body.rsplit("@", 1)
        elif "#" in body:
            body, ref = body.split("#", 1)
        parts = [p for p in body.split("/") if p]
        if len(parts) != 2:
            raise RemoteError(f"expected owner/repo, got {spec!r}")
        owner, repo = parts[0], parts[1]
        if repo.endswith(".git"):
            repo = repo[:-4]

    if not _OWNER_RE.match(owner):
        raise RemoteError(f"invalid GitHub owner: {owner!r}")
    if not _REPO_RE.match(repo) or repo in (".", ".."):
        raise RemoteError(f"invalid GitHub repo: {repo!r}")
    ref = (ref or default_ref).strip() or default_ref
    if not _REF_RE.match(ref):
        raise RemoteError(f"invalid ref: {ref!r}")
    return GithubRef(owner=owner, repo=repo, ref=ref, host=host)


def cache_root(base: Optional[str] = None) -> str:
    if base:
        root = os.path.abspath(base)
    else:
        root = os.path.join(os.path.expanduser("~"), ".forkcast", "remotes")
    os.makedirs(root, exist_ok=True)
    return root


def cache_dir_for(gh: GithubRef, base: Optional[str] = None) -> str:
    safe_ref = re.sub(r"[^\w.\-]+", "_", gh.ref)[:80]
    return os.path.join(cache_root(base), "github", gh.owner, gh.repo, safe_ref)


def _headers(token: Optional[str] = None) -> Dict[str, str]:
    h = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
    }
    tok = token if token is not None else github_token()
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def _http_get(url: str, token: Optional[str] = None, timeout: float = 120.0) -> bytes:
    req = urllib.request.Request(url, headers=_headers(token), method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RemoteError(f"HTTP {exc.code} for {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RemoteError(f"network error fetching {url}: {exc.reason}") from exc


def repo_info(gh: GithubRef, token: Optional[str] = None) -> Dict[str, Any]:
    """Lightweight GitHub API metadata (default branch, private flag)."""
    url = f"https://api.github.com/repos/{gh.owner}/{gh.repo}"
    raw = _http_get(url, token=token, timeout=30.0)
    data = json.loads(raw.decode("utf-8"))
    return {
        "full_name": data.get("full_name"),
        "private": bool(data.get("private")),
        "default_branch": data.get("default_branch") or "main",
        "description": data.get("description") or "",
        "html_url": data.get("html_url") or gh.html_url,
        "pushed_at": data.get("pushed_at"),
        "language": data.get("language"),
        "note": "GitHub metadata — not an audit PASS.",
    }


def _strip_tar_prefix(members: list) -> Tuple[str, list]:
    """GitHub tarballs nest under owner-repo-sha/; strip that prefix."""
    tops = set()
    for m in members:
        name = m.name.replace("\\", "/")
        if not name or name.startswith("/") or ".." in name.split("/"):
            continue
        tops.add(name.split("/", 1)[0])
    prefix = next(iter(tops)) if len(tops) == 1 else ""
    kept = []
    for m in members:
        name = m.name.replace("\\", "/")
        if ".." in name.split("/") or name.startswith("/"):
            continue
        if prefix and (name == prefix or name.startswith(prefix + "/")):
            m.name = name[len(prefix) + 1:] if name != prefix else ""
        if m.name:
            kept.append(m)
    return prefix, kept


def _extract_tarball(blob: bytes, dest: str) -> None:
    os.makedirs(dest, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tmp:
        tmp.write(blob)
        tmp_path = tmp.name
    try:
        with tarfile.open(tmp_path, "r:gz") as tar:
            members = [m for m in tar.getmembers() if m.name]
            _, kept = _strip_tar_prefix(members)
            # Python 3.12+ has filter=; use data filter when available
            try:
                tar.extractall(dest, members=kept, filter="data")  # type: ignore[arg-type]
            except TypeError:
                tar.extractall(dest, members=kept)
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def _download_tarball(gh: GithubRef, token: Optional[str] = None) -> bytes:
    # Prefer API tarball (auth-friendly); fall back to codeload.
    ref = gh.ref if gh.ref != "HEAD" else "main"
    api_url = f"https://api.github.com/repos/{gh.owner}/{gh.repo}/tarball/{ref}"
    try:
        return _http_get(api_url, token=token, timeout=180.0)
    except RemoteError as first:
        code_url = f"https://codeload.github.com/{gh.owner}/{gh.repo}/tar.gz/{ref}"
        try:
            return _http_get(code_url, token=token, timeout=180.0)
        except RemoteError as second:
            raise RemoteError(f"{first}; fallback {second}") from second


def _try_git_clone(gh: GithubRef, dest: str, token: Optional[str] = None) -> bool:
    git = shutil.which("git")
    if not git:
        return False
    url = f"https://github.com/{gh.owner}/{gh.repo}.git"
    tok = token if token is not None else github_token()
    env = os.environ.copy()
    # Avoid embedding token in argv (shows in process lists); use header via insteadOf is complex.
    # For public repos no token needed. For private, use x-access-token in URL only in env GIT URL.
    clone_url = url
    if tok:
        clone_url = f"https://x-access-token:{tok}@github.com/{gh.owner}/{gh.repo}.git"
    cmd = [git, "clone", "--depth", "1"]
    if gh.ref and gh.ref != "HEAD":
        cmd += ["--branch", gh.ref]
    cmd += [clone_url, dest]
    try:
        subprocess.run(
            cmd, check=True, capture_output=True, text=True, timeout=180, env=env,
        )
        # scrub remote URL so token is not left on disk
        if tok:
            subprocess.run(
                [git, "-C", dest, "remote", "set-url", "origin", url],
                check=False, capture_output=True, timeout=30,
            )
        return True
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        if os.path.isdir(dest):
            shutil.rmtree(dest, ignore_errors=True)
        return False


def fetch_github(
    spec: str,
    *,
    ref: Optional[str] = None,
    cache_base: Optional[str] = None,
    force: bool = False,
    method: str = "auto",  # auto | tarball | git
    token: Optional[str] = None,
) -> Dict[str, Any]:
    """Download a GitHub repo into the local cache. Returns metadata + path."""
    gh = parse_github_ref(spec, default_ref=ref or "HEAD")
    if ref:
        gh.ref = ref
    # Resolve HEAD → default_branch before choosing cache path
    info: Optional[Dict[str, Any]] = None
    if gh.ref == "HEAD":
        info = repo_info(gh, token=token)
        gh.ref = str(info.get("default_branch") or "main")

    dest = cache_dir_for(gh, cache_base)
    meta_path = os.path.join(dest, ".forkcast-remote.json")

    if os.path.isdir(dest) and os.path.isfile(meta_path) and not force:
        with open(meta_path, encoding="utf-8") as fh:
            meta = json.load(fh)
        meta["cached"] = True
        meta["path"] = dest
        return meta

    if os.path.isdir(dest):
        shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(os.path.dirname(dest), exist_ok=True)

    used = None
    t0 = time.perf_counter()
    errors: list[str] = []
    if method in ("auto", "tarball"):
        try:
            blob = _download_tarball(gh, token=token)
            _extract_tarball(blob, dest)
            used = "tarball"
        except RemoteError as exc:
            errors.append(f"tarball: {exc}")
            if method == "tarball":
                raise
            used = None
    if used is None and method in ("auto", "git"):
        if _try_git_clone(gh, dest, token=token):
            used = "git"
        else:
            errors.append("git: clone failed or git not installed")
    if used is None:
        detail = "; ".join(errors) if errors else "unknown"
        raise RemoteError(
            f"failed to fetch {gh.slug}@{gh.ref} — {detail}. "
            "Check ref/branch name, network, visibility, or FORKCAST_GITHUB_TOKEN"
        )

    digest = hashlib.sha256(f"{gh.slug}@{gh.ref}:{used}".encode()).hexdigest()[:16]
    meta = {
        "format": "forkcast-remote/1",
        "source": "github",
        "method": used,
        "ref": gh.to_dict(),
        "path": dest,
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        "cache_key": digest,
        "cached": False,
        "note": "Remote fetch for morphometry — not audit PASS / authenticity proof.",
    }
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    return meta


def resolve_repo_root(
    repo: Optional[str],
    *,
    root: str = ".",
    ref: Optional[str] = None,
    force: bool = False,
    cache_base: Optional[str] = None,
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """If repo is set, fetch and return (path, meta); else (abspath(root), None)."""
    if not repo:
        return os.path.abspath(root), None
    # Prefer caching next to the caller's workspace when it has .forkcast
    base = cache_base
    if base is None:
        local = os.path.abspath(root)
        if os.path.isdir(os.path.join(local, ".forkcast")) or os.path.isfile(
            os.path.join(local, "forks.forkcast")
        ):
            base = os.path.join(local, ".forkcast", "remotes")
    meta = fetch_github(repo, ref=ref, cache_base=base, force=force)
    return str(meta["path"]), meta
