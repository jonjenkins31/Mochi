"""Failure acceptance: no model must leave the avatar and setup command usable."""
import json, os, queue, subprocess, tempfile, threading, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory(prefix='mochi-missing-model-') as directory:
    data = Path(directory)
    text = (ROOT/'avatar.toml').read_text().replace('~/.cache/jaeger/models/Qwen_Qwen3-1.7B-Q4_K_M.gguf', str(data/'missing.gguf'))
    config = data/'avatar.toml'
    config.write_text(text)
    executable = os.environ.get('MOCHI_TEST_EXECUTABLE')
    command = [executable] if executable else [str(ROOT/'venv/bin/python'), '-m', 'interfaces.stdio_avatar']
    with (data/'backend.log').open('w') as log:
        child = subprocess.Popen(command, cwd=data, env={**os.environ, 'MOCHI_HOME':os.environ.get('MOCHI_HOME',str(ROOT)), 'MOCHI_DATA_DIR':str(data), 'MOCHI_CONFIG':str(config), 'PYTHONPATH':str(ROOT)}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True)
        states = queue.Queue()
        def read():
            for line in child.stdout:
                states.put(json.loads(line))
            states.put({'backend_error':'Exited unexpectedly'})
        threading.Thread(target=read, daemon=True).start()
        def wait(predicate):
            deadline=time.monotonic()+60
            while True:
                state=states.get(timeout=max(.01,deadline-time.monotonic()))
                assert 'backend_error' not in state,state
                if predicate(state):return state
        def send(op,value=None):
            child.stdin.write(json.dumps({'op':op,'value':value})+'\n');child.stdin.flush()
        try:
            state=wait(lambda s:s['conversation']['status']=='error')
            assert state['conversation']['error']
            assert not state['conversation']['listen']
            send('expression','hearts_kiss')
            wait(lambda s:s['avatar']['clip']=='hearts_kiss')
            send('model_path',str(data/'missing.gguf'))
            wait(lambda s:'No such file' in s['conversation']['error'])
            assert config.read_text()==text
            send('stop')
            wait(lambda s:not s['avatar']['clip'])
            child.stdin.close();child.wait(timeout=15)
            assert child.returncode==0
            print(json.dumps({'missing_model_visible':True,'avatar_usable':True,'invalid_selection_preserves_configuration':True,'clean_exit':True}))
        finally:
            if child.poll() is None:child.kill();child.wait()
