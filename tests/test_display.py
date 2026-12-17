import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from led_companion.config import Config
from led_companion.display import Esp32BridgeDisplay, create_panel_display


class BridgeDisplayTests(unittest.TestCase):
    def test_factory_selects_bridge_or_direct_ble(self) -> None:
        self.assertIsInstance(create_panel_display(Config(connection_mode="esp32")), Esp32BridgeDisplay)
        self.assertEqual(type(create_panel_display(Config(connection_mode="pc_ble"))).__name__, "PanelDisplay")

    def test_bridge_connect_requires_panel_connection(self) -> None:
        response = Mock()
        response.json.return_value = {"panel_connected": False}
        response.raise_for_status.return_value = None
        with patch("led_companion.display.requests.get", return_value=response):
            with self.assertRaisesRegex(RuntimeError, "panel is not connected"):
                asyncio.run(Esp32BridgeDisplay(Config(esp32_url="http://bridge.local")).__aenter__())

    def test_bridge_sends_image_bytes_with_format_header(self) -> None:
        response = Mock()
        response.raise_for_status.return_value = None
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "frame.gif"
            image.write_bytes(b"GIF89a-test")
            with patch("led_companion.display.requests.post", return_value=response) as post:
                bridge = Esp32BridgeDisplay(Config(esp32_url="http://bridge.local"))
                asyncio.run(bridge.send_image(image, save_slot=0))

        args, kwargs = post.call_args
        self.assertEqual(args[0], "http://bridge.local/frame")
        self.assertEqual(kwargs["data"], b"GIF89a-test")
        self.assertEqual(kwargs["headers"]["X-Image-Format"], "gif")


if __name__ == "__main__":
    unittest.main()
