"""Validate a user-selected local model and atomically update only its config key."""
import json
import os
from pathlib import Path
import re
import tempfile
import tomllib
from core.paths import CONFIG_PATH


def configure_model(value, config_path=CONFIG_PATH):
    if not isinstance(value, str) or not value.strip() or len(value) > 4096:
        raise ValueError('Enter the full path to a local GGUF model.')
    model = Path(value.strip()).expanduser().resolve(strict=True)
    if not model.is_file() or model.suffix.lower() != '.gguf':
        raise ValueError('Select a GGUF model file.')
    with model.open('rb') as source:
        if source.read(4) != b'GGUF':
            raise ValueError('This file does not have a valid GGUF header.')
    if model.stat().st_size < 1_000_000:
        raise ValueError('The model file appears incomplete.')
    config_path = Path(config_path)
    text = config_path.read_text()
    section = re.search(r'(?ms)^\[config\.mind\]\s*\n(.*?)(?=^\[|\Z)', text)
    if not section:
        raise ValueError('The companion configuration has no mind section.')
    body = section.group(1)
    line = 'model_path = ' + json.dumps(str(model), ensure_ascii=False)
    body, count = re.subn(r'(?m)^model_path\s*=.*$', lambda _: line, body)
    if not count:
        body += '\n' + line + '\n'
    updated = text[:section.start(1)] + body + text[section.end(1):]
    assert tomllib.loads(updated)['config']['mind']['model_path'] == str(model)
    fd, name = tempfile.mkstemp(prefix='.model-config-', dir=config_path.parent)
    try:
        with os.fdopen(fd, 'w') as target:
            target.write(updated)
            target.flush()
            os.fsync(target.fileno())
        os.replace(name, config_path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    return str(model)
