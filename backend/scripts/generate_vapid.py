"""Generate VAPID public/private keys for Web Push notifications."""
from py_vapid import Vapid

if __name__ == "__main__":
    v = Vapid()
    v.generate_keys()
    pub = v.public_key.public_bytes_raw if hasattr(v.public_key, "public_bytes_raw") else None
    print("VAPID_PUBLIC_KEY=" + v.public_pem().decode().strip().replace("\n", "\\n"))
    print("VAPID_PRIVATE_KEY=" + v.private_pem().decode().strip().replace("\n", "\\n"))
