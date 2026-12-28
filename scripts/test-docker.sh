#!/usr/bin/env bash
# Runs the steps of .github/workflows/tests.yml in Linux containers, one per Python version, side by side.
# Tests the working copy, uncommitted changes included. The repository is mounted read-only.
#
#   scripts/test-docker.sh             Python 3.8 and 3.13, as in the workflow
#   scripts/test-docker.sh 3.11        other versions
set -u
export MSYS_NO_PATHCONV=1  # Git Bash on Windows would rewrite the paths inside the container

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && { pwd -W 2>/dev/null || pwd; })
[ $# -gt 0 ] || set -- 3.8 3.13

docker info >/dev/null 2>&1 || { echo "Docker is not running." >&2; exit 2; }
logs=$(mktemp -d) || exit 2
trap 'rm -rf "$logs"' EXIT

run() {
    docker run --rm -i -v "$root:/src:ro" "python:$1" sh -s <<'STEPS'
set -e
git config --global --add safe.directory '*'
cp -r /src /work
cd /work
python -m unittest discover -s tests
python project-agents/skills/generate-project-agents/scripts/validate_agents.py project-agents/agents/agent-team-builder.md
python -c "import json, pathlib; [json.loads(pathlib.Path(p).read_text(encoding='utf-8')) for p in ('.claude-plugin/marketplace.json', 'project-agents/.claude-plugin/plugin.json', 'project-agents/hooks/hooks.json')]"
STEPS
}

pids=()
for version in "$@"; do
    run "$version" >"$logs/$version" 2>&1 &
    pids+=($!)
done

failed=0
for version in "$@"; do
    if wait "${pids[0]}"; then
        echo "Python $version: passed ($(grep -E '^Ran [0-9]+ tests' "$logs/$version"))"
    else
        failed=1
        echo "Python $version: FAILED"
        cat "$logs/$version"
    fi
    pids=("${pids[@]:1}")
done
exit $failed
