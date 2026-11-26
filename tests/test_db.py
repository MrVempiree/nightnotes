import unittest

from nightnotes.db import Database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")

    def tearDown(self):
        self.db.close()

    def test_create_and_fetch_user(self):
        uid = self.db.create_user("lavish", "hash", "salt")
        self.assertIsNotNone(uid)
        user = self.db.get_user_by_username("lavish")
        self.assertEqual(user["id"], uid)

    def test_duplicate_username_returns_none(self):
        self.db.create_user("lavish", "hash", "salt")
        self.assertIsNone(self.db.create_user("lavish", "other", "salt2"))

    def test_session_round_trip(self):
        uid = self.db.create_user("lavish", "hash", "salt")
        self.db.create_session("tok-1", uid)
        self.assertEqual(self.db.get_session_user_id("tok-1"), uid)
        self.db.delete_session("tok-1")
        self.assertIsNone(self.db.get_session_user_id("tok-1"))

    def test_unknown_token_returns_none(self):
        self.assertIsNone(self.db.get_session_user_id("nope"))
        self.assertIsNone(self.db.get_session_user_id(""))

    def test_notes_crud(self):
        uid = self.db.create_user("lavish", "hash", "salt")
        note = self.db.create_note(uid, "First", "hello night")
        self.assertEqual(note["title"], "First")

        updated = self.db.update_note(uid, note["id"], "First v2", "edited")
        self.assertEqual(updated["title"], "First v2")
        self.assertEqual(updated["body"], "edited")

        self.assertTrue(self.db.delete_note(uid, note["id"]))
        self.assertIsNone(self.db.get_note(uid, note["id"]))
        self.assertFalse(self.db.delete_note(uid, note["id"]))

    def test_notes_are_scoped_per_user(self):
        a = self.db.create_user("user-a", "hash", "salt")
        b = self.db.create_user("user-b", "hash", "salt")
        note = self.db.create_note(a, "Private", "only for a")
        self.assertIsNone(self.db.get_note(b, note["id"]))
        self.assertIsNone(self.db.update_note(b, note["id"], "x", "y"))
        self.assertFalse(self.db.delete_note(b, note["id"]))
        self.assertEqual(self.db.list_notes(b), [])

    def test_search_matches_title_and_body(self):
        uid = self.db.create_user("lavish", "hash", "salt")
        self.db.create_note(uid, "Moonlight", "quiet")
        self.db.create_note(uid, "Shopping", "buy moonstone")
        self.db.create_note(uid, "Other", "nothing")
        hits = self.db.list_notes(uid, "moon")
        self.assertEqual(len(hits), 2)


if __name__ == "__main__":
    unittest.main()
