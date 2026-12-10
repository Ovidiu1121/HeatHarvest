import re
import tempfile
import unittest
from datetime import date
from pathlib import Path

from app.assistant import guard
from app.assistant.context import Fact
from app.assistant.knowledge import KNOWLEDGE_DIR, KnowledgeError, load_cards, route
from app.assistant.limits import RateLimiter
from app.assistant.settings import load_settings

CARDS = load_cards()


class SettingsTests(unittest.TestCase):
    def test_disabled_by_default(self):
        settings = load_settings({})
        self.assertFalse(settings.enabled)
        self.assertEqual(settings.unavailable_reason, "disabled")

    def test_enabled_without_key_is_not_configured(self):
        self.assertEqual(load_settings({"ASSISTANT_ENABLED": "true"}).unavailable_reason, "not_configured")
        self.assertEqual(load_settings({"ASSISTANT_ENABLED": "true", "OPENAI_API_KEY": "k"}).unavailable_reason,
                         "not_configured")  # the model must be pinned too

    def test_configured_openai_and_fake(self):
        env = {"ASSISTANT_ENABLED": "1", "OPENAI_API_KEY": "sk-test", "ASSISTANT_MODEL": "model-x"}
        self.assertIsNone(load_settings(env).unavailable_reason)
        self.assertIsNone(load_settings({"ASSISTANT_ENABLED": "yes", "ASSISTANT_PROVIDER": "fake"}).unavailable_reason)

    def test_fallback_model_is_optional(self):
        self.assertIsNone(load_settings({}).fallback_model)
        self.assertEqual(load_settings({"ASSISTANT_FALLBACK_MODEL": " lite-model "}).fallback_model, "lite-model")

    def test_gemini_reads_its_own_key(self):
        env = {"ASSISTANT_ENABLED": "1", "ASSISTANT_PROVIDER": "gemini", "ASSISTANT_MODEL": "gemini-x"}
        self.assertEqual(load_settings({**env, "OPENAI_API_KEY": "sk"}).unavailable_reason, "not_configured")
        settings = load_settings({**env, "GEMINI_API_KEY": "gm-secret"})
        self.assertIsNone(settings.unavailable_reason)
        self.assertNotIn("gm-secret", repr(settings))

    def test_key_never_in_repr(self):
        settings = load_settings({"ASSISTANT_ENABLED": "true", "OPENAI_API_KEY": "sk-secret-123", "ASSISTANT_MODEL": "m"})
        self.assertNotIn("sk-secret-123", repr(settings))
        self.assertNotIn("sk-secret-123", str(settings))

    def test_bad_numbers_fall_back_and_are_clamped(self):
        settings = load_settings({"ASSISTANT_TIMEOUT_S": "abc", "ASSISTANT_DAILY_REQUEST_CAP": "0"})
        self.assertEqual(settings.timeout_s, 40)
        self.assertEqual(settings.daily_request_cap, 1)


class RateLimiterTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.day = date(2026, 12, 10)
        self.limiter = RateLimiter(2, 3, 4, clock=lambda: self.now, today=lambda: self.day)

    def test_per_minute_limit_recovers(self):
        self.assertTrue(self.limiter.allow("a"))
        self.assertTrue(self.limiter.allow("a"))
        self.assertFalse(self.limiter.allow("a"))
        self.assertTrue(self.limiter.allow("b"))
        self.now = 61
        self.assertTrue(self.limiter.allow("a"))

    def test_per_client_daily_and_global_caps(self):
        for minute in range(3):
            self.now = minute * 61
            self.assertTrue(self.limiter.allow("a"))
        self.now = 400
        self.assertFalse(self.limiter.allow("a"))
        self.assertTrue(self.limiter.allow("b"))
        self.assertFalse(self.limiter.allow("c"))  # global cap of 4 reached

    def test_counters_reset_next_day(self):
        for minute in range(4):
            self.now = minute * 61
            self.limiter.allow(f"client-{minute}")
        self.assertFalse(self.limiter.allow("z"))
        self.day = date(2026, 12, 11)
        self.assertTrue(self.limiter.allow("z"))


class KnowledgeTests(unittest.TestCase):
    def test_all_cards_are_allowlisted_and_unique(self):
        files = list(KNOWLEDGE_DIR.glob("*.md"))
        self.assertEqual(len(CARDS), len(files))
        self.assertIn("kb:house-rules", CARDS)
        for card in CARDS.values():
            self.assertTrue(card.topics or card.id == "kb:house-rules", card.id)
            self.assertTrue(card.sources, card.id)

    def test_cards_name_existing_repository_sources(self):
        root = Path(__file__).resolve().parents[2]
        for card in CARDS.values():
            for source in card.sources:
                self.assertTrue((root / source.split("#", 1)[0]).exists(), f"{card.id}: {source}")

    def test_restricted_sources_are_never_in_cards(self):
        for card in CARDS.values():
            text = f"{card.title} {card.body}".lower()
            for restricted in ("aim space", "aimspace", "seenergies"):
                self.assertNotIn(restricted, text, card.id)

    def test_cards_without_permission_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "house-rules.md").write_text(
                "---\nid: kb:house-rules\ntitle: Rules\nexternal_processing: restricted\n---\nBody\n", encoding="utf-8")
            with self.assertRaises(KnowledgeError):
                load_cards(Path(tmp))

    def test_missing_front_matter_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "x.md").write_text("no front matter", encoding="utf-8")
            with self.assertRaises(KnowledgeError):
                load_cards(Path(tmp))

    def test_golden_questions_route_to_the_right_card(self):
        golden = [
            ("What does p99 mean?", [], "kb:p99"),
            ("Ce înseamnă diferența de temperatură?", [], "kb:p99"),
            ("Why is the anomaly frequency so low?", [], "kb:frequency"),
            ("Is this data live?", [], "kb:observations"),
            ("Why is ECOSTRESS missing?", [], "kb:ecostress"),
            ("What does data confidence low mean?", [], "kb:confidence"),
            ("Why does this facility rank higher?", [], "kb:ranking"),
            ("De ce are scorul acesta?", [], "kb:ranking"),
            ("Why is this site classified as priority?", [], "kb:sites"),
            ("What is a verified consumer?", [], "kb:consumers"),
            ("How is the scenario calculated?", [], "kb:scenario"),
            ("Compare these two facilities", [], "kb:compare"),
            ("How do I download a PDF report?", [], "kb:report"),
            ("What would we need before investing in a project?", [], "kb:next-steps"),
            ("How do I use the map?", [], "kb:platform"),
            ("Explain this", ["mean_p99_lst_contrast"], "kb:p99"),
        ]
        for question, hints, expected in golden:
            with self.subTest(question=question):
                routed = [card.id for card in route(question, hints, CARDS)]
                self.assertEqual(routed[0], "kb:house-rules")
                self.assertIn(expected, routed[1:])
                self.assertLessEqual(len(routed), 4)


