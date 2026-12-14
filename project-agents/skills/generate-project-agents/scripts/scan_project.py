#!/usr/bin/env python3
"""Scan a repository, folder or multi-repo workspace and report what the agent team should know.

Usage:
    python scan_project.py [ROOT] [--out FILE] [--max-depth N] [--max-files N]

Prints JSON to stdout, or writes it as UTF-8 to FILE with --out (use --out on Windows PowerShell,
where ">" redirection changes the encoding). Standard library only; Windows, macOS and Linux.
"""
from __future__ import annotations

import argparse
import glob as globlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

IGNORED_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "target", "build", "dist", "out", ".next", ".nuxt",
    ".gradle", ".idea", ".vscode", "__pycache__", ".venv", "venv", "env", ".tox", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", "vendor", "coverage", ".terraform", "bin", "obj", ".cache",
    ".angular", ".svelte-kit", "storybook-static", ".turbo", ".parcel-cache",
}

# manifest file -> ecosystem
MANIFESTS = {
    "pom.xml": "jvm", "build.gradle": "jvm", "build.gradle.kts": "jvm",
    "package.json": "node",
    "pyproject.toml": "python", "requirements.txt": "python", "Pipfile": "python", "setup.py": "python",
    "go.mod": "go", "Cargo.toml": "rust", "composer.json": "php", "Gemfile": "ruby",
}
DOTNET_EXTS = (".csproj", ".fsproj", ".sln")

EXT_LANG = {
    ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin", ".scala": "Scala", ".groovy": "Groovy",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".jsx": "JavaScript",
    ".mjs": "JavaScript", ".cjs": "JavaScript", ".vue": "Vue", ".svelte": "Svelte",
    ".py": "Python", ".go": "Go", ".rs": "Rust", ".php": "PHP", ".rb": "Ruby", ".cs": "C#",
    ".swift": "Swift", ".m": "Objective-C", ".dart": "Dart", ".c": "C", ".h": "C/C++ header",
    ".cpp": "C++", ".cc": "C++", ".sql": "SQL", ".sh": "Shell", ".ps1": "PowerShell",
    ".html": "HTML", ".css": "CSS", ".scss": "SCSS", ".less": "Less",
    ".tf": "Terraform", ".yml": "YAML", ".yaml": "YAML",
}

