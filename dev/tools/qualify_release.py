"""Qualify a candidate copy away from its build tree using its frozen service."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
folder = Path(sys.argv[1]).resolve()
checks = json.loads((folder/'SHA256SUMS.json').read_text())
for relative, expected in checks.items():
    digest = hashlib.sha256()
    with (folder/'Mochi.app/Contents'/relative).open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    assert digest.hexdigest() == expected, relative
version = json.loads((folder/'Mochi.app/Contents/Resources/release.json').read_text())['version']
report = {'version': version, 'checked_files': len(checks), 'cycles': [], 'scope': 'Existing model caches on development Mac; not a clean-machine or long endurance qualification.'}
with tempfile.TemporaryDirectory(prefix='mochi-release-qualification-') as temp:
    app = Path(temp)/'Mochi.app'
    shutil.copytree(folder/'Mochi.app', app, symlinks=True)
    assets = app/'Contents/Resources/companion'
    executable = assets/'runtime/mochi-companion'
    env = {**os.environ, 'PATH':'/usr/bin:/bin', 'MOCHI_HOME': str(assets), 'MOCHI_TEST_EXECUTABLE': str(executable), 'MOCHI_DATA_DIR': str(Path(temp)/'doctor-data')}
    for key in ['PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV', 'MOCHI_CONFIG']:
        env.pop(key, None)
    doctor = subprocess.run([str(executable), '--doctor'], cwd=temp, env=env, check=True, capture_output=True, text=True, timeout=60)
    report['doctor'] = json.loads(doctor.stdout)
    for cycle in range(3):
        print('Cycle', cycle+1, flush=True)
        result = subprocess.run([sys.executable, str(ROOT/'dev/tools/verify_native_bridge.py')], cwd=temp, env={**env, 'MOCHI_TEST_AUDIO':'1', 'MOCHI_TEST_MIC':'1' if cycle == 0 else '0'}, capture_output=True, text=True, timeout=180)
        print(result.stdout, flush=True)
        if result.returncode:
            print(result.stderr, flush=True)
            raise RuntimeError('Acceptance cycle failed; inspect .mochi/native-acceptance.log')
        report['cycles'].append([json.loads(line) for line in result.stdout.splitlines() if line.startswith('{')])
    failure = subprocess.run([sys.executable, str(ROOT/'dev/tools/verify_missing_model.py')], cwd=temp, env=env, check=True, capture_output=True, text=True, timeout=90)
    report['missing_model'] = json.loads(failure.stdout)
(folder/'acceptance.json').write_text(json.dumps(report, indent=2)+'\n')
print('PASS:', folder/'acceptance.json', flush=True)
