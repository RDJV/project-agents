#!/usr/bin/env python3
"""Scan a repository, folder or multi-repo workspace and report what the agent team should know.

Usage:
    python scan_project.py [ROOT] [--out FILE|auto] [--max-depth N] [--max-files N]
    python scan_project.py [ROOT] --commands      # only print ready-to-copy commands for this machine

Prints JSON to stdout, or writes it as UTF-8 to FILE with --out (use --out on Windows PowerShell,
where ">" redirection changes the encoding). "--out auto" picks a file in the system temp directory
and prints its path. Paths may be given in any shell style (C:/x, /c/x or with backslashes). The scan reads only;
it never changes the project. Standard library only; Windows, macOS and Linux.
"""
from __future__ import annotations

import argparse
import glob as globlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest as manifest_mod  # noqa: E402
from _paths import (claude_code_version, command_lines, norm_path, print_commands, temp_file,  # noqa: E402
                    utf8_stdio)
from _secrets import masked, secret_leads  # noqa: E402
from validate_agents import as_list, parse_frontmatter  # noqa: E402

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
        ("jmh-core", "performance", "JMH"), ("gatling", "performance", "Gatling"),
    ],
    "python": [
        ("django", "framework", "Django"), ("fastapi", "framework", "FastAPI"), ("flask", "framework", "Flask"),
        ("pytest", "test", "pytest"), ("alembic", "migrations", "Alembic"), ("sqlalchemy", "data", "SQLAlchemy"),
        ("ruff", "lint", "Ruff"), ("black", "lint", "Black"), ("mypy", "lint", "mypy"),
        ("pip-audit", "security", "pip-audit"), ("sentry-sdk", "errors", "Sentry"),
        ("bugsnag", "errors", "Bugsnag"), ("rollbar", "errors", "Rollbar"),
        ("pytest-benchmark", "performance", "pytest-benchmark"), ("locust", "performance", "Locust"),
    ],
    "php": [
        ("laravel/framework", "framework", "Laravel"), ("symfony/", "framework", "Symfony"),
        ("phpunit", "test", "PHPUnit"), ("pestphp", "test", "Pest"), ("phpstan", "lint", "PHPStan"),
        ("doctrine/migrations", "migrations", "Doctrine Migrations"), ("sentry", "errors", "Sentry"),
        ("phpbench", "performance", "PHPBench"),
    ],
    "ruby": [
        ("rails", "framework", "Rails"), ("rspec", "test", "RSpec"), ("rubocop", "lint", "RuboCop"),
        ("sentry-ruby", "errors", "Sentry"), ("benchmark-ips", "performance", "benchmark-ips"),
    ],
    "dotnet": [
        ("microsoft.aspnetcore", "framework", "ASP.NET Core"), ("microsoft.net.sdk.web", "framework", "ASP.NET Core"),
        ("xunit", "test", "xUnit"), ("nunit", "test", "NUnit"), ("mstest", "test", "MSTest"),
        ("microsoft.entityframeworkcore", "data", "EF Core"), ("sentry", "errors", "Sentry"),
        ("benchmarkdotnet", "performance", "BenchmarkDotNet"),
    ],
    "go": [
        ("github.com/gin-gonic/gin", "framework", "Gin"), ("github.com/labstack/echo", "framework", "Echo"),
        ("github.com/stretchr/testify", "test", "testify"), ("github.com/getsentry/sentry-go", "errors", "Sentry"),
    ],
    "rust": [
        ("actix-web", "framework", "Actix Web"), ("axum", "framework", "Axum"), ("sqlx", "data", "SQLx"),
        ("criterion", "performance", "Criterion"),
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
    ("knex", "migrations", "Knex"), ("drizzle-orm", "data", "Drizzle ORM"),
    ("drizzle-kit", "migrations", "Drizzle Kit"), ("graphql", "api", "GraphQL"),
    ("openapi-typescript", "api", "OpenAPI client generation"), ("@openapitools/openapi-generator-cli", "api", "OpenAPI client generation"),
    ("orval", "api", "OpenAPI client generation"), ("@hey-api/openapi-ts", "api", "OpenAPI client generation"),
    ("@sentry/", "errors", "Sentry"), ("@bugsnag/", "errors", "Bugsnag"), ("rollbar", "errors", "Rollbar"),
    ("k6", "performance", "k6"), ("@types/k6", "performance", "k6"), ("autocannon", "performance", "autocannon"), ("tinybench", "performance", "Tinybench"),
    ("benchmark", "performance", "Benchmark.js"), ("artillery", "performance", "Artillery"),
    ("@lhci/cli", "performance", "Lighthouse CI"), ("lighthouse", "performance", "Lighthouse"),
]

CI_FILES = {
    ".gitlab-ci.yml": "GitLab CI", "Jenkinsfile": "Jenkins", "azure-pipelines.yml": "Azure Pipelines",
    "bitbucket-pipelines.yml": "Bitbucket Pipelines", ".travis.yml": "Travis CI",
}

# Infrastructure config, by path: (tool, pattern). Leads, as every signal is.
INFRA_FILES = (
    ("Docker Compose", re.compile(r"(^|/)(docker-)?compose(\.[\w-]+)*\.ya?ml$", re.I)),
    ("nginx", re.compile(r"(^|/)nginx[\w.-]*\.conf(\.template)?$"
                         r"|(^|/)(nginx|conf\.d|sites-available|sites-enabled)/(.*/)?[^/]+\.conf(\.template)?$", re.I)),
    ("Caddy", re.compile(r"(^|/)Caddyfile[^/]*$|\.caddyfile$", re.I)),
    ("Traefik", re.compile(r"(^|/)traefik[\w-]*\.(ya?ml|toml)$|(^|/)traefik/(.*/)?[^/]+\.(ya?ml|toml)$", re.I)),
    ("HAProxy", re.compile(r"(^|/)haproxy[\w.-]*\.cfg$", re.I)),
)
COMPOSE_DEFAULTS = ("compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml")
# Languages that configure or glue; a repository with only these has no application code.
CONFIG_LANGS = {"YAML", "Shell", "PowerShell", "Terraform"}

API_SPEC_RE = re.compile(r"^(openapi|swagger)[\w.-]*\.(ya?ml|json)$|\.(graphql|gql|proto)$", re.I)
MIGRATION_DIR_RE = re.compile(
    r"(^|/)(db/migration|db/migrate|db/changelog|migrations|alembic/versions|prisma/migrations|database/migrations)$")
