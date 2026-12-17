import os
import sqlite3
import tempfile
from pathlib import Path
import sqlcipher3.dbapi2 as sqlcipher
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC=b"TASSIAR1"
def _key(password,salt):
    if not password or len(password)<12:raise ValueError("كلمة مرور النسخة الاحتياطية يجب أن تكون 12 حرفاً على الأقل.")
    return Scrypt(salt=salt,length=32,n=2**15,r=8,p=1).derive(password.encode("utf-8"))

def _open_encrypted(path,database_key):
    conn=sqlcipher.connect(str(path),timeout=20)
    conn.execute("PRAGMA key = \"x'"+database_key.hex()+"'\"")
    conn.execute("PRAGMA cipher_compatibility=4")
    conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
    return conn

def create_encrypted_backup(database_path,destination,password,database_key):
    source=Path(database_path);destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(suffix=".sqlite3");os.close(fd);tmp_path=Path(tmp)
    try:
        with _open_encrypted(source,database_key) as src:
            src.execute("ATTACH DATABASE ? AS plaintext KEY ''",(str(tmp_path),))
            src.execute("SELECT sqlcipher_export('plaintext')")
            src.execute("DETACH DATABASE plaintext")
        with sqlite3.connect(tmp_path) as dst:
            if dst.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("قاعدة البيانات غير سليمة؛ أُلغي النسخ الاحتياطي.")
        raw=tmp_path.read_bytes()
        import secrets
        salt=secrets.token_bytes(16);nonce=secrets.token_bytes(12)
        encrypted=AESGCM(_key(password,salt)).encrypt(nonce,raw,MAGIC)
        temp=destination.with_suffix(destination.suffix+".tmp")
        try:
            temp.write_bytes(MAGIC+salt+nonce+encrypted)
            os.replace(temp,destination)
        finally:temp.unlink(missing_ok=True)
        return destination
    finally:tmp_path.unlink(missing_ok=True)

def restore_encrypted_backup(backup_path,database_path,password,database_key):
    blob=Path(backup_path).read_bytes()
    if len(blob)<52 or blob[:8]!=MAGIC:raise ValueError("ملف النسخة الاحتياطية غير صالح.")
    salt,nonce,ciphertext=blob[8:24],blob[24:36],blob[36:]
    try:raw=AESGCM(_key(password,salt)).decrypt(nonce,ciphertext,MAGIC)
    except Exception as exc:raise ValueError("كلمة المرور غير صحيحة أو ملف النسخة تالف.") from exc
    destination=Path(database_path);destination.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(suffix=".plain",dir=destination.parent);os.close(fd);plain=Path(name)
    encrypted=destination.with_suffix(destination.suffix+".restore")
    try:
        plain.write_bytes(raw)
        with sqlcipher.connect(str(plain)) as src:
            src.execute("ATTACH DATABASE ? AS encrypted KEY \"x'"+database_key.hex()+"'\"",(str(encrypted),))
            src.execute("SELECT sqlcipher_export('encrypted')")
            src.execute("DETACH DATABASE encrypted")
        with _open_encrypted(encrypted,database_key) as dst:
            if dst.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("قاعدة البيانات داخل النسخة غير سليمة.")
            if not dst.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='tenants'").fetchone():raise ValueError("النسخة لا تحتوي على قاعدة TASSIAR.")
        Path(str(destination)+"-wal").unlink(missing_ok=True)
        Path(str(destination)+"-shm").unlink(missing_ok=True)
        os.replace(encrypted,destination)
    finally:
        plain.unlink(missing_ok=True);encrypted.unlink(missing_ok=True)
