"""Regression coverage for evaluation startup."""
import os
from unittest.mock import Mock, patch

import pytest

from evaluate import configure_tls


@pytest.mark.parametrize('override', ['REQUESTS_CA_BUNDLE', 'CURL_CA_BUNDLE'])
def test_tls_preserves_explicit_ca_bundle(monkeypatch, override):
    monkeypatch.delenv('REQUESTS_CA_BUNDLE', raising=False)
    monkeypatch.delenv('CURL_CA_BUNDLE', raising=False)
    monkeypatch.setenv(override, '/custom/ca.pem')
    with patch('evaluate.ssl.get_default_verify_paths') as defaults:
        configure_tls()
    assert os.environ[override] == '/custom/ca.pem'
    defaults.assert_not_called()


@pytest.mark.parametrize('cafile', ['/system/ca.pem', None])
def test_tls_uses_available_system_trust_store(monkeypatch, cafile):
    monkeypatch.delenv('REQUESTS_CA_BUNDLE', raising=False)
    monkeypatch.delenv('CURL_CA_BUNDLE', raising=False)
    with patch('evaluate.ssl.get_default_verify_paths', return_value=Mock(cafile=cafile)):
        configure_tls()
    assert os.environ.get('REQUESTS_CA_BUNDLE') == cafile
