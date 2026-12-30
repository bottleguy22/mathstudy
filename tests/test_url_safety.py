import pytest

from core.url_safety import UnsafeBaseUrl, validate_base_url


def test_allows_ollama_loopback():
    assert validate_base_url("http://127.0.0.1:11434", provider_kind="ollama") == "http://127.0.0.1:11434"


def test_blocks_private_ip_for_cloud_provider():
    with pytest.raises(UnsafeBaseUrl):
        validate_base_url("http://127.0.0.1:8080/v1", provider_kind="openai_api")


def test_blocks_link_local_metadata_even_for_local_provider():
    with pytest.raises(UnsafeBaseUrl):
        validate_base_url("http://169.254.169.254/latest/meta-data", provider_kind="ollama")


def test_allows_public_ip():
    assert validate_base_url("https://8.8.8.8", provider_kind="openai_api") == "https://8.8.8.8"


def test_blocks_private_network_ranges():
    for url in ("http://10.0.0.1", "http://192.168.1.1", "http://172.16.0.1"):
        with pytest.raises(UnsafeBaseUrl):
            validate_base_url(url, provider_kind="openai_api")


def test_rejects_non_http_scheme_and_credentials():
    with pytest.raises(UnsafeBaseUrl):
        validate_base_url("file:///etc/passwd", provider_kind="openai_api")
    with pytest.raises(UnsafeBaseUrl):
        validate_base_url("http://user:pass@example.com", provider_kind="openai_api")


def test_empty_base_url_allowed():
    assert validate_base_url("") == ""