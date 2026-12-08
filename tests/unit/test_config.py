import unittest

from empty_mode_eval.config import ConfigurationError, load_config


class ConfigTests(unittest.TestCase):
    def test_load_config_parses_local_target_without_exposing_values(self) -> None:
        endpoint = "https://example.invalid/openai/v1/"
        deployment = "private-deployment-name"

        config = load_config(
            {
                "EMPTY_MODE_EVAL_AZURE_BASE_URL": endpoint,
                "EMPTY_MODE_EVAL_AZURE_DEPLOYMENT": deployment,
            }
        )

        self.assertEqual(config.azure_base_url, endpoint)
        self.assertEqual(config.azure_deployment, deployment)
        self.assertEqual(config.timeout_seconds, 120)
        self.assertNotIn(endpoint, repr(config))
        self.assertNotIn(deployment, repr(config))

    def test_load_config_requires_both_target_values_without_echoing_them(self) -> None:
        with self.assertRaises(ConfigurationError) as error:
            load_config({})

        message = str(error.exception)
        self.assertIn("EMPTY_MODE_EVAL_AZURE_BASE_URL", message)
        self.assertIn("EMPTY_MODE_EVAL_AZURE_DEPLOYMENT", message)
        self.assertNotIn("https://", message)

    def test_load_config_rejects_non_https_endpoint_without_echoing_value(self) -> None:
        endpoint = "http://secret.invalid/private"

        with self.assertRaises(ConfigurationError) as error:
            load_config(
                {
                    "EMPTY_MODE_EVAL_AZURE_BASE_URL": endpoint,
                    "EMPTY_MODE_EVAL_AZURE_DEPLOYMENT": "deployment",
                }
            )

        self.assertIn("absolute HTTPS URL", str(error.exception))
        self.assertNotIn(endpoint, str(error.exception))

    def test_load_config_rejects_malformed_or_credential_bearing_endpoint(self) -> None:
        endpoints = (
            "https://example.invalid:bad/openai/v1/",
            "https://user:password@example.invalid/openai/v1/",
            "https://example.invalid/openai/v1/?token=private",
        )
        for endpoint in endpoints:
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(ConfigurationError) as error:
                    load_config(
                        {
                            "EMPTY_MODE_EVAL_AZURE_BASE_URL": endpoint,
                            "EMPTY_MODE_EVAL_AZURE_DEPLOYMENT": "deployment",
                        }
                    )

                self.assertIn("absolute HTTPS URL", str(error.exception))
                self.assertNotIn(endpoint, str(error.exception))

    def test_load_config_rejects_blank_deployment_without_echoing_value(self) -> None:
        with self.assertRaises(ConfigurationError) as error:
            load_config(
                {
                    "EMPTY_MODE_EVAL_AZURE_BASE_URL": "https://example.invalid/openai/v1/",
                    "EMPTY_MODE_EVAL_AZURE_DEPLOYMENT": "   ",
                }
            )

        self.assertIn("EMPTY_MODE_EVAL_AZURE_DEPLOYMENT", str(error.exception))

    def test_load_config_rejects_nonpositive_or_nonfinite_timeout(self) -> None:
        for timeout in ("0", "-1", "nan", "inf", "not-a-number"):
            with self.subTest(timeout=timeout):
                with self.assertRaises(ConfigurationError) as error:
                    load_config(
                        {
                            "EMPTY_MODE_EVAL_AZURE_BASE_URL": "https://example.invalid/openai/v1/",
                            "EMPTY_MODE_EVAL_AZURE_DEPLOYMENT": "deployment",
                            "EMPTY_MODE_EVAL_TIMEOUT_SECONDS": timeout,
                        }
                    )

                self.assertIn("EMPTY_MODE_EVAL_TIMEOUT_SECONDS", str(error.exception))
                self.assertNotIn(timeout, str(error.exception))