# Directories that only a tool config can point at (drizzle writes to ./drizzle by default).
MIGRATION_CONFIGS = (
    # (file name test, tool, regex for the directory inside the config, default directory, suffix)
    (lambda fn: fn.startswith("drizzle.config."), "Drizzle Kit", r"""\bout\s*:\s*['"`]([^'"`]+)""", "drizzle", ""),
    (lambda fn: fn.startswith("knexfile."), "Knex", r"""directory\s*:\s*['"`]([^'"`]+)""", "migrations", ""),
    (lambda fn: fn == "alembic.ini", "Alembic", r"^script_location\s*=\s*(?:%\(here\)s/)?(\S+)", "alembic", "versions"),
    (lambda fn: fn in ("flyway.conf", "flyway.toml"), "Flyway", r"filesystem:([^,\s\"'\]]+)", "sql", ""),
    (lambda fn: fn == "schema.prisma", "Prisma", None, "migrations", ""),
    (lambda fn: fn == "liquibase.properties", "Liquibase", r"^changeLogFile\s*[=:]\s*(\S+)/[^/\s]+$", "db/changelog", ""),
)
MIGRATION_DIR_TOOLS = (
    ("prisma/migrations", "Prisma"), ("alembic/versions", "Alembic"), ("db/migration", "Flyway"),
    ("db/migrate", "Rails"), ("db/changelog", "Liquibase"), ("database/migrations", "Laravel"),
)
MIGRATION_EXTS = {".sql", ".py", ".ts", ".js", ".mjs", ".cjs", ".rb", ".php", ".cs", ".xml", ".yaml", ".yml", ".kt", ".java", ".go"}
MIGRATION_NOT = {"__init__.py", "env.py", "migration_lock.toml"}

TEST_FILE_RE = re.compile(
    r"(^|/)(tests?|__tests__|specs?|e2e)/|\.(test|spec)\.[cm]?[jt]sx?$|(^|/)test_[^/]+\.py$|_test\.(py|go)$"
    r"|Tests?\.(java|kt|cs)$|_spec\.rb$", re.I)
# Support code of browser tests (cypress/support, playwright/pages) that TEST_FILE_RE does not cover.
BROWSER_TEST_DIR_RE = re.compile(r"(^|/)(cypress|playwright)/", re.I)
PLAYWRIGHT_CONFIG_RE = re.compile(r"^playwright[\w.-]*\.config\.[cm]?[jt]s$", re.I)
# `workers: 1` for every run. `process.env.CI ? 1 : undefined` does not match on purpose: one worker in CI is
# what Playwright's documentation advises.
ONE_WORKER_RE = re.compile(r"""\bworkers\s*:\s*(['"]?)1\1\s*(?=[,}\r\n]|$)""")
ONE_WORKER_FLAG_RE = re.compile(r"\bplaywright\s+test\b[^&|;]*?\s(?:--workers[=\s]|-j[=\s]?)1(?!\S)")
# A wait for a fixed time; both tools advise against it. `cy.wait('@alias')` waits for a request and is fine.
FIXED_WAIT_RE = re.compile(r"\.(?:waitForTimeout|wait_for_timeout|WaitForTimeoutAsync)\s*\(|\bcy\.wait\(\s*\d")
TEST_GUIDE_RE = re.compile(
    r"(?:^|[-_ .])(?:testing|testen|testgids|teststrategie|testaanpak|testniveaus)(?:$|[-_ .])"
    r"|(?:^|[-_ .])tests?[-_ ](?:guide|guidelines?|strategy|levels?|conventions?|gids|strategie|aanpak|niveaus?)(?:$|[-_ .])",
    re.I)
TEST_README_RE = re.compile(r"(^|/)(tests?|e2e|cypress|playwright)/readme\.md$", re.I)
GUARD_RE = re.compile(r"\.claude(?:['\"`]\s*,\s*['\"`]|[/\\]{1,2})(agents|skills)|(CLAUDE\.md)")
# A guard is code: a test, or a check script. Prose that names the team files (a design document in a
# test folder) is not a lead.
GUARD_EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".java", ".kt", ".kts", ".scala", ".groovy",
              ".cs", ".go", ".rb", ".php", ".rs", ".swift", ".dart", ".sh", ".bash", ".ps1"}
GUARD_SCRIPT_RE = re.compile(r"(^|/)(scripts?|tools)/", re.I)
GUARD_KINDS = ("reads", "writes", "mention")   # strongest first: the order of the list and of the pick per file
GUARD_CAP = 15          # the size of the list; `reads` leads are all kept, up to GUARD_READS_CAP
GUARD_READS_CAP = 40
COMMENT_LINE_RE = re.compile(r"^\s*(//|#(?![\[!])|\*|/\*|--\s|<!--|\"\"\"|''')")
GUARD_WRITE_RE = re.compile(
    r"\b(write\w*|append\w*|mkdir\w*|mkdtemp\w*|makedirs|rm|rm_rf|rmtree|rmSync|rmdir\w*|unlink\w*|remove\w*"
    r"|delete\w*|copy\w*|cp|cpSync|touch|outputFile\w*|put_contents|create\w*|scaffold\w*|seed\w*)\s*\(", re.I)
# A path joined onto a temporary or fixture root is a fixture, whatever the call on the line is.
GUARD_TEMP_RE = re.compile(r"(?<![a-z])te?mp(?![a-z])|te?mp_?(?=dir|root|path|folder|repo|project)|fixture|sandbox"
                           r"|scratch", re.I)
GUARD_READ_RE = re.compile(
    r"\b(read\w*|readdir\w*|glob\w*|rglob|open|exists\w*|scandir|listdir|iterdir|walk\w*|l?stat\w*"
    r"|file_get_contents|load\w*|parse\w*|Path|join|resolve|get_?content\w*|cat)\s*\(|\bFiles\.\w+\(|\bfs\.\w+\(",
    re.I)
STRING_RE = re.compile(r"(['\"`])((?:(?!\1).)*)\1")
PATH_LITERAL_RE = re.compile(r"^[\w.$<>{}*\\/-]+$")

# Words that are frequent in one language and rare in the others; enough to tell prose languages apart.
STOPWORDS = {
    "en": "the and with this that are not from when you your must should before after each only which will does",
    "nl": "het een van voor met niet aan ook bij naar wordt zijn deze dit geen alleen moet altijd nooit elke maar worden wel nog",
    "de": "der das und ist nicht mit für auf dem eine auch wird werden nach nur immer keine wenn oder aber durch",
    "fr": "les est pas pour avec dans une qui sur cette toujours jamais doit chaque mais être vous sont",
    "es": "los las para con una por del este esta siempre nunca debe cada pero como más son",
}
STOPWORDS = {lang: set(words.split()) for lang, words in STOPWORDS.items()}
REPORT_PATH_RE = re.compile(r"""(?<![\w/.-])((?:[\w.-]+/)+[^\s`'"()|]*?(?:<[^>\s]+>|YYYY|\{[^}\s]+\})[^\s`'"()|]*\.md)""")
# `${TMPDIR:-/tmp}`: shell parameter expansion with a default. The default is the path that is meant.
SHELL_DEFAULT_RE = re.compile(r"\$\{\w+:?[-=]([^{}]*)\}")
VERSION_LINE_RE = re.compile(r"^\s*(?:[-*>]\s*)?[*_`]*(versie|version|versión|fassung)[*_`]*\s*:\s*(.+?)\s*$", re.I)
FINDING_ID_RE = re.compile(r"(?<![\w-])([A-Z]{1,2})1(?![\w-])")
# "P1–P4", "P1 to P4", "P1..P4", "P1/P2": a scale or a range, not the first id of a numbering.
ID_RANGE_AFTER = r"\s*(?:[–—/]|\.\.+|to|through|t/m|tot|bis|à|hasta)\s*%s[2-9]"
LANGUAGE_RULE_RE = re.compile(
    r"\b(english|engels|englisch|anglais|inglés|dutch|nederlands|niederländisch|néerlandais|german|duits|deutsch"
    r"|allemand|french|frans|français|französisch|spanish|spaans|español|spanisch|espagnol)\b", re.I)
