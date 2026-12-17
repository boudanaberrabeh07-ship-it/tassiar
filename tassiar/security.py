import hashlib
import hmac
import secrets
ITERATIONS = 600_000
ALGORITHM = "pbkdf2_sha256"
def hash_password(password):
    if not isinstance(password,str) or len(password)<12: raise ValueError("كلمة المرور يجب أن تتكون من 12 حرفاً على الأقل.")
    salt=secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),salt,ITERATIONS)
    return ALGORITHM+"$"+str(ITERATIONS)+"$"+salt.hex()+"$"+digest.hex()
def verify_password(password,encoded):
    try:
        algorithm,rounds,salt,expected=encoded.split("$",3)
        rounds=int(rounds)
        if algorithm!=ALGORITHM or rounds<100_000 or rounds>2_000_000:return False
        actual=hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),bytes.fromhex(salt),rounds).hex()
        return hmac.compare_digest(actual,expected)
    except (ValueError,TypeError,AttributeError):return False
