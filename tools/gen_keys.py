import os
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

PRIV = Path(os.getenv("SECUREML_SIGNING_KEY",
            Path.home() / ".secureml_keys" / "signing_private.pem"))
PUB = Path("supply_chain/trusted_public_key.pem")

if PRIV.exists():
    raise SystemExit(f"Private key already exists at {PRIV}. Not overwriting.")

PRIV.parent.mkdir(parents=True, exist_ok=True)
key = Ed25519PrivateKey.generate()
PRIV.write_bytes(key.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption()))
PUB.write_bytes(key.public_key().public_bytes(
    serialization.Encoding.PEM,
    serialization.PublicFormat.SubjectPublicKeyInfo))
print("Private key:", PRIV)
print("Public key :", PUB)
