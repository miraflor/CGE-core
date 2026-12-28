from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_release_metadata_is_v090():
    assert 'version = "0.9.0"' in read("pyproject.toml")
    assert re.search(
        r"(?m)^version:\s*[\"']?0\.9\.0[\"']?\s*$",
        read("CITATION.cff"),
    )
    assert '__version__ = "0.9.0"' in read("cge_core/_version.py")
    assert "from cge_core._version import __version__" in read("cge_core/__init__.py")


def test_readme_is_practitioner_first_and_exposes_colab_control_room():
    readme = read("README.md")
    assert "StandardCGE.example().solve()" in readme
    assert "CGE-Core Control Room" in readme
    assert "01_first_cge.ipynb" in readme
    assert "docs/ifpri_cleanroom.md" in readme
    assert readme.index("StandardCGE.example().solve()") < readme.index("PyCGE")


def test_readme_has_no_placeholder_lines():
    for line in read("README.md").splitlines():
        assert not re.fullmatch(r"\*\*X\d+\*\*", line.strip()), line


def test_package_version_is_the_project_version():
    import cge_core

    assert f'version = "{cge_core.__version__}"' in read("pyproject.toml")
    assert set(cge_core.__all__) == {
        "SimpleCGE", "StandardCGE", "CamCGE", "IFPRICGE",
        "Economy", "Equilibrium", "Scenario", "Result", "sam",
        "CGEError", "WorkflowError", "ComponentError", "DataValidationError", "SolveError",
        "__version__",
    }
    for name in cge_core.__all__:
        assert hasattr(cge_core, name), name


def test_control_room_is_v090_not_legacy_generator():
    app = read("docs/microsites/control-room/assets/app.js")
    assert "CGE_CORE_TARGET_VERSION = '0.9.0'" in app
    assert "from cge_core import StandardCGE" in app
    assert "from cge_core import CGE, example_data" not in app
