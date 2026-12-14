import hashlib
from pathlib import Path


def data_sha(folder: str) -> str:
    root = Path(folder)
    digest = hashlib.sha256()
    for path in sorted((p for p in root.rglob('*') if p.is_file()), key=lambda p: p.relative_to(root).as_posix()):
        file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        digest.update(f'{path.relative_to(root).as_posix()}\n{file_hash}\n'.encode('utf-8'))
    return digest.hexdigest()
