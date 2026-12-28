"""Run the actual generated example scripts when a real solver is available."""
import pytest

from ._util import requires_solver
from .test_control_room_generation import generated_scripts


@requires_solver
@pytest.mark.parametrize('key', ['simple', 'standard', 'ifpri', 'cam'])
def test_generated_example_runs(key):
    namespace = {}
    exec(compile(generated_scripts()[key], '<control-room>', 'exec'), namespace)
    assert namespace['result'].summary().iloc[0]['largest_residual'] < 1e-5
