"""
scripts/generate_keys.py — Generate RS256 key pair for JWT signing.

Run once:
  python scripts/generate_keys.py

Keys are saved to:
  keys/private.pem  (KEEP SECRET — never commit to git)
  keys/public.pem   (Can be shared for token verification)
"""
import os
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


def generate_rsa_keypair():
    keys_dir = Path(__file__).parent.parent / "keys"
    keys_dir.mkdir(exist_ok=True)

    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    # Serialize private key
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    )

    # Serialize public key
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )

    # Write keys
    private_path = keys_dir / "private.pem"
    public_path = keys_dir / "public.pem"

    private_path.write_bytes(private_pem)
    public_path.write_bytes(public_pem)

    # Restrict private key permissions (Unix)
    try:
        os.chmod(private_path, 0o600)
    except Exception:
        pass

    print("OK RS256 key pair generated:")
    print(f"   Private key: {private_path}")
    print(f"   Public key:  {public_path}")
    print()
    print("WARNING: NEVER commit private.pem to version control!")
    print("WARNING: Add 'keys/private.pem' to your .gitignore")


if __name__ == "__main__":
    generate_rsa_keypair()