# Text signatures are matched only inside manifests of their own ecosystem, as whole words
# (so "black" doesn't match "blackbox" and Python tools are never read out of a package.json).
TEXT_SIGNATURES = {
    "jvm": [
        ("spring-boot", "framework", "Spring Boot"), ("quarkus", "framework", "Quarkus"),
        ("micronaut", "framework", "Micronaut"), ("dropwizard", "framework", "Dropwizard"),
        ("junit-jupiter", "test", "JUnit 5"), ("<artifactid>junit</artifactid>", "test", "JUnit 4"),
        ("junit:junit", "test", "JUnit 4"), ("testng", "test", "TestNG"), ("mockito", "test", "Mockito"),
        ("assertj", "test", "AssertJ"), ("testcontainers", "test", "Testcontainers"),
        ("rest-assured", "test", "REST Assured"), ("flyway", "migrations", "Flyway"),
        ("liquibase", "migrations", "Liquibase"), ("hibernate", "data", "Hibernate/JPA"),
        ("spring-boot-starter-data-jpa", "data", "Spring Data JPA"), ("lombok", "library", "Lombok"),
        ("mapstruct", "library", "MapStruct"), ("spotless", "lint", "Spotless"),
        ("checkstyle", "lint", "Checkstyle"), ("pmd", "lint", "PMD"), ("spotbugs", "lint", "SpotBugs"),
        ("dependency-check", "security", "OWASP Dependency-Check"), ("jacoco", "coverage", "JaCoCo"),
        ("springdoc", "api", "springdoc-openapi"), ("openapi-generator", "api", "OpenAPI Generator"),
        ("spring-boot-starter-security", "security", "Spring Security"),
        ("spring-security", "security", "Spring Security"),
        ("sentry", "errors", "Sentry"), ("bugsnag", "errors", "Bugsnag"), ("rollbar", "errors", "Rollbar"),
    ],
    "python": [
        ("django", "framework", "Django"), ("fastapi", "framework", "FastAPI"), ("flask", "framework", "Flask"),
        ("pytest", "test", "pytest"), ("alembic", "migrations", "Alembic"), ("sqlalchemy", "data", "SQLAlchemy"),
        ("ruff", "lint", "Ruff"), ("black", "lint", "Black"), ("mypy", "lint", "mypy"),
        ("pip-audit", "security", "pip-audit"), ("sentry-sdk", "errors", "Sentry"),
        ("bugsnag", "errors", "Bugsnag"), ("rollbar", "errors", "Rollbar"),
    ],
    "php": [
        ("laravel/framework", "framework", "Laravel"), ("symfony/", "framework", "Symfony"),
        ("phpunit", "test", "PHPUnit"), ("pestphp", "test", "Pest"), ("phpstan", "lint", "PHPStan"),
        ("doctrine/migrations", "migrations", "Doctrine Migrations"), ("sentry", "errors", "Sentry"),
    ],
    "ruby": [
        ("rails", "framework", "Rails"), ("rspec", "test", "RSpec"), ("rubocop", "lint", "RuboCop"),
        ("sentry-ruby", "errors", "Sentry"),
    ],
    "dotnet": [
        ("microsoft.aspnetcore", "framework", "ASP.NET Core"), ("microsoft.net.sdk.web", "framework", "ASP.NET Core"),
        ("xunit", "test", "xUnit"), ("nunit", "test", "NUnit"), ("mstest", "test", "MSTest"),
        ("microsoft.entityframeworkcore", "data", "EF Core"), ("sentry", "errors", "Sentry"),
    ],
    "go": [
        ("github.com/gin-gonic/gin", "framework", "Gin"), ("github.com/labstack/echo", "framework", "Echo"),
        ("github.com/stretchr/testify", "test", "testify"), ("github.com/getsentry/sentry-go", "errors", "Sentry"),
    ],
    "rust": [
        ("actix-web", "framework", "Actix Web"), ("axum", "framework", "Axum"), ("sqlx", "data", "SQLx"),
    ],
}

# Node: matched against the dependency *names* in package.json. A name ending in "/" is a scope prefix.
NODE_SIGNATURES = [
    ("react", "framework", "React"), ("next", "framework", "Next.js"), ("vue", "framework", "Vue"),
    ("nuxt", "framework", "Nuxt"), ("@angular/core", "framework", "Angular"), ("svelte", "framework", "Svelte"),
    ("express", "framework", "Express"), ("@nestjs/core", "framework", "NestJS"), ("fastify", "framework", "Fastify"),
    ("vite", "build", "Vite"), ("webpack", "build", "webpack"), ("typescript", "language", "TypeScript"),
    ("jest", "test", "Jest"), ("vitest", "test", "Vitest"), ("mocha", "test", "Mocha"),
    ("@playwright/test", "test", "Playwright"), ("cypress", "test", "Cypress"),
    ("@testing-library/", "test", "Testing Library"), ("karma", "test", "Karma"),
    ("eslint", "lint", "ESLint"), ("prettier", "lint", "Prettier"), ("@biomejs/biome", "lint", "Biome"),
    ("prisma", "migrations", "Prisma"), ("typeorm", "data", "TypeORM"), ("sequelize", "data", "Sequelize"),
    ("knex", "migrations", "Knex"), ("graphql", "api", "GraphQL"),
    ("openapi-typescript", "api", "OpenAPI client generation"), ("@openapitools/openapi-generator-cli", "api", "OpenAPI client generation"),
    ("orval", "api", "OpenAPI client generation"), ("@hey-api/openapi-ts", "api", "OpenAPI client generation"),
    ("@sentry/", "errors", "Sentry"), ("@bugsnag/", "errors", "Bugsnag"), ("rollbar", "errors", "Rollbar"),
]

