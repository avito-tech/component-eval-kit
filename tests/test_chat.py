import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from app import ChatChanged, Store
from bot import Conversation


class CheckoutTests(unittest.TestCase):
    def test_checkout_requires_the_version_displayed_to_the_customer(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "pizza.sqlite3"
            store = Store(path)
            session, initial = store.chat(None, "One small Margherita.")
            store = Store(path)
            _, updated = store.chat(session, "Make the small Margherita large.")

            with self.assertRaises(ChatChanged):
                store.chat(session, "Yes.", revision=initial["revision"])
            with self.assertRaises(ChatChanged):
                store.chat(session, "Yes.")
            self.assertIsNone(store.chat(session)[1]["order"])

            _, confirmed = store.chat(session, "Yes.", revision=updated["revision"])
            _, repeated = store.chat(session, "Yes.", revision=updated["revision"])
            self.assertEqual(confirmed["order"]["items"], updated["cart"])
            self.assertEqual(repeated["order"], confirmed["order"])

    def test_revision_cannot_confirm_a_different_conversation(self):
        with TemporaryDirectory() as directory:
            store = Store(Path(directory) / "pizza.sqlite3")
            _, first = store.chat(None, "One small Margherita.")
            session, _ = store.chat(None, "One small Margherita.")

            with self.assertRaises(ChatChanged):
                store.chat(session, "Yes.", revision=first["revision"])
            self.assertIsNone(store.chat(session)[1]["order"])


class ClarificationTests(unittest.TestCase):
    def test_size_clarification_applies_an_explicit_quantity(self):
        conversation = Conversation()
        conversation.turn("A Margherita.", None, None)
        conversation.turn("Two large.", None, None)

        self.assertEqual(conversation.cart, [{"kind": "margherita", "size": "large", "qty": 2}])
        self.assertTrue(conversation.awaiting_confirmation)

    def test_quantity_in_a_size_clarification_is_subject_to_the_cart_limit(self):
        conversation = Conversation()
        conversation.turn("A Margherita.", None, None)
        reply = conversation.turn("Four large.", None, None)

        self.assertIn("limit is 3", reply)
        self.assertEqual(conversation.cart, [])
        self.assertFalse(conversation.awaiting_confirmation)

    def test_new_remove_request_replaces_pending_addition(self):
        conversation = Conversation()
        conversation.turn("One large Pepperoni.", None, None)
        conversation.turn("Add a Pepperoni.", None, None)
        conversation.turn("Remove the large Pepperoni.", None, None)

        self.assertEqual(conversation.cart, [])
        self.assertIsNone(conversation.pending)
        self.assertFalse(conversation.awaiting_confirmation)
