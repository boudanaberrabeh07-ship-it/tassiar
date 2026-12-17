import os
import sqlite3
import tempfile
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC=b"TASSIAR1"
def _key(password,salt):
    if not password or len(password)<12:raise ValueError("كلمة مرور النسخة الاحتياطية يجب أن تكون 12 حرفاً على الأقل.")
    return Scrypt(salt=salt,length=32,n=2**15,r=8,p=1).derive(password.encode("utf-8"))

def create_encrypted_backup(database_path,destination,password):
    source=Path(database_path);destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(suffix=".sqlite3");os.close(fd);tmp_path=Path(tmp)
    try:
        with sqlite3.connect(source) as src,sqlite3.connect(tmp_path) as dst:
            src.backup(dst)
            result=dst.execute("PRAGMA integrity_check").fetchone()[0]
            if result!="ok":raise ValueError("قاعدة البيانات غير سليمة؛ أُلغي النسخ الاحتياطي.")
        raw=tmp_path.read_bytes()
        import secrets
        salt=secrets.token_bytes(16);nonce=secrets.token_bytes(12)
        encrypted=AESGCM(_key(password,salt)).encrypt(nonce,raw,MAGIC)
        temp=destination.with_suffix(destination.suffix+".tmp")
        try:
            temp.write_bytes(MAGIC+salt+nonce+encrypted)
            os.replace(temp,destination)
        finally:
            temp.unlink(missing_ok=True)
        return destination
    finally:
        tmp_path.unlink(missing_ok=True)

def restore_encrypted_backup(backup_path,database_path,password):
    blob=Path(backup_path).read_bytes()
    if len(blob)<52 or blob[:8]!=MAGIC:raise ValueError("ملف النسخة الاحتياطية غير صالح.")
    salt,nonce,ciphertext=blob[8:24],blob[24:36],blob[36:]
    try:raw=AESGCM(_key(password,salt)).decrypt(nonce,ciphertext,MAGIC)
    except Exception as exc:raise ValueError("كلمة المرور غير صحيحة أو ملف النسخة تالف.") from exc
    destination=Path(database_path);destination.parent.mkdir(parents=True,exist_ok=True)
    temp=destination.with_suffix(destination.suffix+".restore")
    try:
        Path(str(destination)+"-wal").unlink(missing_ok=True)
        Path(str(destination)+"-shm").unlink(missing_ok=True)
        temp.write_bytes(raw)
        with sqlite3.connect(temp) as conn:
            if conn.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("قاعدة البيانات داخل النسخة غير سليمة.")
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='tenants'").fetchone():raise ValueError("النسخة لا تحتوي على قاعدة TASSIAR.")
        os.replace(temp,destination)
    finally:temp.unlink(missing_ok=True)