# Text files under .claude/ that the team shares; *.local.* files are personal by design.
SHARED_TEXT_EXTS = {".md", ".json", ".sh", ".py", ".js", ".mjs", ".cjs", ".ts", ".yml", ".yaml", ".toml", ".txt",
                    ".ps1"}
HOME_PATH_RE = re.compile(
    r"(?:(?<![\w.-])/(?:Users|home)/|(?<![A-Za-z])[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}"
    r"|(?<![\w.-])/(?:mnt/|cygdrive/)?[a-z]/Users/)([\w.-]+)"
    # the same path as Claude Code writes it in the name of a project folder: separators become "-"
    r"|(?<![\w.-])(?:-Users-|-home-|[A-Za-z]--Users-)([A-Za-z0-9_.]+)(?=-)")
NOT_A_PERSON = {"user", "username", "users", "you", "me", "name", "yourname", "your-name", "your_name", "example",
                "shared", "public", "default", "runner", "runneradmin", "vscode", "node", "ubuntu", "root", "app",
                "circleci", "jenkins", "gitpod", "codespace", "vsts", "docker"}
# Files a team needs on every machine: the instruction files and the team's own files.
TEAM_PATHS = ("CLAUDE.md", "AGENTS.md", ".claude/CLAUDE.md", ".claude/rules", ".claude/agents", ".claude/skills")
IMPORT_RE = re.compile(r"(?<![\w`@/.])@((?:~/|\.{1,2}/)?[\w.-]+(?:/[\w.-]+)*\.[A-Za-z]{1,8})(?![\w/])")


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


def submodule_paths(root: Path) -> list[Path]:
    """The folders the root's .gitmodules declares as git submodules, inside the root."""
    out: list[Path] = []
    for m in re.finditer(r"^\s*path\s*=\s*(.+?)\s*$", read_text(root / ".gitmodules"), flags=re.M):
        p = (root / m.group(1)).resolve()
        if p != root.resolve() and is_inside(p, root.resolve()) and p not in out:
            out.append(p)
    return out


def with_submodules(projects: list[Path], submodules: list[Path]) -> list[Path]:
    """The projects of a workspace with its submodules added. A submodule no .code-workspace file lists
    is a project too. A listed folder that is no repository itself and holds submodules stands for those
    submodules; it stays in the list only when it is a project of its own (it has a manifest)."""
    out: list[Path] = []
    for p in projects:
        inner = [s for s in submodules if p in s.parents]
        if inner and not (p / ".git").exists() and not is_project_dir(p):
            continue
        if p not in out:
            out.append(p)
    return out + [s for s in submodules if s not in out]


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
    # A root often holds one general .code-workspace file and one per repository. A file named after a
    # folder it lists, or after a folder next to it, names that repository, not the root.
    stems = [f.stem for f in sorted(proj.glob("*.code-workspace"))]
    if stems:
        children = {slugify(p.name) for p in safe_iterdir(proj) if p.is_dir()}
        children |= {slugify(f.name) for f in workspace_files(proj)[1] if f != proj}
        own = [s for s in stems if slugify(s) == slugify(proj.name)] or [s for s in stems if slugify(s) not in children]
        if own:
            return own[0]
    return proj.name


def guard_kind(line: str, match: re.Match) -> str:
    """What a line that names the team files does with them: `reads` (a guard), `writes` (a fixture) or
    `mention` (a comment or a sentence). Judged from this one line, so it is a lead, not a verdict."""
    if COMMENT_LINE_RE.match(line):
        return "mention"
    literal = next((m.group(2) for m in STRING_RE.finditer(line) if m.start() <= match.start() < m.end()), None)
    if literal is not None and not PATH_LITERAL_RE.match(literal):
        return "mention"                      # a sentence that happens to name the file
    if GUARD_WRITE_RE.search(line) or GUARD_TEMP_RE.search(line):
        return "writes"
    if GUARD_READ_RE.search(line):
        return "reads"
    # a path assigned to a variable or passed on; a bare list entry, or a URL such as "/CLAUDE.md", is not
    if literal is not None and not literal.startswith(("/", "http")) and re.search(r"[=(]", line):
        return "reads"
    return "mention"


def guard_lead(rel_path: str, text: str) -> dict | None:
    """The strongest line of one test or script: the first that reads the team files, else the first that
    writes them, else the first that names them. `guards` lists every kind of file (agents, skills,
    CLAUDE.md) that the lines of that same strength cover: a check script often has a loop per kind."""
    best = None
    covers: dict[str, list[str]] = {}
    for no, line in enumerate(text.splitlines(), 1):
        for m in GUARD_RE.finditer(line):
            kind = guard_kind(line, m)
            what = m.group(1) or m.group(2)
            if what not in covers.setdefault(kind, []):
                covers[kind].append(what)
            if best is None or GUARD_KINDS.index(kind) < GUARD_KINDS.index(best["kind"]):
                best = {"file": rel_path, "line": no, "kind": kind, "text": line.strip()[:140]}
    if best:
        best["guards"] = sorted(covers[best["kind"]], key=("agents", "skills", "CLAUDE.md").index)
    return best


def rule_files(proj: Path) -> list[Path]:
    rules = proj / ".claude" / "rules"
    return sorted(rules.rglob("*.md")) if rules.is_dir() else []