CI_FILES = {
    ".gitlab-ci.yml": "GitLab CI", "Jenkinsfile": "Jenkins", "azure-pipelines.yml": "Azure Pipelines",
    "bitbucket-pipelines.yml": "Bitbucket Pipelines", ".travis.yml": "Travis CI",
}

API_SPEC_RE = re.compile(r"^(openapi|swagger)[\w.-]*\.(ya?ml|json)$|\.(graphql|gql|proto)$", re.I)
MIGRATION_DIR_RE = re.compile(
    r"(^|/)(db/migration|migrations|alembic/versions|prisma/migrations|database/migrations)$")


def read_text(path: Path, limit: int = 400_000) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def safe_iterdir(path: Path):
    try:
        return list(path.iterdir())
    except OSError:
        return []


def display_path(p: Path, root: Path) -> str:
    """Path relative to root with forward slashes; '../x' when p is outside root."""
    if p == root:
        return "."
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        try:
            return Path(os.path.relpath(p, root)).as_posix()
        except ValueError:  # different drive on Windows
            return p.as_posix()


def is_inside(p: Path, root: Path) -> bool:
    return p == root or root in p.parents


def is_project_dir(path: Path) -> bool:
    if (path / ".git").exists():
        return True
    if any((path / m).exists() for m in MANIFESTS):
        return True
    return any(p.suffix in DOTNET_EXTS for p in safe_iterdir(path))


def word_match(key: str, text: str) -> bool:
    pat = re.escape(key)
    if key[0].isalnum():
        pat = r"(?<![A-Za-z0-9_])" + pat
    if key[-1].isalnum():
        pat += r"(?![A-Za-z0-9_])"
    return re.search(pat, text) is not None


def declared_modules(proj: Path) -> set[Path]:
    """Directories a build tool declares as modules of this project (Maven modules, Gradle includes,
    npm/yarn/pnpm workspaces, Cargo workspace members). They belong to the project, not next to it."""
    mods: set[Path] = set()
    pom = proj / "pom.xml"
    if pom.exists():
        for m in re.findall(r"<module>\s*([^<\s]+)\s*</module>", read_text(pom)):
            mods.add((proj / m).resolve())
    for name in ("settings.gradle", "settings.gradle.kts"):
        f = proj / name
        if f.exists():
            for line in read_text(f).splitlines():
                if re.match(r"\s*include\b", line):
                    for m in re.findall(r"""['"]:?([^'"]+)['"]""", line):
                        mods.add((proj / m.replace(":", "/")).resolve())
    patterns: list[str] = []
    pkg = proj / "package.json"
    if pkg.exists():
        try:
            ws = json.loads(read_text(pkg)).get("workspaces")
        except ValueError:
            ws = None
        if isinstance(ws, dict):
            ws = ws.get("packages")
        if isinstance(ws, list):
            patterns += [w for w in ws if isinstance(w, str)]
    pnpm = proj / "pnpm-workspace.yaml"
    if pnpm.exists():
        patterns += re.findall(r"""^\s*-\s*['"]?([^'"#\n]+?)['"]?\s*$""", read_text(pnpm), flags=re.M)
    cargo = proj / "Cargo.toml"
    if cargo.exists():
        m = re.search(r"members\s*=\s*\[(.*?)\]", read_text(cargo), flags=re.S)
        if m:
            patterns += re.findall(r"""['"]([^'"]+)['"]""", m.group(1))
    for pat in patterns:
        if pat.startswith("!"):
            continue
        for hit in globlib.glob(str(proj / pat)):
            if os.path.isdir(hit):
                mods.add(Path(hit).resolve())
    return mods


