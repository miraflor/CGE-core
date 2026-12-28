"""Execute the actual browser generator in Node and compile its Python output."""
import ast
import json
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'docs/microsites/control-room/assets/app.js'


def generated_scripts():
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node.js is needed to execute the Control Room generator')
    source = APP.read_text(encoding='utf-8')
    # Suppress DOM startup only. All model definitions and code generation
    # functions above it are the ones actually served in the browser.
    source = source[:source.rindex('  loadLocal();')]
    harness = r'''
    const outputs = {};
    function select(key, choice, stack){
      state.model=key; state.dataChoice=choice; state.labels=MODELS[key].labels;
      state.stack=stack; state.dataPath='example.csv'; state.directoryPath='data';
      return generateCode();
    }
    outputs.simple=select('simple','example',[
      {type:'shock',control:'endowment',target:'LAB',op:'pct',amount:10}
    ]);
    outputs.simple_sam=select('simple','sam',[]);
    outputs.standard_sam=select('standard','sam',[]);
    outputs.standard=select('standard','example',[
      {type:'shock',control:'tariff',target:'BRD',op:'pct',amount:10},
      {type:'shock',control:'world_import_price',target:'BRD',op:'pct',amount:10},
      {type:'shock',control:'world_import_price',target:'BRD',op:'pct',amount:10},
      {type:'shock',control:'world_export_price',target:'MLK',op:'pct',amount:0.00000001}
    ]);
    outputs.ifpri=select('ifpri','synthetic',[{type:'named',id:'TARCUT1'}]);
    outputs.cam=select('camcge','example',[{type:'named',id:'EXP1'}]);
    outputs.bad=select('standard','example',[
      {type:'shock',control:'tariff',target:'BOGUS',op:'pct',amount:10}
    ]);
    console.log(JSON.stringify(outputs));
    })();
    '''
    proc = subprocess.run(
        [node, '-'], input=source+harness, text=True, capture_output=True, check=True)
    return json.loads(proc.stdout)


def test_generator_produces_valid_current_api_scripts():
    scripts = generated_scripts()
    for code in scripts.values():
        ast.parse(code)
    assert 'SimpleCGE.from_sam(' in scripts['simple_sam']
    assert 'StandardCGE.from_sam(' in scripts['standard_sam']
    assert 'numeraire="LAB"' in scripts['standard_sam']
    assert scripts['standard'].count('scenario.scale("pWm", "BRD", change=0.1)') == 2
    assert 'change=1e-10' in scripts['standard']
    assert 'base.experiment("TARCUT1")' in scripts['ifpri']
    assert 'scenario.set("fsav", None, 500)' in scripts['cam']
    assert scripts['bad'].startswith('raise ValueError(')


def test_adding_a_label_compares_its_uppercase_form():
    """Run the function of the page that adds a label, without the rest of the page."""
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node.js is needed to execute the Control Room generator')
    source = APP.read_text(encoding='utf-8')
    source = source[:source.rindex('  loadLocal();')]
    harness = r'''
    const input = {value: '', focus() {}};
    globalThis.document = {getElementById() {return input;}};
    renderData = () => {};
    renderScenario = () => {};
    renderScript = () => {};
    for (const label of ['lab', ' LAB ', 'LaB', ' land ', 'LAND', '   ']) {
      input.value = label;
      addLabel('factors');
    }
    for (const label of ['brd', ' BRD ', ' rice ', 'RICE']) {
      input.value = label;
      addLabel('goods');
    }
    console.log(JSON.stringify(state.labels));
    })();
    '''
    proc = subprocess.run(
        [node, '-'], input=source+harness, text=True, capture_output=True, check=True)
    assert json.loads(proc.stdout) == {
        'goods': ['BRD', 'MLK', 'RICE'], 'factors': ['CAP', 'LAB', 'LAND']}
