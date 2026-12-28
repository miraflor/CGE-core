"""The release workflow publishes a commit only after its three check workflows succeeded.

The step "Verify tested release commit and tag" of
``.github/workflows/release.yml`` asks GitHub, with the command ``gh``, for
the latest run of the test, notebook and documentation workflows for the
commit that is being released.  Each of them must have completed with
success for exactly that commit.

The test runs the shell text of that step itself.  The commands ``git`` and
``gh`` are replaced by small scripts: ``git`` gives a fixed commit, and ``gh``
answers for one chosen workflow what the case says and success for the others.
"""
import os
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "a" * 40

#: Stand-in for ``git``: every commit that is asked for is COMMIT.
GIT = f'#!/bin/sh\nif [ "$1" = rev-parse ]; then echo {COMMIT}; fi\nexit 0\n'

#: Stand-in for ``gh``.  It fails if it is asked only for successful runs,
#: because the latest run of the commit is what counts.  Otherwise it prints
#: "status conclusion commit" of the run of the workflow that it is asked for.
GH = '''#!/bin/sh
case "$*" in
  *"--status success"*) exit 2 ;;
esac
while [ "$#" -gt 0 ]; do
  if [ "$1" = --workflow ]; then workflow="$2"; fi
  shift
done
if [ "$workflow" = "$BAD_WORKFLOW" ]; then
  printf '%s\\n' "$BAD_STATUS"
else
  printf 'completed success %s\\n' "$TEST_SHA"
fi
'''


def gate_script():
    """Return the shell text of the release step, as the workflow file holds it."""
    workflow = (ROOT / ".github/workflows/release.yml").read_text()
    step = workflow.split("- name: Verify tested release commit and tag", 1)[1]
    return textwrap.dedent(step.split("run: |\n", 1)[1].split("\n      - uses:", 1)[0])


@pytest.mark.parametrize("bad_workflow, answer", [
    pytest.param("", "", id="all three succeeded"),
    pytest.param("tests.yml", "missing", id="tests: no run"),
    pytest.param("notebooks.yml", "in_progress  ", id="notebooks: still running"),
    pytest.param("docs.yml", "completed failure ", id="docs: failed"),
    pytest.param("docs.yml", "completed cancelled ", id="docs: cancelled"),
    pytest.param("docs.yml", "completed success wrong-sha", id="docs: success of another commit"),
])
def test_a_release_needs_a_successful_run_of_every_check_for_its_own_commit(
        tmp_path, bad_workflow, answer):
    bash = shutil.which("bash")
    if not bash or os.name == "nt":
        pytest.skip("POSIX shell required")
    for name, text in (("git", GIT), ("gh", GH)):
        command = tmp_path / name
        command.write_text(text)
        command.chmod(0o755)
    environment = dict(
        os.environ, PATH=str(tmp_path) + os.pathsep + os.environ["PATH"],
        GITHUB_REF_TYPE="tag", GITHUB_REF_NAME="v0.9.0", TEST_SHA=COMMIT,
        BAD_WORKFLOW=bad_workflow, BAD_STATUS=answer)

    result = subprocess.run([bash, "-c", gate_script()], cwd=ROOT, env=environment,
                            capture_output=True, text=True)

    released = result.returncode == 0
    assert released == (not bad_workflow), result.stderr