def find_child_projects(root: Path, max_depth: int) -> tuple[list[Path], dict[Path, list[Path]]]:
    """Projects below root (not root itself) and, per owning project, the module dirs folded into it."""
    found: list[Path] = []
    owners: dict[Path, set[Path]] = {}
    if is_project_dir(root):
        owners[root] = declared_modules(root)
    folded: dict[Path, list[Path]] = {}

    def owner_of(child: Path):
        rc = child.resolve()
        for owner, mods in owners.items():
            if any(rc == m or m in rc.parents for m in mods):
                return owner
        return None

    def walk(d: Path, depth: int):
        if depth > max_depth:
            return
        for child in sorted(safe_iterdir(d)):
            if not child.is_dir() or child.name in IGNORED_DIRS or child.name.startswith("."):
                continue
            if is_project_dir(child):
                has_git = (child / ".git").exists()
                owner = None if has_git else owner_of(child)
                if owner is not None:
                    folded.setdefault(owner, []).append(child)
                    walk(child, depth + 1)
                    continue
                found.append(child)
                owners[child] = declared_modules(child)
                if has_git:
                    continue  # its own repo is scanned separately
            walk(child, depth + 1)

    walk(root, 1)
    return found, folded


def workspace_files(root: Path) -> tuple[list[str], list[Path]]:
    names: list[str] = []
    folders: list[Path] = []
    for f in sorted(root.glob("*.code-workspace")):
        names.append(f.name)
        text = read_text(f)
        text = re.sub(r"^\s*//.*$", "", text, flags=re.M)   # JSON-with-comments
        text = re.sub(r",(\s*[}\]])", r"\1", text)           # trailing commas
        try:
            data = json.loads(text)
        except ValueError:
            continue
        for entry in data.get("folders", []):
            p = entry.get("path") if isinstance(entry, dict) else None
            if p:
                resolved = (root / p).resolve()
                if resolved not in folders:
                    folders.append(resolved)
    return names, folders


TRACKER_RE = re.compile(r"\b(jira|github issues|gitlab issues|linear|youtrack|azure boards|redmine|trello)\b", re.I)


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def project_name(proj: Path) -> str:
    """The name the project gives itself (manifest), falling back to the folder name."""
    pkg = proj / "package.json"
    if pkg.exists():
        try:
            n = json.loads(read_text(pkg)).get("name")
            if isinstance(n, str) and n.strip():
                return n.split("/")[-1]
        except ValueError:
            pass
    py = proj / "pyproject.toml"
    if py.exists():
        m = re.search(r"^\[(?:project|tool\.poetry)\][^\[]*?^name\s*=\s*[\"']([^\"']+)", read_text(py), flags=re.M | re.S)
        if m:
            return m.group(1)
    pom = proj / "pom.xml"
    if pom.exists():
        text = re.sub(r"<parent>.*?</parent>", "", read_text(pom), flags=re.S)
        m = re.search(r"<artifactId>\s*([^<\s]+)\s*</artifactId>", text)
        if m:
            return m.group(1)
    for f in sorted(proj.glob("*.code-workspace")):
        return f.stem
    return proj.name


def ci_commands(proj: Path) -> list[str]:
    """Shell commands found in CI files: the commands the project really runs. Heuristic line parser."""
    files = [proj / n for n in (".gitlab-ci.yml", "azure-pipelines.yml", "bitbucket-pipelines.yml", ".travis.yml")]
    wf = proj / ".github" / "workflows"
    if wf.is_dir():
        files += sorted(wf.glob("*.y*ml"))
    files.append(proj / ".circleci" / "config.yml")
    cmds: list[str] = []
    for f in files:
        if not f.is_file():
            continue
        in_script, indent = False, 0
        for line in read_text(f).splitlines():
            stripped = line.strip()
            cur = len(line) - len(line.lstrip())
            m = re.match(r"^-?\s*(run|script|bash|pwsh|powershell)\s*:\s*(.+)$", stripped)
            if m and m.group(2) not in ("|", ">", "|-", ">-"):
                cmds.append(m.group(2).strip().strip("'\""))
                in_script = False
                continue
            if re.match(r"^-?\s*(run|script|before_script|after_script|bash|pwsh|powershell)\s*:\s*[|>]?-?\s*$", stripped):
                in_script, indent = True, cur
                continue
            if in_script:
                if not stripped:
                    continue
                if cur <= indent and not stripped.startswith("- "):
                    in_script = False
                    continue
                cmd = stripped[2:] if stripped.startswith("- ") else stripped
                if cmd and not cmd.startswith("#"):
                    cmds.append(cmd.strip().strip("'\""))
    seen, out = set(), []
    for c in cmds:
        if c not in seen and len(c) < 200:
            seen.add(c)
            out.append(c)
    return out[:30]


