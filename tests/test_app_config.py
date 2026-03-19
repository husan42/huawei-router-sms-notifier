import unittest

from src.app_config import load_settings


class LoadSettingsTests(unittest.TestCase):
    def test_load_settings_does_not_fall_back_when_given_empty_mapping(self):
        with self.assertRaisesRegex(ValueError, "HUAWEI_ROUTER_IP_ADDRESS"):
            load_settings({})

    def test_load_settings_requires_router_credentials(self):
        with self.assertRaisesRegex(ValueError, "HUAWEI_ROUTER_IP_ADDRESS"):
            load_settings(
                {
                    "HUAWEI_ROUTER_ACCOUNT": "admin",
                    "HUAWEI_ROUTER_PASSWORD": "secret",
                    "DELAY_SECOND": "20",
                    "MAIL_RECIPIENT": "user@example.com",
                }
            )

    def test_load_settings_requires_mail_recipient(self):
        with self.assertRaisesRegex(ValueError, "MAIL_RECIPIENT"):
            load_settings(
                {
                    "HUAWEI_ROUTER_IP_ADDRESS": "192.168.8.1",
                    "HUAWEI_ROUTER_ACCOUNT": "admin",
                    "HUAWEI_ROUTER_PASSWORD": "secret",
                    "DELAY_SECOND": "20",
                }
            )

    def test_load_settings_uses_defaults_for_optional_values(self):
        settings = load_settings(
            {
                "HUAWEI_ROUTER_IP_ADDRESS": "192.168.8.1",
                "HUAWEI_ROUTER_ACCOUNT": "admin",
                "HUAWEI_ROUTER_PASSWORD": "secret",
                "DELAY_SECOND": "20",
                "MAIL_RECIPIENT": "user@example.com",
            }
        )

        self.assertEqual(450, settings.max_sms_inbox)
        self.assertEqual(10, settings.router_timeout)
        self.assertEqual(["中国海关", "中国文化", "中国台湾"], settings.skip_keywords)
        self.assertIsNone(settings.telegram_token)
        self.assertIsNone(settings.telegram_chat_id)
        self.assertFalse(settings.test_mode_latest_sms)
        self.assertEqual("zh_TW", settings.locale)

    def test_load_settings_uses_configured_threshold_and_skip_keywords(self):
        settings = load_settings(
            {
                "HUAWEI_ROUTER_IP_ADDRESS": "192.168.8.1",
                "HUAWEI_ROUTER_ACCOUNT": "admin",
                "HUAWEI_ROUTER_PASSWORD": "secret",
                "DELAY_SECOND": "20",
                "MAX_SMS_INBOX": "400",
                "MAIL_RECIPIENT": "user@example.com",
                "SKIP_KEYWORDS": "foo, bar ,,baz",
                "TELEGRAM_TOKEN": "bot-token",
                "TELEGRAM_CHAT_ID": "123456",
                "TEST_MODE_LATEST_SMS": "true",
            }
        )

        self.assertEqual(400, settings.max_sms_inbox)
        self.assertEqual(["foo", "bar", "baz"], settings.skip_keywords)
        self.assertEqual("bot-token", settings.telegram_token)
        self.assertEqual("123456", settings.telegram_chat_id)
        self.assertTrue(settings.test_mode_latest_sms)

    def test_load_settings_rejects_invalid_positive_integers(self):
        with self.assertRaisesRegex(ValueError, "DELAY_SECOND"):
            load_settings(
                {
                    "HUAWEI_ROUTER_IP_ADDRESS": "192.168.8.1",
                    "HUAWEI_ROUTER_ACCOUNT": "admin",
                    "HUAWEI_ROUTER_PASSWORD": "secret",
                    "DELAY_SECOND": "0",
                    "MAIL_RECIPIENT": "user@example.com",
                }
            )


if __name__ == "__main__":
    unittest.main()
