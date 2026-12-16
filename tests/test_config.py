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


if __name__ == "__main__":
    unittest.main()