def guess_commands(proj: Path, info: dict) -> dict:
    cmds: dict[str, str] = {}
    win = os.name == "nt"
    signals = info["signals"]
    if (proj / "pom.xml").exists():
        wrapper = (proj / "mvnw").exists() or (proj / "mvnw.cmd").exists()
        mvn = ("mvnw.cmd" if win else "./mvnw") if wrapper else "mvn"
        cmds.update(build=f"{mvn} -q package -DskipTests", test=f"{mvn} test")
        if "Spotless" in signals.get("lint", []):
            cmds["lint"] = f"{mvn} spotless:check"
    elif (proj / "build.gradle").exists() or (proj / "build.gradle.kts").exists():
        wrapper = (proj / "gradlew").exists() or (proj / "gradlew.bat").exists()
        gw = ("gradlew.bat" if win else "./gradlew") if wrapper else "gradle"
        cmds.update(build=f"{gw} assemble", test=f"{gw} test")
    pkg = proj / "package.json"
    if pkg.exists():
        pm = info.get("package_manager") or "npm"
        try:
            scripts = json.loads(read_text(pkg)).get("scripts", {}) or {}
        except ValueError:
            scripts = {}
        for key in ("build", "test", "lint", "typecheck", "e2e"):
            if key in scripts:
                if pm == "npm":
                    cmds.setdefault(key, "npm test" if key == "test" else f"npm run {key}")
                else:
                    cmds.setdefault(key, f"{pm} {key}")
    runner = {"uv": "uv run ", "poetry": "poetry run "}.get(info.get("python_tool"), "")
    if "pytest" in signals.get("test", []):
        cmds.setdefault("test", f"{runner}pytest")
    if "Ruff" in signals.get("lint", []):
        cmds.setdefault("lint", f"{runner}ruff check .")
    if "mypy" in signals.get("lint", []):
        cmds.setdefault("typecheck", f"{runner}mypy .")
    if "pip-audit" in signals.get("security", []):
        cmds.setdefault("audit", f"{runner}pip-audit")
    if (proj / "go.mod").exists():
        cmds.setdefault("build", "go build ./...")
        cmds.setdefault("test", "go test ./...")
    if (proj / "Cargo.toml").exists():
        cmds.setdefault("build", "cargo build")
        cmds.setdefault("test", "cargo test")
    if (proj / "composer.json").exists() and "PHPUnit" in signals.get("test", []):
        cmds.setdefault("test", "vendor/bin/phpunit")
    if info.get("dotnet"):
        cmds.setdefault("build", "dotnet build")
        cmds.setdefault("test", "dotnet test")
    return cmds