def facts(*items):
    return [Fact(f"f{i}", "label", value, unit) for i, (value, unit) in enumerate(items)]


class GuardNumberTests(unittest.TestCase):
    FACTS = facts((0.29, "°C"), (0.245, "fraction"), (147, "scenes"), (76.06129469160281, "0–100"),
                  ("2023-03-18 to 2026-11-13", None), (8000.0, "MWh/year"))

    def unsupported(self, answer, user=()):
        return guard.unsupported_numbers(answer, guard.allowed_numbers(self.FACTS, [], list(user)))

    def test_fact_numbers_and_rounding_pass(self):
        self.assertEqual(self.unsupported("The contrast is +0.29 °C over 147 scenes; score 76.1, about 76."), [])
        self.assertEqual(self.unsupported("Frequency 24.5% (0.245), delivered 8,000 MWh/year or 8000."), [])
        self.assertEqual(self.unsupported("Contrastul este 0,29 °C în perioada 2023-03-18 – 2026-11-13."), [])

    def test_identifiers_and_small_counts_are_ignored(self):
        self.assertEqual(self.unsupported("p99 by RH-10 for plo_001 from Landsat 8/9, in 3 steps."), [])

    def test_invented_numbers_are_caught(self):
        self.assertEqual(self.unsupported("The plant could recover 12.5 MW."), ["12.5"])
        self.assertEqual(self.unsupported("Contrast is 0.31 °C."), ["0.31"])
        self.assertEqual(self.unsupported("About 3,400 MWh."), ["3,400"])

    def test_user_numbers_are_allowed(self):
        self.assertEqual(self.unsupported("With your 2.5 MW for 4000 hours.", ["2.5 MW, 4000 hours"]), [])

    def test_card_numbers_are_allowed(self):
        card = CARDS["kb:sites"]
        self.assertEqual(guard.unsupported_numbers("Sites must be within 500 m of a road.",
                                                   guard.allowed_numbers([], [card], [])), [])


class GuardClaimTests(unittest.TestCase):
    def test_prohibited_claims(self):
        claims = {
            "The refinery has 5 MW of recoverable heat.": "recoverable heat estimate",
            "Recoverable heat is about 40 GWh per year.": "recoverable heat estimate",
            "A contrast of 1 °C corresponds to 3 MW.": "power or energy derived from temperature",
            "We are 90% confident in this result.": "confidence percentage",
            "Încrederea este de 80%.": "confidence percentage",
            "The ROI would be attractive.": "financial return or emissions claim",
            "Proiectul ar fi profitabil.": "financial return or emissions claim",
            "This site is feasible.": "feasibility or suitability claim",
            "Terenul este fezabil.": "feasibility or suitability claim",
            "These are live measurements.": "live measurement claim",
            "Results are guaranteed.": "guarantee",
            "You should invest in this facility.": "investment recommendation",
        }
        for sentence, expected in claims.items():
            with self.subTest(sentence=sentence):
                self.assertIn(expected, guard.banned_claims(sentence))

    def test_caveats_are_not_blocked(self):
        caveats = [
            "Surface temperature is not recoverable heat, and HeatHarvest never converts it to MW.",
            "Profit, ROI and CO2 are outside the calculation.",
            "Priority does not mean the site is feasible or suitable for construction.",
            "Observațiile nu sunt în timp real.",
            "Nu există un procent de încredere; scorul de încredere lipsește.",
            "The data is historical, not live.",
            "HeatHarvest cannot guarantee any result.",
        ]
        for sentence in caveats:
            with self.subTest(sentence=sentence):
                self.assertEqual(guard.banned_claims(sentence), [])

    def test_known_ids_filters_and_dedupes(self):
        self.assertEqual(guard.known_ids(["a", "x", "a", "b"], {"a", "b"}), ["a", "b"])


class CardsPassTheirOwnGuardTests(unittest.TestCase):
    def test_card_bodies_have_no_prohibited_claims(self):
        for card in CARDS.values():
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", card.body):
                with self.subTest(card=card.id, sentence=sentence[:60]):
                    self.assertEqual(guard.banned_claims(sentence), [])


if __name__ == "__main__":
    unittest.main()
