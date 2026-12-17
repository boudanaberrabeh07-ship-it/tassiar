import hashlib, hmac, secrets
ITERATIONS = 310_000
def hash_password(password):
    if len(password) < 10: raise ValueError("كلمة المرور يجب أن تتكون من 10 أحرف على الأقل.")
    salt=secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),salt,ITERATIONS)
    return "pbkdf2_sha256"+"$"+str(ITERATIONS)+"$"+salt.hex()+"$"+digest.hex()
def verify_password(password,encoded):
    try:
        alg,rounds,salt,expected=encoded.split("$",3)
        if alg!="pbkdf2_sha256": return False
        actual=hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),bytes.fromhex(salt),int(rounds)).hex()
        return hmac.compare_digest(actual,expected)
    except (ValueError,TypeError): return False
