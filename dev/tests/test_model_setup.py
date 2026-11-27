from pathlib import Path
import tomllib
import pytest
from core.model_setup import configure_model


def test_model_selection_preserves_other_settings(tmp_path):
    model = tmp_path / 'voice "model".gguf'
    model.write_bytes(b'GGUF' + b'\0' * 1_000_000)
    config = tmp_path / 'avatar.toml'
    config.write_text('[app]\nname="Mochi"\n[config.mind]\nmodel_path="old"\nctx=8192\n[config.tts]\nvoice="af_heart"\n')
    configure_model(str(model), config)
    saved = tomllib.loads(config.read_text())
    assert saved['config']['mind'] == {'model_path': str(model), 'ctx':8192}
    assert saved['config']['tts']['voice'] == 'af_heart'
    assert config.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize('content', [b'not a model', b'GGUFtiny'])
def test_invalid_model_does_not_modify_config(tmp_path, content):
    model = tmp_path / 'bad.gguf'
    model.write_bytes(content)
    config = tmp_path / 'avatar.toml'
    config.write_text('[config.mind]\nmodel_path="old"\n')
    original = config.read_bytes()
    with pytest.raises(ValueError):
        configure_model(str(model), config)
    assert config.read_bytes() == original
