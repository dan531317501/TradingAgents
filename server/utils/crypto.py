from pathlib import Path

from cryptography.fernet import Fernet


_fernet = None


def init_crypto(key_path: str) -> None:
    global _fernet
    path = Path(key_path)
    if path.exists():
        key = path.read_bytes()
    else:
        key = Fernet.generate_key()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(key)
        path.chmod(0o600)
    _fernet = Fernet(key)


def encrypt(plaintext: str) -> str:
    if _fernet is None:
        raise RuntimeError("Crypto not initialized — call init_crypto() first")
    return _fernet.encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    if _fernet is None:
        raise RuntimeError("Crypto not initialized — call init_crypto() first")
    return _fernet.decrypt(ciphertext.encode()).decode()
