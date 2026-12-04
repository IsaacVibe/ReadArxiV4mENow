"""Verified HTTPS for arXiv, shared by the list, RSS, OAI and ID readers."""
import os
import ssl
import sys
import urllib.request
from typing import Optional


class CertificateError(RuntimeError):
    pass


def check_certificate_error(error):
    cause = getattr(error, 'reason', error)
    if isinstance(cause, ssl.SSLCertVerificationError):
        raise CertificateError(
            f'HTTPS 证书验证失败（{cause}）。当前 Python：{sys.executable}。'
            '请检查当前环境的证书配置；若单位要求专用 CA，可用 RAVEN_SSL_CA_BUNDLE 指定可信 PEM 文件。'
        ) from error


def resolve_ca_bundle_path(cli_ca_bundle: Optional[str]) -> Optional[str]:
    return cli_ca_bundle or os.environ.get('RAVEN_SSL_CA_BUNDLE') or os.environ.get('SSL_CERT_FILE')


def create_ssl_context(ca_bundle_path: Optional[str], insecure: bool):
    if insecure:  # Existing explicit opt-in only; never used as a recovery path.
        return ssl._create_unverified_context()
    explicit = resolve_ca_bundle_path(ca_bundle_path)
    if explicit:
        try:
            return ssl.create_default_context(cafile=explicit)
        except OSError as error:
            raise CertificateError(f'无法加载指定的 CA 文件 {explicit}：{error}') from error
    if sys.platform == 'darwin' and sys.version_info >= (3, 10):
        try:
            import truststore
        except ImportError:
            pass
        else:
            return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def create_opener(ca_bundle_path: Optional[str], insecure: bool):
    return urllib.request.build_opener(urllib.request.HTTPSHandler(context=create_ssl_context(ca_bundle_path, insecure)))
