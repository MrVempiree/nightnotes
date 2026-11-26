import unittest

from nightnotes import auth


class HashPasswordTests(unittest.TestCase):
    def test_hash_is_deterministic_with_same_salt(self):
        h1, salt = auth.hash_password("correct horse battery")
        h2, _ = auth.hash_password("correct horse battery", salt)
        self.assertEqual(h1, h2)

    def test_different_passwords_hash_differently(self):
        h1, salt = auth.hash_password("password-one")
        h2, _ = auth.hash_password("password-two", salt)
        self.assertNotEqual(h1, h2)

    def test_salts_are_random(self):
        _, s1 = auth.hash_password("same-password")
        _, s2 = auth.hash_password("same-password")
        self.assertNotEqual(s1, s2)

    def test_verify_accepts_correct_password(self):
        digest, salt = auth.hash_password("open-sesame-9")
        self.assertTrue(auth.verify_password("open-sesame-9", digest, salt))

    def test_verify_rejects_wrong_password(self):
        digest, salt = auth.hash_password("open-sesame-9")
        self.assertFalse(auth.verify_password("open-sesame-8", digest, salt))


class TokenTests(unittest.TestCase):
    def test_tokens_are_unique_and_long(self):
        t1, t2 = auth.new_token(), auth.new_token()
        self.assertNotEqual(t1, t2)
        self.assertGreater(len(t1), 30)


class ValidationTests(unittest.TestCase):
    def test_valid_username(self):
        self.assertIsNone(auth.validate_username("lavish_99"))

    def test_invalid_usernames(self):
        for bad in ("", "ab", "has space", "x" * 40, 123):
            self.assertIsNotNone(auth.validate_username(bad))

    def test_valid_password(self):
        self.assertIsNone(auth.validate_password("12345678"))

    def test_short_password_rejected(self):
        self.assertIsNotNone(auth.validate_password("short"))

    def test_non_string_password_rejected(self):
        self.assertIsNotNone(auth.validate_password(None))


if __name__ == "__main__":
    unittest.main()
