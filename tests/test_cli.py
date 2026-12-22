import subprocess, unittest, os

class TestTheCOREReTCEngine(unittest.TestCase):
    def test_roundtrip_encryption(self):
        test_payload = "Unit Test Zero Knowledge Payload 2026"
        with open("test_in.txt", "w") as f:
            f.write(test_payload)
        
        # Encrypt
        cmd_enc = ["python3", "core/thecore-retc-engine.py", "--passphrase", "TestKey2026", "encrypt", "test_in.txt", "test_out.enc"]
        res_enc = subprocess.run(cmd_enc, capture_output=True, text=True)
        self.assertEqual(res_enc.returncode, 0)
        self.assertTrue(os.path.exists("test_out.enc"))

        # Decrypt
        cmd_dec = ["python3", "core/thecore-retc-engine.py", "--passphrase", "TestKey2026", "decrypt", "test_out.enc", "test_dec.txt"]
        res_dec = subprocess.run(cmd_dec, capture_output=True, text=True)
        self.assertEqual(res_dec.returncode, 0)

        with open("test_dec.txt", "r") as f:
            restored = f.read().strip()
        
        self.assertEqual(restored, test_payload)

        # Cleanup
        for path in ["test_in.txt", "test_out.enc", "test_dec.txt"]:
            if os.path.exists(path):
                os.remove(path)

if __name__ == "__main__":
    unittest.main()
