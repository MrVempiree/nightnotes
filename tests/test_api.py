import unittest

from nightnotes import api
from nightnotes.db import Database


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")

    def tearDown(self):
        self.db.close()

    def _register(self, username="lavish", password="night-pass-1"):
        status, payload = api.register(
            self.db, {"username": username, "password": password}
        )
        self.assertEqual(status, 201)
        return payload["token"]

    def test_register_returns_token(self):
        token = self._register()
        status, payload = api.me(self.db, token)
        self.assertEqual(status, 200)
        self.assertEqual(payload["username"], "lavish")

    def test_register_rejects_weak_input(self):
        status, _ = api.register(self.db, {"username": "x", "password": "short"})
        self.assertEqual(status, 400)

    def test_register_duplicate_username_conflicts(self):
        self._register()
        status, _ = api.register(
            self.db, {"username": "lavish", "password": "another-pass"}
        )
        self.assertEqual(status, 409)

    def test_login_success_and_failure(self):
        self._register()
        status, payload = api.login(
            self.db, {"username": "lavish", "password": "night-pass-1"}
        )
        self.assertEqual(status, 200)
        self.assertIn("token", payload)

        status, _ = api.login(
            self.db, {"username": "lavish", "password": "wrong-password"}
        )
        self.assertEqual(status, 401)

        status, _ = api.login(
            self.db, {"username": "ghost", "password": "night-pass-1"}
        )
        self.assertEqual(status, 401)

    def test_logout_invalidates_token(self):
        token = self._register()
        status, _ = api.logout(self.db, token)
        self.assertEqual(status, 200)
        status, _ = api.me(self.db, token)
        self.assertEqual(status, 401)

    def test_me_with_vanished_user_row_returns_401_not_a_crash(self):
        # Regression: me() subscripted the user row without a None check,
        # so a session whose user row had vanished raised TypeError.
        token = self._register()
        user_id = self.db.get_session_user_id(token)
        self.assertIsNotNone(user_id)
        self.db.conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        self.db.conn.commit()
        status, payload = api.me(self.db, token)
        self.assertEqual(status, 401)
        self.assertIn("error", payload)
        # The stale session is dropped, so the token stays invalid.
        self.assertIsNone(self.db.get_session_user_id(token))

    def test_notes_require_auth(self):
        for call in (
            lambda: api.list_notes(self.db, None),
            lambda: api.create_note(self.db, "bad", {"title": "t"}),
            lambda: api.get_note(self.db, None, 1),
            lambda: api.update_note(self.db, None, 1, {"title": "t"}),
            lambda: api.delete_note(self.db, None, 1),
        ):
            status, _ = call()
            self.assertEqual(status, 401)

    def test_note_lifecycle(self):
        token = self._register()
        status, payload = api.create_note(
            self.db, token, {"title": "First", "body": "hello"}
        )
        self.assertEqual(status, 201)
        note_id = payload["note"]["id"]

        status, payload = api.list_notes(self.db, token)
        self.assertEqual([n["id"] for n in payload["notes"]], [note_id])

        status, payload = api.update_note(
            self.db, token, note_id, {"title": "First v2", "body": "edited"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["note"]["title"], "First v2")

        status, payload = api.get_note(self.db, token, note_id)
        self.assertEqual(payload["note"]["body"], "edited")

        status, _ = api.delete_note(self.db, token, note_id)
        self.assertEqual(status, 200)
        status, _ = api.get_note(self.db, token, note_id)
        self.assertEqual(status, 404)

    def test_note_validation(self):
        token = self._register()
        status, _ = api.create_note(self.db, token, {"title": "  ", "body": "x"})
        self.assertEqual(status, 400)
        status, _ = api.create_note(
            self.db, token, {"title": "ok", "body": "x" * (api.MAX_BODY_LENGTH + 1)}
        )
        self.assertEqual(status, 400)

    def test_search_via_api(self):
        token = self._register()
        api.create_note(self.db, token, {"title": "Moonlight", "body": "quiet"})
        api.create_note(self.db, token, {"title": "Errands", "body": "buy milk"})
        status, payload = api.list_notes(self.db, token, "moon")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["notes"]), 1)

    def test_users_cannot_touch_each_others_notes(self):
        token_a = self._register("user-a", "password-a1")
        token_b = self._register("user-b", "password-b1")
        _, payload = api.create_note(
            self.db, token_a, {"title": "Private", "body": "secret"}
        )
        note_id = payload["note"]["id"]
        self.assertEqual(api.get_note(self.db, token_b, note_id)[0], 404)
        self.assertEqual(
            api.update_note(self.db, token_b, note_id, {"title": "x"})[0], 404
        )
        self.assertEqual(api.delete_note(self.db, token_b, note_id)[0], 404)


if __name__ == "__main__":
    unittest.main()
