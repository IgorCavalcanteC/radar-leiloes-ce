"""Criptografa os dados publicados no GitHub Pages (AES-256-GCM, chave PBKDF2-SHA256).
O site descriptografa no navegador com a mesma senha (WebCrypto)."""
import base64
import gzip
import json
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ITER = 310_000
b64 = lambda b: base64.b64encode(b).decode()


def _chave(senha: str, salt: bytes) -> bytes:
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(senha.encode())


def cifrar(obj, senha: str) -> dict:
    salt, iv = os.urandom(16), os.urandom(12)
    dados = gzip.compress(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode())
    ct = AESGCM(_chave(senha, salt)).encrypt(iv, dados, None)
    return {"v": 1, "iter": ITER, "salt": b64(salt), "iv": b64(iv), "ct": b64(ct)}


def decifrar(env: dict, senha: str):
    salt, iv, ct = (base64.b64decode(env[k]) for k in ("salt", "iv", "ct"))
    return json.loads(gzip.decompress(AESGCM(_chave(senha, salt)).decrypt(iv, ct, None)))
