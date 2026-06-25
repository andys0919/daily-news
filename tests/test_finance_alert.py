import unittest

from news_enrichment import classify_finance_alert


class FinanceAlertTests(unittest.TestCase):
    def test_profit_warning_is_breaking(self):
        self.assertTrue(classify_finance_alert("Acme issues profit warning for Q2"))

    def test_guidance_cut_is_breaking(self):
        self.assertTrue(
            classify_finance_alert("Supplier cuts guidance amid weak demand")
        )

    def test_chinese_alert_terms_are_breaking(self):
        self.assertTrue(classify_finance_alert("某公司財測下修，發出獲利預警"))
        self.assertTrue(classify_finance_alert("XX 公司債券違約，股票停牌"))

    def test_benign_headline_is_not_breaking(self):
        self.assertFalse(classify_finance_alert("台積電法說會釋出樂觀展望"))
        self.assertFalse(classify_finance_alert("Apple unveils new iPhone lineup"))

    def test_negated_keyword_is_not_breaking(self):
        # Exculpatory / resolved phrasings must not trip a Breaking badge.
        self.assertFalse(classify_finance_alert("Company denies any restatement of accounts"))
        self.assertFalse(classify_finance_alert("Lucid resolves Nasdaq delisting threat"))
        self.assertFalse(classify_finance_alert("SEC probe found no wrongdoing at the firm"))
        self.assertFalse(classify_finance_alert("公司否認財測下修，維持全年展望"))

    def test_real_alert_still_fires_when_negator_is_far_away(self):
        # A negation that sits well outside the keyword window must not suppress
        # an unrelated genuine alert later in the text.
        self.assertTrue(
            classify_finance_alert(
                "The lawsuit was dismissed back in 2019 per old archived filings. "
                "Today the company files for bankruptcy."
            )
        )

    def test_empty_text_is_not_breaking(self):
        self.assertFalse(classify_finance_alert(""))
        self.assertFalse(classify_finance_alert(None))


if __name__ == "__main__":
    unittest.main()
