"""Central configuration. Reads .env from the project root with safe defaults."""
import os
import platform
import secrets
import socket
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv, set_key

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
load_dotenv(ENV_PATH)


def _lan_ip() -> str:
    """Best-effort primary outbound LAN IP (no packets are actually sent —
    UDP connect() just resolves routing), used for the phone-pairing URL
    and the TLS cert's SAN list. Falls back to loopback if offline."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def _ensure_auth_token() -> str:
    """A single shared-secret token gates /ws, /telemetry and the plugin
    reload endpoint. Generated once and persisted to .env so it survives
    restarts — this is a single-user app, so one bearer token is enough."""
    token = os.getenv("JARVIS_AUTH_TOKEN", "").strip()
    if token:
        return token
    token = secrets.token_urlsafe(32)
    try:
        set_key(str(ENV_PATH), "JARVIS_AUTH_TOKEN", token)
    except Exception:
        pass  # still usable for this process even if persisting to disk failed
    os.environ["JARVIS_AUTH_TOKEN"] = token
    return token


AUTH_TOKEN = _ensure_auth_token()


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(value: str | None, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _wake_words(value: str | None) -> list[str]:
    raw = value or "jarvis,hey jarvis"
    words = [w.strip().lower() for w in raw.split(",") if w.strip()]
    return words or ["jarvis"]


@dataclass
class Settings:
    # AI brain
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "").strip()
    model: str = os.getenv("JARVIS_MODEL", "claude-sonnet-4-6").strip()
    max_tokens: int = _int(os.getenv("JARVIS_MAX_TOKENS"), 1024)

    # Identity
    name: str = os.getenv("JARVIS_NAME", "JARVIS").strip() or "JARVIS"
    user: str = os.getenv("JARVIS_USER", "Sir").strip() or "Sir"
    wake_words: list[str] = field(default_factory=lambda: _wake_words(os.getenv("JARVIS_WAKE_WORDS")))

    # Server
    host: str = os.getenv("JARVIS_HOST", "0.0.0.0").strip() or "0.0.0.0"
    port: int = _int(os.getenv("JARVIS_PORT"), 8765)

    # Safety / behaviour
    allow_power: bool = _bool(os.getenv("JARVIS_ALLOW_POWER"), False)
    context_turns: int = _int(os.getenv("JARVIS_CONTEXT_TURNS"), 12)

    # Smart home (Home Assistant)
    ha_base_url: str = os.getenv("HA_BASE_URL", "").strip().rstrip("/")
    ha_token: str = os.getenv("HA_TOKEN", "").strip()
    allow_smarthome: bool = _bool(os.getenv("JARVIS_ALLOW_SMARTHOME"), False)
    allow_locks: bool = _bool(os.getenv("JARVIS_ALLOW_LOCKS"), False)

    # Email (Gmail via IMAP/SMTP app password) — read-only unless allowed
    email_imap_host: str = os.getenv("EMAIL_IMAP_HOST", "imap.gmail.com").strip()
    email_smtp_host: str = os.getenv("EMAIL_SMTP_HOST", "smtp.gmail.com").strip()
    email_address: str = os.getenv("EMAIL_ADDRESS", "").strip()
    email_app_password: str = os.getenv("EMAIL_APP_PASSWORD", "").strip()
    email_allow_send: bool = _bool(os.getenv("EMAIL_ALLOW_SEND"), False)

    # Calendar — read-only .ics feed subscription, no OAuth
    calendar_ics_url: str = os.getenv("CALENDAR_ICS_URL", "").strip()

    # Security / network access
    auth_token: str = AUTH_TOKEN
    tls_enabled: bool = _bool(os.getenv("JARVIS_TLS"), True)
    lan_ip: str = field(default_factory=_lan_ip)

    # Paths
    root: Path = ROOT
    frontend_dir: Path = ROOT / "frontend"
    plugins_dir: Path = ROOT / "plugins"
    memory_dir: Path = ROOT / "memory"
    certs_dir: Path = ROOT / "certs"
    cert_path: Path = ROOT / "certs" / "cert.pem"
    key_path: Path = ROOT / "certs" / "key.pem"

    platform: str = platform.system()  # 'Windows' | 'Darwin' | 'Linux'

    @property
    def online(self) -> bool:
        return bool(self.anthropic_api_key)


def _generate_self_signed_cert(cert_path: Path, key_path: Path, lan_ip: str) -> None:
    """A self-signed cert is enough to get a "secure context" in the
    browser (required for mic access off localhost) for a single-user LAN
    app — each device just clicks through one one-time trust warning."""
    import datetime as dt
    import ipaddress

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "JARVIS")])
    san = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    try:
        san.append(x509.IPAddress(ipaddress.ip_address(lan_ip)))
    except ValueError:
        pass

    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=3650))
        .add_extension(x509.SubjectAlternativeName(san), critical=False)
        .sign(key, hashes.SHA256())
    )

    cert_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_bytes(key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ))
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def _ensure_certs(s: "Settings") -> None:
    if not s.tls_enabled or (s.cert_path.exists() and s.key_path.exists()):
        return
    try:
        _generate_self_signed_cert(s.cert_path, s.key_path, s.lan_ip)
    except Exception as exc:
        print(f"  [warn] Could not generate a TLS certificate ({exc}); falling back to plain HTTP.")
        s.tls_enabled = False


settings = Settings()
settings.memory_dir.mkdir(exist_ok=True)
_ensure_certs(settings)
