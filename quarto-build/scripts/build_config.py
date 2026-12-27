#!/usr/bin/env python3
"""Compute Quarto build flags and deterministic cache keys for quarto-build."""

from __future__ import annotations

import hashlib
import os
import pathlib
import platform
import re
import subprocess
import tomllib


def read_stripped(path: str) -> str:
    p = pathlib.Path(path)
    return p.read_text(encoding="utf-8", errors="ignore").strip() if p.is_file() else ""


def fast_file_digest(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    size = path.stat().st_size
    h.update(f"size:{size}:".encode("ascii"))
    with path.open("rb") as f:
        if size <= 10 * 1024 * 1024:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        else:
            h.update(f.read(65536))
            f.seek(max(0, size - 65536))
            h.update(f.read(65536))
    return h.hexdigest()


def main() -> int:
    arch = platform.machine()
    quarto_ver = "".join(read_stripped(".quarto-version").split()) or "release"
    julia_ver = "".join(read_stripped(".julia-version").split())

    use_freezer_in = os.environ.get("INPUT_USE_FREEZER", "true").strip().lower()
    if use_freezer_in == "true":
        use_freezer = "true"
    elif use_freezer_in == "auto":
        use_freezer = "true" if julia_ver else "false"
    else:
        use_freezer = "false"

    active_dep_specs: list[str] = []
    pyproject_path = pathlib.Path("pyproject.toml")
    if pyproject_path.is_file():
        try:
            pdata = tomllib.loads(pyproject_path.read_text(encoding="utf-8", errors="ignore"))
            proj = pdata.get("project", {})
            if isinstance(proj, dict):
                active_dep_specs.extend(str(x) for x in proj.get("dependencies", []))
            dep_groups = pdata.get("dependency-groups", {})
            if isinstance(dep_groups, dict):
                for grp_items in dep_groups.values():
                    if isinstance(grp_items, list):
                        active_dep_specs.extend(str(x) for x in grp_items)
            uv_tool = pdata.get("tool", {}).get("uv", {})
            if isinstance(uv_tool, dict):
                active_dep_specs.extend(str(x) for x in uv_tool.get("dev-dependencies", []))
        except Exception:
            active_dep_specs.append(read_stripped("pyproject.toml"))
    elif pathlib.Path("requirements.txt").is_file():
        active_dep_specs.append(read_stripped("requirements.txt"))
    active_dep_text = "\n".join(active_dep_specs)

    free_in = os.environ.get("INPUT_FREE_DISK_SPACE", "auto").strip().lower()
    if free_in == "true":
        free_disk = "true"
    elif free_in == "auto":
        free_disk = (
            "true"
            if re.search(r"(?i)\b(nvidia-[a-z0-9_-]+|torch|jax\[cuda)\b", active_dep_text)
            else "false"
        )
    else:
        free_disk = "false"

    hf_in = os.environ.get("INPUT_CACHE_HUGGINGFACE", "auto").strip().lower()
    if hf_in == "true":
        cache_hf = "true"
    elif hf_in == "auto":
        cache_hf = (
            "true"
            if re.search(
                r"(?i)\b(huggingface[-_]hub|transformers|sentence[-_]transformers|datasets)\b",
                active_dep_text,
            )
            else "false"
        )
    else:
        cache_hf = "false"

    latex_pkgs = " ".join(os.environ.get("INPUT_LATEX_PACKAGES", "").split())
    tinytex_key = hashlib.sha256(f"{arch}:{latex_pkgs}".encode("utf-8")).hexdigest()[:24]

    pw_hasher = hashlib.sha256()
    pw_hasher.update(f"arch={arch}\n".encode("utf-8"))
    scripts_dir = pathlib.Path(os.environ.get("ACTION_PATH", "")) / "scripts"
    for pw_file in ("pyproject.toml", "uv.lock"):
        pw_path = scripts_dir / pw_file
        if pw_path.is_file():
            pw_hasher.update(f"{pw_file}={fast_file_digest(pw_path)}\n".encode("utf-8"))
    playwright_key = pw_hasher.hexdigest()[:24]

    profile = os.environ.get("INPUT_QUARTO_PROFILE", "").strip()
    quarto_args = " ".join(os.environ.get("INPUT_QUARTO_ARGS", "").split())
    skip_dirs = {
        ".git",
        ".github",
        ".agents",
        ".devcontainer",
        ".venv",
        ".quarto",
        "_freeze",
        ".lectures_output",
        ".assessments_output",
        ".solutions_output",
        ".notebooks",
        "notebooks_repo",
        ".pdf_cache",
        ".jupyter_cache",
        "__pycache__",
        "node_modules",
    }
    if profile == "lectures":
        skip_dirs.add("exams")

    tracked_exact = {
        ".quarto-version",
        ".python-version",
        ".julia-version",
        "pyproject.toml",
        "uv.lock",
        "requirements.txt",
        "Project.toml",
        "Manifest.toml",
    }
    side_input_exts = (
        ".py",
        ".jl",
        ".r",
        ".R",
        ".js",
        ".csv",
        ".tsv",
        ".json",
        ".jsonl",
        ".yaml",
        ".yml",
        ".gz",
        ".zip",
        ".parquet",
        ".arrow",
        ".feather",
        ".bib",
        ".csl",
        ".tex",
        ".sty",
        ".cls",
        ".lua",
        ".ejs",
        ".scss",
        ".css",
    )

    hf_ref_re = re.compile(
        r"(huggingface_hub|transformers|sentence_transformers|datasets|from_pretrained|hf_hub_download|snapshot_download|load_dataset|SentenceTransformer|pipeline\s*\()"
    )
    hf_hasher = hashlib.sha256()
    hf_hasher.update(f"arch={arch}\n".encode("utf-8"))
    for name in ("pyproject.toml", "uv.lock", "requirements.txt"):
        p = pathlib.Path(name)
        if p.is_file():
            hf_hasher.update(f"{name}={fast_file_digest(p)}\n".encode("utf-8"))

    matched_files: dict[str, str] = {}
    hf_code_refs: list[str] = []
    root = pathlib.Path(".")
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip_dirs)
        rel_dir = pathlib.Path(dirpath)
        parts = rel_dir.parts
        in_special_tree = bool(parts) and (
            parts[0] == "_extensions" or any(part in {"scripts", "data"} for part in parts)
        )
        for fn in sorted(filenames):
            if fn.endswith((".pyc", ".pyo")):
                continue
            p = rel_dir / fn
            if not p.is_file():
                continue
            rel_str = p.as_posix()
            include = (
                in_special_tree
                or rel_str in tracked_exact
                or (len(parts) == 0 and fn.startswith("_quarto") and fn.endswith((".yml", ".yaml")))
                or fn in {"_metadata.yml", "_metadata.yaml"}
                or fn.startswith("_")
                or fn.endswith(side_input_exts)
            )
            if include:
                matched_files[rel_str] = fast_file_digest(p)

            if (
                cache_hf == "true"
                and fn.endswith((".qmd", ".py"))
                and p.stat().st_size <= 2 * 1024 * 1024
            ):
                txt = p.read_text(encoding="utf-8", errors="ignore")
                for line in txt.splitlines():
                    if hf_ref_re.search(line):
                        hf_code_refs.append(f"{rel_str}:{line.strip()}")

    for ref_line in hf_code_refs:
        hf_hasher.update(f"{ref_line}\n".encode("utf-8"))
    hf_key = hf_hasher.hexdigest()[:24]

    if pathlib.Path("_freeze").is_dir():
        try:
            tracked_freeze = subprocess.run(
                ["git", "ls-files", "-z", "--", "_freeze"],
                capture_output=True,
                check=False,
            ).stdout.split(b"\0")
            for raw_p in sorted(tracked_freeze):
                if raw_p:
                    fp = pathlib.Path(raw_p.decode("utf-8", errors="ignore"))
                    if fp.is_file():
                        matched_files[fp.as_posix()] = fast_file_digest(fp)
        except OSError:
            pass

    freeze_hasher = hashlib.sha256()
    freeze_hasher.update(
        f"arch={arch}\nprofile={profile}\nargs={quarto_args}\nquarto={quarto_ver}\njulia={julia_ver}\n".encode(
            "utf-8"
        )
    )
    for rel_str in sorted(matched_files):
        freeze_hasher.update(f"{rel_str}={matched_files[rel_str]}\n".encode("utf-8"))
    freeze_key = freeze_hasher.hexdigest()[:24]

    out_path = os.environ["GITHUB_OUTPUT"]
    with open(out_path, "a", encoding="utf-8") as out:
        out.write(f"quarto_version={quarto_ver}\n")
        out.write(f"julia_version={julia_ver}\n")
        out.write(f"use_freezer={use_freezer}\n")
        out.write(f"free_disk_space={free_disk}\n")
        out.write(f"cache_huggingface={cache_hf}\n")
        out.write(f"tinytex_key={tinytex_key}\n")
        out.write(f"playwright_key={playwright_key}\n")
        out.write(f"hf_key={hf_key}\n")
        out.write(f"freeze_key={freeze_key}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
