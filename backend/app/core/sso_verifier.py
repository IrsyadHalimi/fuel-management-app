import base64
import json
import os
import time
import urllib.request
from typing import Any, Dict, Optional

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

_JWKS_CACHE: Optional[dict] = None
_JWKS_CACHED_AT: float = 0.0
_JWKS_TTL_SECONDS = 300.0


def _b64url_decode(data: str) -> bytes:
    rem = len(data) % 4
    if rem:
        data += "=" * (4 - rem)
    return base64.urlsafe_b64decode(data.encode("ascii"))


def _get_header(token: str) -> dict:
    parts = token.split(".")
    if len(parts) != 3:
        return {}
    try:
        return json.loads(_b64url_decode(parts[0]).decode("utf-8"))
    except Exception:
        return {}


def is_rs256_token(token: str) -> bool:
    return _get_header(token).get("alg") == "RS256"


def _fetch_jwks(force_refresh: bool = False) -> dict:
    global _JWKS_CACHE, _JWKS_CACHED_AT
    now = time.monotonic()
    if not force_refresh and _JWKS_CACHE and (now - _JWKS_CACHED_AT) < _JWKS_TTL_SECONDS:
        return _JWKS_CACHE

    jwks_url = os.getenv("OIDC_JWKS_URL", "http://127.0.0.1:8008/.well-known/jwks.json")
    try:
        with urllib.request.urlopen(jwks_url, timeout=3.0) as resp:
            _JWKS_CACHE = json.loads(resp.read().decode("utf-8"))
            _JWKS_CACHED_AT = now
            return _JWKS_CACHE
    except Exception as exc:
        if _JWKS_CACHE:
            return _JWKS_CACHE
        raise ValueError(f"Unable to reach Identity Provider JWKS at {jwks_url}") from exc


def _jwk_to_rsa_public_key(jwk: dict):
    n_int = int.from_bytes(_b64url_decode(jwk["n"]), "big")
    e_int = int.from_bytes(_b64url_decode(jwk["e"]), "big")
    return rsa.RSAPublicNumbers(e_int, n_int).public_key()


def verify_rs256_token(token: str) -> Dict[str, Any]:
    """
    Zero-Trust cryptographic verification of an RS256 OIDC JWT using the
    Identity Provider public JWKS (RFC 7517). Works with zero JWT library coupling.
    """
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Malformed JWT")

    header = _get_header(token)
    if header.get("alg") != "RS256":
        raise ValueError("Unsupported JWT algorithm")

    kid = header.get("kid")
    jwks = _fetch_jwks(force_refresh=False)
    keys = jwks.get("keys", [])
    matching = [k for k in keys if (not kid or k.get("kid") == kid) and k.get("kty") == "RSA"]
    if not matching:
        jwks = _fetch_jwks(force_refresh=True)
        keys = jwks.get("keys", [])
        matching = [k for k in keys if (not kid or k.get("kid") == kid) and k.get("kty") == "RSA"]
    if not matching:
        raise ValueError("No matching RSA signing key found in JWKS")

    signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
    signature = _b64url_decode(parts[2])

    verified = False
    for jwk in matching:
        try:
            pub = _jwk_to_rsa_public_key(jwk)
            pub.verify(signature, signing_input, padding.PKCS1v15(), hashes.SHA256())
            verified = True
            break
        except Exception:
            continue

    if not verified:
        raise ValueError("Invalid RS256 JWT signature")

    try:
        claims = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
    except Exception as exc:
        raise ValueError("Malformed JWT payload") from exc

    now = int(time.time())
    exp = claims.get("exp")
    if exp is None or int(exp) < now:
        raise ValueError("SSO token has expired")

    expected_iss = os.getenv("OIDC_ISSUER", "http://127.0.0.1:8008")
    expected_aud = os.getenv("OIDC_AUDIENCE", "mining-operations-platform")
    if claims.get("iss") != expected_iss:
        raise ValueError("Invalid token issuer")
    aud = claims.get("aud")
    if isinstance(aud, list):
        if expected_aud not in aud:
            raise ValueError("Invalid token audience")
    elif aud != expected_aud:
        raise ValueError("Invalid token audience")

    if claims.get("type") != "access":
        raise ValueError("Invalid token type")

    return claims
