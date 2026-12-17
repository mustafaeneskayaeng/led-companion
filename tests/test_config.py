from pathlib import Path
import tempfile
import unittest

from led_companion.config import Config, load_config, save_config


class ConfigTests(unittest.TestCase):
    def test_local_config_round_trips_without_losing_unicode_or_secrets(self) -> None:
        original = Config(
            panel_address="AA:BB:CC:DD:EE:FF",
            brightness=47,
            spotify_client_id="local-client-id",
            spotify_client_secret="local-client-secret",
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            save_config(original, path)
            restored = load_config(path)

        self.assertEqual(restored, original)

    def test_defaults_do_not_contain_a_personal_panel_address(self) -> None:
        self.assertEqual(Config().panel_address, "")

    def test_language_defaults_to_english_and_round_trips(self) -> None:
        self.assertEqual(Config().language, "en")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            save_config(Config(language="tr", connection_mode="esp32", esp32_url="http://192.168.1.42"), path)
            restored = load_config(path)
            self.assertEqual(restored.language, "tr")
            self.assertEqual(restored.connection_mode, "esp32")
            self.assertEqual(restored.esp32_url, "http://192.168.1.42")

    def test_invalid_language_uses_english(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text('{"language": "fr"}', encoding="utf-8")
            self.assertEqual(load_config(path).language, "en")

    def test_invalid_connection_mode_uses_direct_bluetooth(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text('{"connection_mode": []}', encoding="utf-8")
            self.assertEqual(load_config(path).connection_mode, "pc_ble")


if __name__ == "__main__":
    unittest.main()
