from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "docs" / "microsites" / "control-room"
APP = CONTROL / "assets" / "app.js"
COLAB = CONTROL / "assets" / "colab.js"
CSS = CONTROL / "assets" / "styles.css"
HTML = CONTROL / "index.html"
FIXTURE = ROOT / "tests" / "fixtures" / "control_room_stdcge_tariff.py.txt"
WHEEL_URL = "https://github.com/miraflor/CGE-core/releases/download/v0.9.0/cge_core-0.9.0-py3-none-any.whl"


def test_control_room_retains_mature_six_step_surface():
    html = HTML.read_text(encoding="utf-8")
    for item in (
        'id="modelStep"', 'id="walkthroughStep"', 'id="economyStep"',
        'id="closureStep"', 'id="scenarioStep"', 'id="scriptStep"',
        'id="notationPrimer"', 'id="variableGlossary"', 'id="flowStory"',
        'id="scenarioStack"', 'id="codePreview"', 'id="outputsGrid"',
        'id="themeSelect"', 'id="downloadPyBtn"', 'id="downloadJsonBtn"',
        'id="downloadNotebookBtn"', 'id="openColabBtn"',
        'id="colabHandoffStatus"',
    ):
        assert item in html
    assert APP.stat().st_size > 50000
    assert CSS.stat().st_size > 10000


def test_control_room_inherits_jupyter_book_theme():
    html = HTML.read_text(encoding="utf-8")
    app = APP.read_text(encoding="utf-8")
    assert "document.referrer" in html
    assert "localStorage.getItem('mode')" in html
    assert "inheritedDocsTheme" in app
    assert "mode === 'auto'" in app
    assert "mode === 'light' || mode === 'dark'" in app


def test_control_room_uses_restored_diagram_geometry():
    app = APP.read_text(encoding="utf-8")
    assert 'viewBox="0 0 720 270"' in app
    assert "node(275, 94, 170, 76, 'Firms & sectors'" in app
    assert "node(55, 95, 150, 70, 'Household'" in app
    assert 'viewBox="0 0 440 300"' not in app


def test_control_room_restores_persistent_state_and_rich_model_reading():
    app = APP.read_text(encoding="utf-8")
    assert "cge-control-room-state-v090" in app
    assert "Armington elasticity" in app
    assert "CET elasticity" in app
    assert "Direct-tax adjustment" in app
    # The glossary says what the Cameroon model declares: x is the composite good, and xxd is
    # domestic sales.
    assert "Supply of the composite good: imports and domestic sales combined." in app
    assert "Output of the sector that is sold on the domestic market." in app
    assert "tariff-inclusive" not in app      # pm is the import price before the tariff


def test_control_room_generates_practitioner_api_and_release_wheel():
    app = APP.read_text(encoding="utf-8")
    assert "CGE_CORE_TARGET_VERSION = '0.9.0'" in app
    for item in (
        "SimpleCGE", "StandardCGE", "IFPRICGE", "CamCGE",
        "scenario.tariff", "scenario.endowment", ".from_sam(",
        "TARCUT1", "EXP1", "EXP2", "EXP3",
    ):
        assert item in app

    assert WHEEL_URL in app
    assert "archive/refs/tags/v0.9.0.zip" not in app
    assert "from cge_core import CGE, example_data" not in app
    assert "solve_benchmark(" not in app
    assert "numeraire=" in app
    assert "redundant=" not in app
    assert "cge install-solver" not in app
    assert "cge-core[solver]" not in app


def test_control_room_builds_a_real_colab_notebook_handoff():
    html = HTML.read_text(encoding="utf-8")
    colab = COLAB.read_text(encoding="utf-8")

    assert 'src="assets/colab.js"' in html
    assert WHEEL_URL in colab
    assert "%pip install -q" in colab
    assert "nbformat: 4" in colab
    assert "nbformat_minor: 5" in colab
    assert "application/x-ipynb+json" in colab
    assert "colab.research.google.com" in colab
    assert "navigator.clipboard" in colab
    assert "codePreview code" in colab
    assert "eval(" not in colab
    assert "new Function" not in colab


def test_display_math_has_vertical_breathing_room():
    css = (ROOT / "docs" / "_static" / "custom.css").read_text(encoding="utf-8")
    assert ".bd-article .math" in css
    assert 'mjx-container[display="true"]' in css
    assert "padding-block" in css


def test_canonical_tariff_fixture_is_embedded_as_regression_target():
    fixture = FIXTURE.read_text(encoding="utf-8").strip()
    app = APP.read_text(encoding="utf-8")
    assert fixture in app
