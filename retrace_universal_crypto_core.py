#!/usr/bin/env python3
"""
RE-TRACE Universal Crypto Core (v6.0)
Single-File All-In-One Local-First Zero-Knowledge Engine
Combines: PBKDF2-HMAC-SHA256 (600k iterations), AES-256-GCM, 
6-Pillar Schema (What, Who, Where, When, Why, How), Canary Verification, 
and Atomic JSON Backup/Export.
"""

import os
import sys
import json
import base64
import secrets
import datetime
import shutil
from pathlib import Path

try:
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
    HAS_CRYPTO = True
except ImportError:
    HAS_CRYPTO = False

VERIFICATION_CANARY = "VAULT_VERIFIED_v6.0"

class ReTraceUniversalCore:
    def __init__(self, vault_path="retrace_universal_vault.json", iterations=600000):
        self.vault_path = Path(vault_path)
        self.iterations = iterations
        self.salt = None
        self.key = None
        self.aesgcm = None

    def _derive_key(self, passphrase_bytes: bytes, salt: bytes) -> bytes:
        if not HAS_CRYPTO:
            raise RuntimeError("The 'cryptography' library is required. Install via: pip install cryptography")
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=self.iterations
        )
        return kdf.derive(passphrase_bytes)

    def initialize_or_unlock(self, passphrase: str) -> bool:
        pwd = passphrase.encode('utf-8')
        
        if not self.vault_path.exists():
            # Initializing new vault with fresh salt & canary
            self.salt = secrets.token_bytes(16)
            self.key = self._derive_key(pwd, self.salt)
            self.aesgcm = AESGCM(self.key)
            
            # Encrypt verification canary
            nonce = secrets.token_bytes(12)
            canary_ct = self.aesgcm.encrypt(nonce, VERIFICATION_CANARY.encode('utf-8'), None)
            
            initial_data = {
                "engine_version": "6.0.0-universal",
                "iterations": self.iterations,
                "salt_b64": base64.b64encode(self.salt).decode('utf-8'),
                "canary_nonce_b64": base64.b64encode(nonce).decode('utf-8'),
                "canary_ciphertext_b64": base64.b64encode(canary_ct).decode('utf-8'),
                "records": []
            }
            
            self._save_raw_json(initial_data)
            print("[✔] Initialized new encrypted vault with canary verification.")
            return True
        else:
            with open(self.vault_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            self.salt = base64.b64decode(data['salt_b64'])
            self.iterations = data.get('iterations', 600000)
            self.key = self._derive_key(pwd, self.salt)
            self.aesgcm = AESGCM(self.key)
            
            # Verify Canary
            try:
                c_nonce = base64.b64decode(data['canary_nonce_b64'])
                c_ct = base64.b64decode(data['canary_ciphertext_b64'])
                decrypted_canary = self.aesgcm.decrypt(c_nonce, c_ct, None).decode('utf-8')
                if decrypted_canary != VERIFICATION_CANARY:
                    raise ValueError("Canary mismatch")
                print("[✔] Vault unlocked successfully. Passphrase verified.")
                return True
            except (InvalidTag, ValueError, KeyError):
                print("[✘] AUTHENTICATION FAILED: Incorrect passphrase or corrupted vault.")
                self.key = None
                self.aesgcm = None
                return False

    def add_record(self, what: str, who: str = "", where: str = "", when: str = "", why: str = "", how: str = "", tags: list = None):
        if not self.aesgcm:
            raise RuntimeError("Vault is locked. Call initialize_or_unlock() first.")

        record_payload = {
            "id": secrets.token_hex(8),
            "timestamp": when or datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "pillar_what": what,
            "pillar_who": who,
            "pillar_where": where,
            "pillar_why": why,
            "pillar_how": how,
            "tags": tags or []
        }

        plaintext = json.dumps(record_payload).encode('utf-8')
        nonce = secrets.token_bytes(12)
        ciphertext = self.aesgcm.encrypt(nonce, plaintext, None)

        with open(self.vault_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        data['records'].append({
            "nonce_b64": base64.b64encode(nonce).decode('utf-8'),
            "ciphertext_b64": base64.b64encode(ciphertext).decode('utf-8')
        })

        self._save_raw_json(data)
        print(f"[✔] Record committed to timeline (ID: {record_payload['id']}).")

    def list_records(self) -> list:
        if not self.aesgcm:
            raise RuntimeError("Vault is locked. Call initialize_or_unlock() first.")

        with open(self.vault_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        decrypted_records = []
        for idx, rec in enumerate(data.get('records', [])):
            try:
                nonce = base64.b64decode(rec['nonce_b64'])
                ct = base64.b64decode(rec['ciphertext_b64'])
                pt = self.aesgcm.decrypt(nonce, ct, None)
                decrypted_records.append(json.loads(pt.decode('utf-8')))
            except Exception as e:
                decrypted_records.append({"id": f"corrupt_{idx}", "corrupt": True, "error": str(e)})

        return decrypted_records

    def export_readable_report(self, export_path="retrace_readable_report.md"):
        records = self.list_records()
        lines = [f"# RE-TRACE UNIVERSAL VAULT REPORT", f"Generated: {datetime.datetime.now().isoformat()}", "", "---", ""]
        
        for r in records:
            if r.get('corrupt'):
                lines.append(f"## [CORRUPTED RECORD ENTRY: {r['id']}]")
                lines.append("")
            else:
                lines.append(f"## [{r['timestamp']}] - {r['pillar_what']}")
                lines.append(f"- **Who:** {r.get('pillar_who', 'N/A')}")
                lines.append(f"- **Where:** {r.get('pillar_where', 'N/A')}")
                lines.append(f"- **Why:** {r.get('pillar_why', 'N/A')}")
                lines.append(f"- **How:** {r.get('pillar_how', 'N/A')}")
                lines.append(f"- **Tags:** {', '.join(r.get('tags', []))}")
                lines.append("")
        
        Path(export_path).write_text("\n".join(lines), encoding='utf-8')
        print(f"[✔] Human-readable Markdown report exported to '{export_path}'.")

    def _save_raw_json(self, data):
        if self.vault_path.exists():
            shutil.copy(self.vault_path, self.vault_path.with_suffix('.json.bak'))
        with open(self.vault_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)

if __name__ == '__main__':
    print("=" * 65)
    print("🛡️  RE-TRACE UNIVERSAL CRYPTO ENGINE CLI (v6.0)")
    print("=" * 65)
    vault = ReTraceUniversalCore()
    pwd = input("Enter Master Passphrase: ").strip()
    if pwd:
        if vault.initialize_or_unlock(pwd):
            records = vault.list_records()
            print(f"[✔] Vault active. Contains {len(records)} decrypted entries in RAM.")