def always_loaded(proj: Path, agent_details: list[dict]) -> dict:
    """The instruction files that load into the main session and into every subagent start: CLAUDE.md, the
    rule files without `paths`, and what they import. Set against the prompts of the agents that load them
    (an agent with `omitClaudeMd` does not), because a large instruction file is paid for once per agent a
    run starts. With no agent loading them, the factor is None: there is nothing to save per start."""
    files: list[dict] = []
    seen: set[Path] = set()
    not_counted: list[str] = []

    def add(path: Path, via: str | None, hops: int):
        resolved = path.resolve()
        if resolved in seen or not path.is_file():
            return
        seen.add(resolved)
        text = read_text(path)
        entry = {"file": display_path(resolved, proj.resolve()), "chars": len(text), "lines": len(text.splitlines())}
        if via:
            entry["imported_by"] = via
        files.append(entry)
        if hops >= 4:                                   # Claude Code follows imports four hops deep
            return
        for m in IMPORT_RE.finditer(prose(text)):
            target = m.group(1)
            if target.startswith("~/"):
                not_counted.append(target)
                continue
            child = (path.parent / target).resolve()
            if not is_inside(child, proj.resolve()):
                not_counted.append(target)
            else:
                add(child, entry["file"], hops + 1)

    for name in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md"):
        add(proj / name, None, 0)
    for rule in rule_files(proj):
        head = re.match(r"\A---\r?\n(.*?)\r?\n---", read_text(rule, 200_000), flags=re.S)
        if not (head and re.search(r"^paths\s*:", head.group(1), flags=re.M)):   # scoped rules load on demand
            add(rule, None, 0)
    chars = sum(f["chars"] for f in files)
    loading = [a for a in agent_details if not a["omit_claude_md"]]
    prompts = sorted(a["prompt_chars"] for a in loading)
    median = prompts[len(prompts) // 2] if prompts else 0
    return {
        "files": sorted(files, key=lambda f: -f["chars"])[:20],
        "chars": chars,
        "approx_tokens": round(chars / 4),              # a rough rule of thumb, not a tokenizer
        # the agents that start with these files; the others set omitClaudeMd
        "agents_loading": f"{len(loading)} of {len(agent_details)}",
        "agent_prompt_chars_median": median,
        "times_median_agent_prompt": round(chars / median, 1) if median else None,
        # imports that point outside the project, and files above it or in the user's home, also load
        "not_counted": sorted(set(not_counted))[:10],
    }


def untracked_files(proj: Path) -> dict:
    """Instruction and team files that exist here but that git does not track. An agent that relies on a
    file only one machine has behaves differently for every colleague. Read-only: two `git ls-files`
    calls; without git, or outside a repository, nothing is checked and `checked` says so."""
    names = [n for n in TEAM_PATHS if (proj / n).exists()]
    out = {"checked": False, "files": [], "total": 0}
    if not names:
        return dict(out, checked=True)        # nothing here that could be untracked

    def listed(*flags: str):
        try:
            done = subprocess.run(["git", "-c", "core.quotepath=off", "-C", str(proj), "ls-files", "--others",
                                   *flags, "--exclude-standard", "--", *names],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        except (OSError, subprocess.SubprocessError):
            return None
        return [l.strip() for l in done.stdout.splitlines() if l.strip()] if done.returncode == 0 else None

    loose = listed()
    if loose is None:
        return out
    ignored = listed("--ignored") or []
    # *.local.* files are personal by design
    files = ([{"file": f, "ignored": False} for f in loose if ".local." not in Path(f).name]
             + [{"file": f, "ignored": True} for f in ignored if ".local." not in Path(f).name])
    files.sort(key=lambda e: (e["file"].startswith(".claude/"), e["file"]))   # instruction files first
    return {"checked": True, "files": files[:20], "total": len(files)}


def names_another_claude_md(line: str) -> bool:
    """Every CLAUDE.md on this line has a folder in front of it that is not the project root: `shop/CLAUDE.md`,
    `<repo>/CLAUDE.md`. That is a repository's or folder's own file, which an agent there should read. Only a
    path counts; what a sentence means is for the reader of the scan."""
    paths = re.findall(r"([^\s`'\"()\[\]|,;:@]*)CLAUDE\.md", line)
    def elsewhere(prefix: str) -> bool:
        folder = re.sub(r"^(?:\./)+", "", prefix)
        return (folder.endswith("/") and not folder.startswith(("/", "~", ".", "$", "%"))
                and not re.search(r"root|project[_-]?dir", folder, flags=re.I))
    return bool(paths) and all(elsewhere(p) for p in paths)


def claude_md_references(proj: Path, files: list[Path], preloaded: set[str]) -> dict:
    """Lines in agents, skills and rule files that send the reader to CLAUDE.md. When a section moves out
    of CLAUDE.md, or an agent stops loading it, each of these needs a new target; an agent that follows
    one reads the whole file. `read_by` tells the lines an agent can follow (agents, rule files, skills an
    agent preloads) from those in other skills, which the main session reads. The first kind comes first."""
    found: list[dict] = []
    for f in files:
        fenced = False
        for no, line in enumerate(read_text(f, 200_000).splitlines(), 1):
            if line.lstrip().startswith(("```", "~~~")):
                fenced = not fenced
            elif not fenced and "CLAUDE.md" in line and "generate-project-agents" not in line:
                rel = f.relative_to(proj).as_posix()
                skill = re.match(r"\.claude/skills/([^/]+)/", rel)
                found.append({"source": f"{rel}:{no}", "text": line.strip()[:160],
                              "read_by": "main session" if skill and skill.group(1) not in preloaded else "agents",
                              "probably_fine": names_another_claude_md(line)})
    found.sort(key=lambda r: (r["read_by"] != "agents", r["probably_fine"]))    # stable: file order within a group
    follow = [r for r in found if r["read_by"] == "agents"]
    return {"lines": found[:30], "total": len(found), "read_by_agents": len(follow),
            # what can undo the saving of a team without CLAUDE.md
            "to_check": sum(not r["probably_fine"] for r in follow),
            # over every line, also those the cap of 30 leaves out
            "by_file": dict(Counter(r["source"].rsplit(":", 1)[0] for r in found).most_common())}


def descriptions_loaded(agent_details: list[dict], skill_details: list[dict]) -> dict:
    """What every main session pays before anyone asks for anything: the descriptions of the agents and of
    the skills Claude may start by itself. A skill with `disable-model-invocation` is not in context."""
    listed = [s for s in skill_details if s["model_invocable"]]
    agents = sum(a["description_chars"] for a in agent_details)
    skills = sum(s["description_chars"] for s in listed)
    return {
        "agents": {"count": len(agent_details), "chars": agents},
        "skills": {"count": len(listed), "chars": skills,
                   "not_in_context": len(skill_details) - len(listed)},
        "chars": agents + skills,
        "approx_tokens": round((agents + skills) / 4),
    }


def name_version(name: str, text: str):
    """(version, line number) when one of the first lines of an agent's body states a version right after
    the agent's own name: "begin your output with `reviewer 1.2.0`". A hand-built team's version line.
    The line number is None when the line is a plain "Version:" line, which is listed already."""
    lines = text.replace("\r\n", "\n").split("\n")
    start = 0
    if lines and lines[0].strip() == "---":
        start = next((i + 1 for i in range(1, len(lines)) if lines[i].strip() == "---"), 0)
    pattern = re.compile(rf"(?<![\w-]){re.escape(name)}`?\s+`?v?(\d+\.\d+(?:\.\d+)?)(?![\w.]*\d)", re.I)
    seen = 0
    for no in range(start, len(lines)):
        if not lines[no].strip():
            continue
        m = pattern.search(lines[no])
        if m:
            # a "Version: <name> 1.2" line is already a version line of its own: no second lead for it
            return m.group(1), (None if VERSION_LINE_RE.match(lines[no]) else no + 1)
        seen += 1
        if seen >= 5:
            break
    return None


def start_chars(proj: Path, agent: dict, always_chars: int) -> int:
    """What an agent starts with besides its own prompt: the always-loaded instruction files, unless it
    sets `omitClaudeMd`, plus the full text of each project skill it preloads with `skills:`."""
    total = 0 if agent["omit_claude_md"] else always_chars
    for skill in as_list(agent["skills"]):
        total += len(read_text(proj / ".claude" / "skills" / skill / "SKILL.md", 200_000)) if ":" not in skill else 0
    return total


def personal_paths(proj: Path) -> list[dict]:
    """Home-directory paths in the files a team shares under .claude/ and in CLAUDE.md. Such a path works
    on one person's machine only; a skill that reads from it silently finds nothing for everyone else."""
    found: list[dict] = []
    candidates = [proj / "CLAUDE.md"]
    claude_dir = proj / ".claude"
    for dirpath, dirnames, filenames in os.walk(claude_dir) if claude_dir.is_dir() else []:
        dirnames[:] = sorted(n for n in dirnames if n not in IGNORED_DIRS and n not in ("worktrees", "projects"))
        candidates += [Path(dirpath) / fn for fn in sorted(filenames)]
        if len(candidates) > 400:
            break
    for p in candidates:
        if (not p.is_file() or p.suffix.lower() not in SHARED_TEXT_EXTS or ".local." in p.name
                or p.name == Path(manifest_mod.MANIFEST).name):
            continue
        for no, line in enumerate(read_text(p, 200_000).splitlines(), 1):
            m = next((m for m in HOME_PATH_RE.finditer(line)
                      if (m.group(1) or m.group(2)).lower() not in NOT_A_PERSON), None)
            if m:
                found.append({"file": p.relative_to(proj).as_posix(), "line": no,
                              "form": "encoded" if m.group(2) else "path", "text": line.strip()[:140]})
                break
        if len(found) >= 10:
            break
    return found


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


def without_comments(code: str) -> str:
    """Config code without // and /* */ comments; a // inside a URL stays."""
    return re.sub(r"(?<!:)//[^\n]*", "", re.sub(r"/\*.*?\*/", "", code, flags=re.S))


def fixed_waits(text: str) -> int:
    return sum(len(FIXED_WAIT_RE.findall(line)) for line in text.splitlines() if not COMMENT_LINE_RE.match(line))


def is_test_guide(rel_path: str) -> bool:
    """A Markdown file that may say how this project tests. An agent's report about tests is none."""
    folder, _, name = rel_path.lower().rpartition("/")
    if not name.endswith((".md", ".mdx")) or {".claude", "agents"} & set(folder.split("/")):
        return False
    return bool(TEST_GUIDE_RE.search(name.rsplit(".", 1)[0]) or TEST_README_RE.search(rel_path))


def one_worker_scripts(scripts: dict) -> list[str]:
    """package.json scripts that run Playwright with one worker; a script for CI may do so."""
    return [k for k, v in scripts.items()
            if ONE_WORKER_FLAG_RE.search(str(v)) and not re.search(r"(^|[^a-z])ci([^a-z]|$)", k, re.I)]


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
    # -q on purpose: without it `config` prints every value it filled in, secrets from .env included
    compose = [i["file"] for i in info.get("infra_files", []) if i["tool"] == "Docker Compose"]
    if any(f in COMPOSE_DEFAULTS for f in compose):
        cmds["compose_check"] = "docker compose config -q"
    elif compose:
        cmds["compose_check"] = f"docker compose -f {compose[0] if len(compose) == 1 else '<file>'} config -q"
    if info.get("config_only") and info["languages"].get("Shell"):
        cmds["shell_check"] = "bash -n <script>"
    if info.get("dotnet"):
        cmds.setdefault("build", "dotnet build")
        cmds.setdefault("test", "dotnet test")
    return cmds


def prose(text: str) -> str:
    """Text without frontmatter, code blocks and inline code, so commands don't count as language."""
    text = re.sub(r"\A---\n.*?\n---\n", "", text.replace("\r\n", "\n"), flags=re.S)
    text = re.sub(r"^```.*?^```\s*$", " ", text, flags=re.M | re.S)
    return re.sub(r"`[^`\n]*`", " ", text)


def detect_language(texts: list[str]) -> dict:
    """Which language the project's own instructions are written in, with how sure the count is."""
    hits: Counter = Counter()
    for text in texts:
        for word in re.findall(r"[a-zà-ÿ]+", prose(text).lower()):
            for lang, words in STOPWORDS.items():
                if word in words:
                    hits[lang] += 1
    total = sum(hits.values())
    if total < 30:
        return {"detected": None, "confidence": "none", "hits": dict(hits.most_common())}
    lang, top = hits.most_common(1)[0]
    sure = top >= 30 and top / total >= 0.6
    return {"detected": lang, "confidence": "high" if sure else "low", "hits": dict(hits.most_common())}


def language_by_kind(instruction_texts: list[str], team_texts: list[str]) -> dict:
    """The language of the team's own files, with the instruction files apart. A project may write its
    agents and skills in one language and CLAUDE.md and the rule files in another, on purpose; counted
    together that looks like doubt. What the plugin writes follows the agents and skills."""
    team, instructions = detect_language(team_texts), detect_language(instruction_texts)
    lead = team if team["detected"] else instructions
    if not lead["detected"]:
        lead = detect_language(team_texts + instruction_texts)
    out = dict(lead)
    out["by_kind"] = {"agents_and_skills": team, "instructions": instructions}
    out["split"] = bool(team["detected"] and instructions["detected"] and team["detected"] != instructions["detected"])
    return out


def find_conventions(proj: Path, claude_md: Path, own_files: list[Path], agent_details: list[dict] = ()) -> dict:
    """Leads on the conventions a hand-built team follows. Every entry names its source line, so the
    reader can confirm it; none of this is a fact until someone has read that line."""
    instructions = ([claude_md] if claude_md.is_file() else []) + rule_files(proj)
    sources = instructions + own_files
    texts = {f: read_text(f, 200_000) for f in sources}
    report_paths: dict[str, dict] = {}
    version_lines: list[dict] = []
    id_hints: dict[tuple, dict] = {}
    language_rules: list[dict] = []
    team_language_rules: list[dict] = []
    schemes: Counter = Counter()
    for f, text in texts.items():
        rel = f.relative_to(proj).as_posix()
        fenced = False
        for no, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith(("```", "~~~")):
                fenced = not fenced
            for m in REPORT_PATH_RE.finditer(SHELL_DEFAULT_RE.sub(lambda d: d.group(1), line)):
                # a path under .claude/ is where a skill edits the team's own files, not where reports go
                if re.match(r"(\./)?\.claude/", m.group(1)) or "/.claude/" in m.group(1):
                    continue
                if m.group(1).count("{") != m.group(1).count("}") or "$" in m.group(1):
                    continue                  # a piece of a shell expression, not a path pattern
                entry = report_paths.setdefault(m.group(1), {"pattern": m.group(1), "source": f"{rel}:{no}", "files": []})
                if rel not in entry["files"]:
                    entry["files"].append(rel)
            if not fenced and LANGUAGE_RULE_RE.search(line):
                rules = language_rules if f in instructions else team_language_rules
                if len(rules) < 5:
                    rules.append({"source": f"{rel}:{no}", "text": line.strip()[:160]})
            m = VERSION_LINE_RE.match(line)
            if m and f not in instructions and re.search(r"\d", m.group(2)):
                value = m.group(2)[:80]
                scheme = "semver" if re.search(r"\d+\.\d+\.\d+", value) else ("X.Y" if re.search(r"\d+\.\d+", value) else "other")
                schemes[scheme] += 1
                if len(version_lines) < 20:
                    version_lines.append({"source": f"{rel}:{no}", "text": line.strip()[:120], "scheme": scheme})
            if f not in instructions and not fenced:
                # ids in a code span are placeholders of an example more often than a numbering
                plain = re.sub(r"`[^`\n]*`", " ", line)
                for m in FINDING_ID_RE.finditer(plain):
                    prefix = m.group(1)
                    if prefix in ("H", "V") or (prefix, rel) in id_hints:
                        continue
                    if re.match(ID_RANGE_AFTER % re.escape(prefix), plain[m.end():]):
                        continue
                    # a heading, a table row or a line that counts on ("R1, R2") defines the numbering
                    label = bool(re.match(r"\s*(#|\|)", plain) or re.search(rf"(?<![\w-]){prefix}2(?![\w-])", plain))
                    id_hints[(prefix, rel)] = {"id": prefix + "1", "source": f"{rel}:{no}",
                                               "text": line.strip()[:120], "label": label}
    claude_dir = proj / ".claude"
    changelogs = sorted(
        p.relative_to(proj).as_posix() for p in (claude_dir.rglob("*") if claude_dir.is_dir() else [])
        if p.is_file() and p.name.lower().startswith(("changelog", "changes", "history")))
    markers = sum(1 for f in own_files if "generate-project-agents: agent=" in texts[f])
    # an agent that states its version next to its own name, in place of a "Version:" line
    for a in agent_details:
        if a.get("version_line") and len(version_lines) < 20:
            scheme = "semver" if a["version"].count(".") == 2 else "X.Y"
            schemes[scheme] += 1
            lines = texts.get(proj / a["file"], "").splitlines()
            text = lines[a["version_line"] - 1].strip()[:120] if len(lines) >= a["version_line"] else ""
            version_lines.append({"source": f"{a['file']}:{a['version_line']}", "text": text, "scheme": scheme})
    language = language_by_kind([texts[f] for f in instructions], [texts[f] for f in own_files])
    if language["split"] and not language_rules:
        # the instruction files state no rule: a team may state its language per kind of file in a skill
        language_rules = team_language_rules
    return {
        "language": language,
        # lines that name a language, in CLAUDE.md and the rule files, or in the team's own files when the
        # languages differ and the instruction files say nothing: read them, a stated rule beats the count
        "language_rules": language_rules,
        "report_paths": sorted(report_paths.values(), key=lambda e: -len(e["files"]))[:8],
        "finding_id_hints": sorted(id_hints.values(), key=lambda h: not h["label"])[:16],
        "versioning": {
            "scheme": schemes.most_common(1)[0][0] if schemes else None,
            "version_lines": version_lines,
            "changelogs": changelogs,
            "generator_markers": markers,
        },
        "sources": [f.relative_to(proj).as_posix() for f in sources][:40],
    }


def count_migrations(d: Path) -> int:
    """Migration files directly in d, plus sub-directories that hold a migration.sql (Prisma)."""
    n = 0
    for p in safe_iterdir(d):
        if p.is_file():
            n += p.suffix.lower() in MIGRATION_EXTS and p.name not in MIGRATION_NOT
        elif (p / "migration.sql").is_file():
            n += 1
    return n


def find_migrations(proj: Path, by_name: list[str], configs: list[Path], node_deps: set[str]) -> list[dict]:
    """Migration directories: the ones with a conventional name, and the ones a tool config points at."""
    found: dict[str, dict] = {}

    def add(tool, directory: Path, config=None):
        try:
            rel = Path(os.path.normpath(directory)).relative_to(Path(os.path.normpath(proj))).as_posix()
        except ValueError:
            return
        if directory.is_dir() and rel not in found:
            found[rel] = {"tool": tool, "dir": rel, "files": count_migrations(directory),
                          "config": config.relative_to(proj).as_posix() if config else None}

    for cfg in configs:
        for matches, tool, pattern, default, suffix in MIGRATION_CONFIGS:
            if not matches(cfg.name):
                continue
            m = re.search(pattern, read_text(cfg, 60_000), flags=re.M) if pattern else None
            target = cfg.parent / (m.group(1) if m else default)
            add(tool, target / suffix if suffix else target, cfg)
    for rel in by_name:
        tool = next((t for tail, t in MIGRATION_DIR_TOOLS if rel.lower().endswith(tail)), None)
        add(tool, proj / rel)
    if "drizzle-kit" in node_deps:
        add("Drizzle Kit", proj / "drizzle")
    return sorted(found.values(), key=lambda e: e["dir"])


def claude_details(proj: Path, agents_dir: Path, skills_dir: Path) -> tuple[list[dict], list[dict], list[Path]]:
    """What each existing agent and skill says about itself, so an existing team can be judged at a glance."""
    tracked = manifest_mod.load(proj)["files"] if (proj / manifest_mod.MANIFEST).exists() else {}
    agents, skills, files = [], [], []
    for p in (sorted(agents_dir.rglob("*.md")) if agents_dir.is_dir() else []):
        text = read_text(p, 200_000)
        fm, body, _ = parse_frontmatter(text)
        fm = fm or {}
        marker = manifest_mod.agent_version(p)
        name = str(fm.get("name") or p.stem)
        stated = None if marker else name_version(name, text)
        files.append(p)
        agents.append({
            "name": name, "file": p.relative_to(proj).as_posix(),
            "description": str(fm.get("description") or "")[:300], "model": fm.get("model") or None,
            "tools": fm.get("tools") or None, "lines": text.count("\n") + 1,
            "generated": "generate-project-agents: agent=" in text,
            # what a run of this agent costs: read by the improve-agents skill
            "version": marker[1] if marker else (stated[0] if stated else None),
            # the line that states the version, when it is not the generator's marker
            "version_line": stated[1] if stated else None,
            "omit_claude_md": str(fm.get("omitClaudeMd") or "").lower() == "true",
            "effort": fm.get("effort") or None, "max_turns": fm.get("maxTurns") or None,
            "skills": fm.get("skills") or None, "disallowed_tools": fm.get("disallowedTools") or None,
            "description_chars": len(str(fm.get("description") or "")),
            "prompt_lines": len(body.strip().splitlines()), "prompt_chars": len(body.strip()),
        })
    for p in (sorted(skills_dir.glob("*/SKILL.md")) if skills_dir.is_dir() else []):
        fm = parse_frontmatter(read_text(p, 200_000))[0] or {}
        rel = p.relative_to(proj).as_posix()
        files.append(p)
        skills.append({
            "name": str(fm.get("name") or p.parent.name), "file": rel,
            "description": str(fm.get("description") or "")[:300], "generated": rel in tracked,
            # description and when_to_use load into every main session, unless Claude may not start the skill
            "description_chars": len(str(fm.get("description") or "")) + len(str(fm.get("when_to_use") or "")),
            "model_invocable": str(fm.get("disable-model-invocation") or "").lower() != "true",
        })
    return agents, skills, files


def report_stats(proj: Path, agent_names: list[str]) -> dict:
    """Per agent: how many report files it has written and their median length in lines."""
    settings = manifest_mod.load(proj)["settings"] if (proj / manifest_mod.MANIFEST).exists() else {}
    pattern = settings.get("report_pattern")
    base = settings.get("report_dir") or manifest_mod.DEFAULT_REPORT_DIR
    out: dict = {}
    for name in agent_names:
        if pattern:
            folder = pattern.replace("<agent>", name).rsplit("/", 1)[0]
            if "<" in folder:   # the date or subject is a folder: no single directory per agent
                continue
            d = proj / folder
        else:
            d = proj / base / name
        if not d.is_dir():
            continue
        sizes = sorted(len(read_text(f).splitlines()) for f in d.glob("*.md"))
        if sizes:
            out[name] = {"dir": d.relative_to(proj).as_posix(), "count": len(sizes),
                         "median_lines": sizes[len(sizes) // 2]}
    return out


def preloaded_folders(agent_details: list[dict], skill_details: list[dict]) -> set[str]:
    """The folders under .claude/skills of the skills some agent preloads, by the skill's name or its folder."""
    wanted = {s for a in agent_details for s in as_list(a["skills"])}
    folders = {s["file"].split("/")[2]: s["name"] for s in skill_details}
    return {folder for folder, name in folders.items() if folder in wanted or name in wanted}


def managed_block_lines(text: str) -> int:
    begin, end = "<!-- BEGIN generate-project-agents -->", "<!-- END generate-project-agents -->"
    if begin not in text or end not in text or text.index(begin) > text.index(end):
        return 0
    return len(text[text.index(begin):text.index(end) + len(end)].splitlines())


def undocumented_scripts(scripts: dict, claude_text: str) -> list[str]:
    """package.json scripts that CLAUDE.md never names as a command."""
    out = []
    for name in scripts:
        hook = (name.startswith("pre") and name[3:] in scripts) or (name.startswith("post") and name[4:] in scripts)
        if hook or name in ("prepare", "preinstall", "postinstall"):
            continue
        n = re.escape(name)
        if not re.search(rf"(?:\b(?:run|npm|pnpm|yarn|bun)\s+{n}|`{n}`)(?![\w:-])", claude_text):
            out.append(name)
    return out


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
        "ci": [], "containers": [], "infra_files": [], "api_specs": [], "migration_dirs": [], "migrations": [], "docs": [],
        "claude": {}, "file_count": 0, "truncated": False,
    }
    migration_configs: list[Path] = []
    guard_tests: list[dict] = []
    tests_read = 0
    # leads on the tests, not findings: one worker or a fixed wait can be on purpose
    one_worker: list[dict] = []
    waits: Counter = Counter()
    guides: list[str] = []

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
            if any(matches(fn) for matches, *_ in MIGRATION_CONFIGS):
                migration_configs.append(p)
            rel_path = rel_file(rel, fn)
            is_test = bool(TEST_FILE_RE.search(rel_path))
            may_guard = is_test or bool(GUARD_SCRIPT_RE.search(rel_path))
            may_wait = is_test or bool(BROWSER_TEST_DIR_RE.search(rel_path))
            if (tests_read < 2000 and ext in GUARD_EXTS and not rel_path.startswith(".claude/")
                    and (may_guard or may_wait)):
                tests_read += 1
                text = read_text(p, 200_000)
                if may_wait and (count := fixed_waits(text)):
                    waits[rel_path] = count
                lead = guard_lead(rel_path, text) if may_guard else None
                if lead:
                    lead["in"] = "test" if is_test else "script"
                    guard_tests.append(lead)
            if PLAYWRIGHT_CONFIG_RE.match(fn) and ONE_WORKER_RE.search(without_comments(read_text(p))):
                one_worker.append({"tool": "Playwright", "source": rel_path})
            if is_test_guide(rel_path):
                guides.append(rel_path)
            tool = next((t for t, pattern in INFRA_FILES if pattern.search(rel_path)), None)
            if tool:
                info["infra_files"].append({"tool": tool, "file": rel_path})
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
    for found in info["infra_files"]:
        add("infra", found["tool"])
    info["signals"] = signals
    # configuration is the product: infrastructure config, no dependency manifest and no application code
    info["config_only"] = (not info["manifests"] and set(langs) <= CONFIG_LANGS
                           and bool(info["infra_files"] or info["containers"] or langs["Terraform"]))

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
    agent_details, skill_details, own_files = claude_details(proj, agents_dir, skills_dir)
    loaded = always_loaded(proj, agent_details)
    for agent in agent_details:
        agent["start_chars"] = start_chars(proj, agent, loaded["chars"])
    # what agents really start with besides their prompt: these files when loaded, plus preloaded skills
    starts = sorted(a["start_chars"] for a in agent_details)
    loaded["start_chars_median"] = starts[len(starts) // 2] if starts else 0
    # Guards first, fixtures and mentions after them, and only then the cap: a lead that reads the team
    # files is never dropped in favour of one that only names them.
    guard_tests.sort(key=lambda g: GUARD_KINDS.index(g["kind"]))
    reads = [g for g in guard_tests if g["kind"] == "reads"][:GUARD_READS_CAP]
    guard_list = reads + [g for g in guard_tests if g["kind"] != "reads"][:max(0, GUARD_CAP - len(reads))]
    info["claude"] = {
        "CLAUDE.md": claude_md.exists(),
        "AGENTS.md": (proj / "AGENTS.md").exists(),
        "agents": sorted(p.stem for p in agents_dir.rglob("*.md")) if agents_dir.is_dir() else [],
        "skills": sorted(p.parent.name for p in skills_dir.glob("*/SKILL.md")) if skills_dir.is_dir() else [],
        "has_managed_block": claude_md.exists() and "BEGIN generate-project-agents" in read_text(claude_md),
        # CLAUDE.md loads into the main session and every agent; the docs advise under 200 lines
        "claude_md_lines": len(read_text(claude_md).splitlines()) if claude_md.exists() else 0,
        "managed_block_lines": managed_block_lines(read_text(claude_md)) if claude_md.exists() else 0,
        "manifest": (proj / ".claude" / "generate-project-agents.json").exists(),
        # none | unmanaged | adopted | generated | mixed; "unmanaged" is a hand-built team: ask before proposing
        "team_state": manifest_mod.team_state(proj),
        "agent_details": agent_details,
        "skill_details": skill_details,
        # tests that read the agent files, skills or CLAUDE.md: a change to those files can break them
        # per lead its `kind`: reads (a guard), writes (a fixture), mention (a comment or a sentence)
        "guard_tests": guard_list,
        "guard_tests_total": len(guard_tests),
        "guard_tests_dropped": len(guard_tests) - len(guard_list),   # above 0: the list is incomplete
        "guard_scripts": [],   # package.json scripts that run such a test or read those files
        # what loads into every subagent start, against the agents' own prompts
        "always_loaded": loaded,
        # what every main session pays: the descriptions of the agents and of the model-invocable skills
        "descriptions": descriptions_loaded(agent_details, skill_details),
        # lines in agents, skills and rule files that send the reader to CLAUDE.md
        "claude_md_references": claude_md_references(proj, own_files + rule_files(proj),
                                                     preloaded_folders(agent_details, skill_details)),
        # instruction and team files git does not track: they exist on this machine only
        "untracked_files": untracked_files(proj),
        # home-directory paths in shared files: they work on one machine only
        "personal_paths": personal_paths(proj),
        "conventions": find_conventions(proj, claude_md, own_files, agent_details),
        # report files per agent (count, median length), under the report directory or the project's pattern
        "reports": report_stats(proj, [a["name"] for a in agent_details]),
    }
    info["migrations"] = find_migrations(proj, info["migration_dirs"], migration_configs, node_deps)
    info["migration_dirs"] = [m["dir"] for m in info["migrations"]]
    info["commands_guess"] = guess_commands(proj, info)
    info["ci_commands"] = ci_commands(proj)
    pkg = proj / "package.json"
    if pkg.exists():
        try:
            scripts = json.loads(read_text(pkg)).get("scripts") or {}
            one_worker += [{"tool": "Playwright", "source": f"package.json: {k}"} for k in one_worker_scripts(scripts)]
            info["package_scripts"] = {k: str(v)[:120] for k, v in list(scripts.items())[:30]}
            if claude_md.exists():
                info["package_scripts_not_in_claude_md"] = undocumented_scripts(
                    info["package_scripts"], read_text(claude_md))
            guard_files = [g["file"] for g in guard_tests if g["kind"] == "reads"]
            info["claude"]["guard_scripts"] = [
                k for k, v in scripts.items()
                if ".claude" in str(v) or "CLAUDE.md" in str(v) or any(f in str(v) for f in guard_files)][:10]
        except (ValueError, AttributeError):
            pass
    info["testing"] = {
        "one_worker": one_worker[:5],
        "fixed_waits": {"count": sum(waits.values()), "files_with_waits": len(waits),
                        "most": [{"file": f, "count": n} for f, n in waits.most_common(5)],
                        "complete": tests_read < 2000 and not info["truncated"]},
        "guides": sorted(guides, key=lambda g: (g.count("/"), g))[:5],
    }
    # file, line and kind of what looks like a secret in a tracked file; the value is never in the scan
    info["secrets"] = secret_leads(proj, skip)
    readmes = [p.name for p in safe_iterdir(proj) if p.is_file() and p.name.lower().startswith("readme")]
    info["readme"] = sorted(readmes)
    hints: list[str] = []
    for fn in readmes + ["CLAUDE.md", "CONTRIBUTING.md"]:
        for line in read_text(proj / fn, 60_000).splitlines():
            if TRACKER_RE.search(line) and len(hints) < 3:
                hints.append(f"{fn}: {line.strip()[:160]}")
    info["issue_tracker_hints"] = hints

    for key in ("manifests", "infra_files", "api_specs", "containers", "migration_dirs", "migrations", "docs", "modules"):
        info[key] = info[key][:25]
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", nargs="?", default=".")
    ap.add_argument("--out", help="write the JSON to this file (UTF-8) instead of stdout; 'auto' picks a "
                                  "file in the system temp directory")
    ap.add_argument("--commands", action="store_true", help="only print ready-to-copy commands for this machine")
    ap.add_argument("--max-depth", type=int, default=3, help="how deep to look for sub-projects (default 3)")
    ap.add_argument("--max-files", type=int, default=50_000, help="file cap per project (default 50000)")
    args = ap.parse_args()

    root = norm_path(args.root).resolve()
    if not root.is_dir():
        print(json.dumps({"error": f"not a directory: {root}"}))
        return 1
    if args.commands:
        print_commands(root)
        return 0

    ws_names, ws_listed = workspace_files(root)
    ws_folders = [f for f in ws_listed if f.is_dir() and f != root]
    ws_missing = [display_path(f, root) for f in ws_listed if not f.is_dir()]
    children, folded = find_child_projects(root, args.max_depth)
    child_repos = [c for c in children if (c / ".git").exists()]
    root_is_git = (root / ".git").exists()
    # A root that holds its repositories as git submodules says so in .gitmodules. A submodule that was
    # never initialised is an empty folder: reported, not scanned.
    declared = submodule_paths(root)
    submodules = [s for s in declared if (s / ".git").exists()]
    child_repos += [s for s in submodules if s not in child_repos]   # deeper than --max-depth looks

    if ws_folders:
        mode, reason = "workspace", "a .code-workspace file lists the folders"
        projects = with_submodules(ws_folders, submodules)
        added = [s for s in projects if s not in ws_folders]
        if added:
            reason += f"; .gitmodules adds {len(added)} submodule(s) that no .code-workspace file lists"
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
            # a project that holds other projects (a folder with a manifest around submodules) leaves them out
            nested = {q.resolve() for q in projects if p in q.parents}
            r = scan_project(p, root, nested, args.max_files, folded.get(p, []))
            r["role"] = "repo"
            results.append(r)
    else:
        skip = {p.resolve() for p in projects if p != root}
        for p in projects:
            r = scan_project(p, root, skip if p == root else set(), args.max_files, folded.get(p, []))
            r["role"] = "root" if p == root else "sub-project"
            results.append(r)

    # The root never shares a slug with one of its projects: the scan file and the workflow skill are
    # named after it.
    taken = {r["slug"] for r in results[1:]}
    if results[0]["slug"] in taken:
        results[0]["name"] = root.name
        results[0]["slug"] = slugify(root.name) or "workspace"
        if results[0]["slug"] in taken:
            results[0]["slug"] += "-workspace" if mode == "workspace" else "-root"

    # the version of the session that runs this scan; null outside Claude Code
    out = {"root": str(root), "mode": mode, "mode_reason": reason, "claude_code": claude_code_version()}
    if mode == "workspace":
        outside = [r["path"] for r in results if r.get("outside_root")]
        out["workspace"] = {
            "root_is_git_repo": root_is_git,
            "code_workspace_files": ws_names,
            "folders_outside_root": outside,
            "folders_not_found": ws_missing,
            # git submodules of the root (.gitmodules): each is a project, listed in a workspace file or not
            "submodules": [display_path(s, root) for s in declared],
            "submodules_not_in_code_workspace": [display_path(s, root) for s in submodules
                                                 if ws_names and s not in ws_listed],
            "submodules_not_initialised": [display_path(s, root) for s in declared if s not in submodules],
            # Claude Code loads .claude/agents and .claude/skills from the start directory up to the
            # repository root only. Agents in the workspace root are therefore invisible to a session
            # started inside one of the repos, and are not version-controlled if the root is not a repo.
            "root_agents_visible_from_repos": False,
            "root_agents_version_controlled": root_is_git,
        }
    out["projects"] = masked(results)   # quoted lines of the project never carry a secret into the scan
    out["commands"] = command_lines(root)

    text = json.dumps(out, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        target = temp_file(f"scan-{results[0]['slug'] or 'project'}.json") if args.out == "auto" else norm_path(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        first = results[0]["claude"]
        print(f"Scan written to {target.resolve().as_posix()} ({mode}, {len(results)} project entries)")
        print(f"Team state: {first['team_state']} ({len(first['agents'])} agents, {len(first['skills'])} skills); "
              f"language: {first['conventions']['language']['detected'] or 'not detected'}")
        found = sum(r["secrets"]["total"] for r in results)
        if found:
            print(f"Possible secrets in tracked files: {found} (file, line and kind under `secrets` per project)")
        print_commands(root)
    else:
        sys.stdout.buffer.write(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main())
