import unittest

from source_risk import resolve_source_risk


class SourceRiskTests(unittest.TestCase):
    def test_state_affiliated_outlet_is_flagged(self):
        profile = resolve_source_risk("South China Morning Post")
        self.assertIsNotNone(profile)
        self.assertEqual(profile["state_affiliated"], "China")
        self.assertIn(profile["risk"], {"medium", "high"})

    def test_high_risk_state_media(self):
        profile = resolve_source_risk("Xinhua")
        self.assertIsNotNone(profile)
        self.assertEqual(profile["risk"], "high")
        self.assertEqual(profile["state_affiliated"], "China")

    def test_all_seeded_keys_resolve_to_valid_profiles(self):
        # Guards against typos in any key (e.g. a Russia high-risk entry or a
        # native-script alias) silently leaving a publisher unrated.
        from source_risk import SOURCE_RISK_PROFILES

        self.assertEqual(resolve_source_risk("RT")["state_affiliated"], "Russia")
        self.assertEqual(resolve_source_risk("TASS")["risk"], "high")
        self.assertEqual(resolve_source_risk("Global Times")["risk"], "high")
        self.assertEqual(resolve_source_risk("環球時報")["state_affiliated"], "China")
        for name, profile in SOURCE_RISK_PROFILES.items():
            self.assertIn(profile["risk"], {"medium", "high"}, name)
            self.assertEqual(resolve_source_risk(name), profile, name)

    def test_native_alias_matches_english_profile(self):
        self.assertEqual(resolve_source_risk("新華社"), resolve_source_risk("Xinhua"))

    def test_unrated_publisher_returns_none(self):
        # Ordinary outlets and wire services are deliberately not seeded so the
        # dashboard stays badge-free and news.json lean.
        self.assertIsNone(resolve_source_risk("經濟日報"))
        self.assertIsNone(resolve_source_risk("TechCrunch"))

    def test_blank_publisher_returns_none(self):
        self.assertIsNone(resolve_source_risk(""))
        self.assertIsNone(resolve_source_risk(None))

    def test_whitespace_is_stripped(self):
        self.assertIsNotNone(resolve_source_risk("  Xinhua  "))


if __name__ == "__main__":
    unittest.main()
