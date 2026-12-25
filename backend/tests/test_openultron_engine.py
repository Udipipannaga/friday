"""OpenUltron opt-in provider boundary; no Ollama or cloud needed."""
from unittest.mock import patch
import pytest
from friday import providers, openultron_engine


def test_explicit_openultron_provider(monkeypatch):
    monkeypatch.setattr(providers.settings, 'provider', 'openultron')
    monkeypatch.setattr(providers.settings, 'model', openultron_engine.MODEL)
    monkeypatch.setattr(openultron_engine, 'available', lambda *_: True)
    provider = providers.get_provider()
    assert isinstance(provider, providers.OpenUltronProvider)
    assert not providers.configuration_missing()
    assert not provider.capabilities.streaming
    fixture = {'text': 'fixture', 'usage': {'prompt_tokens': 2, 'completion_tokens': 1}}
    callback = []
    with patch.object(openultron_engine, 'complete', return_value=fixture):
        result = provider.complete([{'role': 'user', 'content': 'test'}], callback.append)
    assert (result.text, result.input_tokens, result.output_tokens) == ('fixture', 2, 1)
    assert callback == ['fixture']
    with patch.object(openultron_engine, 'complete', side_effect=RuntimeError('unavailable')):
        with pytest.raises(providers.ProviderError):
            provider.complete([{'role': 'user', 'content': 'test'}], callback.append)
    assert callback == ['fixture']


def test_refuse_remote_or_wrong_model(monkeypatch):
    monkeypatch.setattr(openultron_engine.platform, 'system', lambda: 'Windows')
    assert not openultron_engine.available('https://example.invalid', openultron_engine.MODEL)
    assert not openultron_engine.available('http://localhost:8000', 'other:model')
