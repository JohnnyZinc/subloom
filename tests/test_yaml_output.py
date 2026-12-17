import unittest

import yaml

from subloom_console.yaml_output import dump_mihomo_yaml


class MihomoYamlOutputTests(unittest.TestCase):
    def test_quotes_numeric_looking_strings_but_keeps_native_types(self):
        document = {
            "short-id": "4711e3",
            "values": [
                "1.2e3",
                "1e+3",
                ".5e3",
                "-4E-2",
                "09876543",
                "09",
                "0o17",
                "plain",
                "香港 01",
            ],
            "port": 443,
            "enabled": True,
            "ratio": 1.5,
        }
        text = dump_mihomo_yaml(document)
        self.assertIn("short-id: '4711e3'", text)
        self.assertIn("port: 443", text)
        self.assertIn("enabled: true", text)
        self.assertIn("ratio: 1.5", text)
        self.assertIn("- plain", text)

        parsed = yaml.safe_load(text)
        self.assertEqual(parsed, document)


if __name__ == "__main__":
    unittest.main()