def scan_project(proj: Path, root: Path, skip: set[Path], max_files: int, modules: list[Path] = ()) -> dict:
    info: dict = {
        "name": project_name(proj),
        "slug": slugify(project_name(proj)) or slugify(proj.name),
        "folder": proj.name,
        "path": display_path(proj, root),
        "outside_root": not is_inside(proj, root),
        "is_git_repo": (proj / ".git").exists(),
        "modules": sorted(display_path(m, proj) for m in modules),
        "manifests": [], "languages": {}, "signals": {}, "package_manager": None,
        "ci": [], "containers": [], "api_specs": [], "migration_dirs": [], "docs": [],
        "claude": {}, "file_count": 0, "truncated": False,
    }

    langs: Counter = Counter()
    eco_texts: dict[str, list[str]] = {}
    node_deps: set[str] = set()
    files_seen = 0

    def rel_file(rel: str, fn: str) -> str:
        return fn if rel == "." else f"{rel}/{fn}"

    for dirpath, dirnames, filenames in os.walk(proj):
        d = Path(dirpath)
        dirnames[:] = [
            n for n in dirnames
            if n not in IGNORED_DIRS and (d / n).resolve() not in skip
            and not (n.startswith(".") and n not in (".github", ".claude", ".gitlab", ".circleci"))
        ]
        rel = d.relative_to(proj).as_posix()
        if MIGRATION_DIR_RE.search(rel.lower()):
            info["migration_dirs"].append(rel)
        for fn in filenames:
            files_seen += 1
            if files_seen > max_files:
                info["truncated"] = True
                break
            p = d / fn
            ext = p.suffix.lower()
            if ext in EXT_LANG:
                langs[EXT_LANG[ext]] += 1
            eco = MANIFESTS.get(fn) or ("dotnet" if ext in (".csproj", ".fsproj") else None)
            if eco:
                info["manifests"].append(rel_file(rel, fn))
                if eco == "dotnet":
                    info["dotnet"] = True
                if eco == "node":
                    try:
                        data = json.loads(read_text(p))
                    except ValueError:
                        data = {}
                    for sect in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                        deps = data.get(sect) if isinstance(data, dict) else None
                        if isinstance(deps, dict):
                            node_deps.update(k.lower() for k in deps)
                elif len(eco_texts.setdefault(eco, [])) < 60:
                    eco_texts[eco].append(read_text(p).lower())
            if API_SPEC_RE.search(fn):
                info["api_specs"].append(rel_file(rel, fn))
            if fn in ("Dockerfile", "Containerfile") or fn.startswith(("docker-compose", "compose.")):
                info["containers"].append(rel_file(rel, fn))
            if fn == "Chart.yaml":
                info["containers"].append(f"helm:{rel}")
            if fn == "mkdocs.yml" or fn.startswith("docusaurus.config"):
                info["docs"].append(rel_file(rel, fn))
        if info["truncated"]:
            break

    info["file_count"] = files_seen
    info["languages"] = dict(langs.most_common(8))

    signals: dict[str, list[str]] = {}

    def add(cat: str, label: str):
        if label not in signals.setdefault(cat, []):
            signals[cat].append(label)

    for eco, texts in eco_texts.items():
        joined = "\n".join(texts)
        for key, cat, label in TEXT_SIGNATURES.get(eco, []):
            if word_match(key, joined):
                add(cat, label)
    for key, cat, label in NODE_SIGNATURES:
        if any(dep.startswith(key) if key.endswith("/") else dep == key for dep in node_deps):
            add(cat, label)
    info["signals"] = signals

    for lock, pm in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lockb", "bun"), ("package-lock.json", "npm")):
        if (proj / lock).exists():
            info["package_manager"] = pm
            break
    if info["package_manager"] is None and (proj / "package.json").exists():
        info["package_manager"] = "npm"
    if (proj / "poetry.lock").exists():
        info["python_tool"] = "poetry"
    elif (proj / "uv.lock").exists():
        info["python_tool"] = "uv"

    for fn, label in CI_FILES.items():
        if (proj / fn).exists():
            info["ci"].append(label)
    if (proj / ".github" / "workflows").is_dir():
        info["ci"].append("GitHub Actions")
    if (proj / ".circleci").is_dir():
        info["ci"].append("CircleCI")
    if (proj / "docs").is_dir():
        info["docs"].append("docs/")

    agents_dir = proj / ".claude" / "agents"
    skills_dir = proj / ".claude" / "skills"
    claude_md = proj / "CLAUDE.md"
    info["claude"] = {
        "CLAUDE.md": claude_md.exists(),
        "AGENTS.md": (proj / "AGENTS.md").exists(),
        "agents": sorted(p.stem for p in agents_dir.rglob("*.md")) if agents_dir.is_dir() else [],
        "skills": sorted(p.parent.name for p in skills_dir.glob("*/SKILL.md")) if skills_dir.is_dir() else [],
        "has_managed_block": claude_md.exists() and "BEGIN generate-project-agents" in read_text(claude_md),
        "manifest": (proj / ".claude" / "generate-project-agents.json").exists(),
    }
    info["commands_guess"] = guess_commands(proj, info)
    info["ci_commands"] = ci_commands(proj)
    pkg = proj / "package.json"
    if pkg.exists():
        try:
            scripts = json.loads(read_text(pkg)).get("scripts") or {}
            info["package_scripts"] = {k: str(v)[:120] for k, v in list(scripts.items())[:30]}
        except (ValueError, AttributeError):
            pass
    readmes = [p.name for p in safe_iterdir(proj) if p.is_file() and p.name.lower().startswith("readme")]
    info["readme"] = sorted(readmes)
    hints: list[str] = []
    for fn in readmes + ["CLAUDE.md", "CONTRIBUTING.md"]:
        for line in read_text(proj / fn, 60_000).splitlines():
            if TRACKER_RE.search(line) and len(hints) < 3:
                hints.append(f"{fn}: {line.strip()[:160]}")
    info["issue_tracker_hints"] = hints

    for key in ("manifests", "api_specs", "containers", "migration_dirs", "docs", "modules"):
        info[key] = info[key][:25]
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", nargs="?", default=".")
    ap.add_argument("--out", help="write the JSON to this file (UTF-8) instead of stdout")
    ap.add_argument("--max-depth", type=int, default=3, help="how deep to look for sub-projects (default 3)")
    ap.add_argument("--max-files", type=int, default=50_000, help="file cap per project (default 50000)")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(json.dumps({"error": f"not a directory: {root}"}))
        return 1

    ws_names, ws_listed = workspace_files(root)
    ws_folders = [f for f in ws_listed if f.is_dir() and f != root]
    ws_missing = [display_path(f, root) for f in ws_listed if not f.is_dir()]
    children, folded = find_child_projects(root, args.max_depth)
    child_repos = [c for c in children if (c / ".git").exists()]
    root_is_git = (root / ".git").exists()

    if ws_folders:
        mode, reason = "workspace", "a .code-workspace file lists the folders"
        projects = ws_folders
    elif len(child_repos) >= 2:
        mode, reason = "workspace", f"found {len(child_repos)} git repositories below the root"
        projects = child_repos + [c for c in children
                                  if c not in child_repos and not any(r in c.parents for r in child_repos)]
    elif not root_is_git and len(children) >= 2:
        mode, reason = "workspace", f"root is not a git repo and contains {len(children)} projects"
        projects = [c for c in children if not any(o != c and o in c.parents for o in children)]
    elif len(children) >= 2:
        mode, reason = "monorepo", f"one git repo containing {len(children)} independent sub-projects"
        projects = [root] + children
    else:
        mode, reason = "single", "one project at the root"
        if folded.get(root):
            reason += f" with {len(folded[root])} build modules"
        projects = [root]

    results = []
    if mode == "workspace":
        inner = {p.resolve() for p in projects if is_inside(p, root)} | {c.resolve() for c in children}
        r = scan_project(root, root, inner, args.max_files)
        r["role"] = "workspace-root"
        results.append(r)
        for p in projects:
            r = scan_project(p, root, set(), args.max_files, folded.get(p, []))
            r["role"] = "repo"
            results.append(r)
    else:
        skip = {p.resolve() for p in projects if p != root}
        for p in projects:
            r = scan_project(p, root, skip if p == root else set(), args.max_files, folded.get(p, []))
            r["role"] = "root" if p == root else "sub-project"
            results.append(r)

    out = {"root": str(root), "mode": mode, "mode_reason": reason}
    if mode == "workspace":
        outside = [r["path"] for r in results if r.get("outside_root")]
        out["workspace"] = {
            "root_is_git_repo": root_is_git,
            "code_workspace_files": ws_names,
            "folders_outside_root": outside,
            "folders_not_found": ws_missing,
            # Claude Code loads .claude/agents and .claude/skills from the start directory up to the
            # repository root only. Agents in the workspace root are therefore invisible to a session
            # started inside one of the repos, and are not version-controlled if the root is not a repo.
            "root_agents_visible_from_repos": False,
            "root_agents_version_controlled": root_is_git,
        }
    out["projects"] = results

    text = json.dumps(out, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Scan written to {args.out} ({mode}, {len(results)} project entries)")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
