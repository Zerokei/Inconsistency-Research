import importlib.util
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import assemble_context_index as assembly


@pytest.mark.parametrize("key", ["via_ir", "via-ir"])
def test_original_foundry_setting_aliases(tmp_path, monkeypatch, key):
    monkeypatch.setattr(assembly, "REPO", tmp_path)
    path = tmp_path / "foundry.toml"
    path.write_text(f'[profile.default]\nsolc="0.8.21"\noptimizer=true\n{key}=true\n')
    pin, settings = assembly.foundry(path)
    assert pin["candidate"] == "0.8.21"
    assert settings == {"optimizer": {"enabled": True}, "viaIR": True}


def test_conflicting_aliases_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(assembly, "REPO", tmp_path)
    path = tmp_path / "foundry.toml"
    path.write_text('[profile.default]\nvia_ir=false\nvia-ir=true\n')
    with pytest.raises(ValueError, match="Conflicting"):
        assembly.foundry(path)
