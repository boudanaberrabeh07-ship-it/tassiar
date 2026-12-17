import os
import secrets
from pathlib import Path

def load_or_create_key(key_path, database_exists=False):
    path=Path(key_path)
    if path.exists():
        payload=path.read_bytes()
        if os.name=="nt":
            try:
                import win32crypt
                return win32crypt.CryptUnprotectData(payload,None,None,None,0)[1]
            except Exception as exc:
                raise RuntimeError("تعذر فك حماية مفتاح قاعدة البيانات بحساب Windows الحالي.") from exc
        if len(payload)!=32:raise RuntimeError("ملف مفتاح قاعدة البيانات تالف.")
        return payload
    if database_exists:
        raise RuntimeError("ملف مفتاح قاعدة البيانات مفقود. لا تحذف ملفات TASSIAR ولا تنشئ قاعدة جديدة فوق بياناتك.")
    key=secrets.token_bytes(32)
    if os.name=="nt":
        try:
            import win32crypt
            payload=win32crypt.CryptProtectData(key,"TASSIAR database key",None,None,None,0)
        except Exception as exc:
            raise RuntimeError("تعذر حماية مفتاح قاعدة البيانات عبر Windows DPAPI.") from exc
    else:
        payload=key
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+".tmp")
    temp.write_bytes(payload)
    try:
        if os.name!="nt":os.chmod(temp,0o600)
        os.replace(temp,path)
    finally:temp.unlink(missing_ok=True)
    return key
