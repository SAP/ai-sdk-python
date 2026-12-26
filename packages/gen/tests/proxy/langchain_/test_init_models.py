import unittest
import unittest.mock
from datetime import datetime
from unittest.mock import MagicMock

import pytest

from gen_ai_hub.proxy.core.proxy_clients import get_proxy_client, proxy_version_context
from gen_ai_hub.proxy.gen_ai_hub_proxy.client import Deployment
from gen_ai_hub.proxy.langchain import amazon, google_genai, openai
from gen_ai_hub.proxy.langchain.init_models import (
    ModelType,
    init_embedding_model,
    init_llm,
)

EMBEDDING_TEST_MODELS_TO_MODEL_CLASS_MAP = {
    "gemini-embedding": google_genai.GoogleGenerativeAIEmbeddings,
    "text-embedding-3-small": openai.OpenAIEmbeddings,
    "nvidia--llama-3.2-nv-embedqa-1b": openai.OpenAIEmbeddings,
}

LLM_TEST_MODELS_MODEL_CLASS_MAP = {
    "amazon--nova-micro": amazon.ChatBedrockConverse,
    "anthropic--claude-4-sonnet": amazon.ChatBedrockConverse,
    "gemini-2.5-flash-lite": google_genai.ChatGoogleGenerativeAI,
    "gpt-5": openai.ChatOpenAI,
    "mistralai--mistral-small-instruct": openai.ChatOpenAI,
}

TEST_MODELS = list(EMBEDDING_TEST_MODELS_TO_MODEL_CLASS_MAP.keys()) + list(
    LLM_TEST_MODELS_MODEL_CLASS_MAP.keys()
)


class TestInitModels(unittest.TestCase):
    @staticmethod
    def create_deployment(model_name: str):
        return Deployment(
            url=f"https://api.ai.internalprod.eu-central-1.aws.ml.hana.ondemand.com/v2/inference/deployments/{model_name}-url",
            deployment_id=f"{model_name}-deployment_id",
            config_name=f"{model_name}-config_name",
            config_id=f"{model_name}-config_id",
            model_name=model_name,
            model_version="latest",
            additonal_parameters={"model_type": str(ModelType.LLM)},
            created_at=datetime.now(),
        )

    @staticmethod
    def create_gen_ai_hub_deployments():
        deployments = []
        for model in TEST_MODELS:
            deployments.append(TestInitModels.create_deployment(model_name=model))
        return deployments

    @classmethod
    def setUpClass(cls) -> None:
        with proxy_version_context("gen-ai-hub"):
            cls.proxy_client = get_proxy_client(
                base_url="https://api.gen-ai.io",
                auth_url="https://auth.gen-ai.io",
                client_id="XXX",
                client_secret="XXX",
                resource_group="XXX",
            )
        cls.proxy_client._deployments = cls.create_gen_ai_hub_deployments()
        cls.proxy_client._get_scenario_deployments = MagicMock()
        cls.llm = LLM_TEST_MODELS_MODEL_CLASS_MAP
        cls.emb = EMBEDDING_TEST_MODELS_TO_MODEL_CLASS_MAP

    def setUp(self):
        self.proxy_client._get_scenario_deployments.reset_mock()

    def test_init_embedding_model(self):
        for model_name, model_class in self.emb.items():
            model = init_embedding_model(model_name, proxy_client=self.proxy_client)
            self.assertIsInstance(model, model_class)

    def test_init_llm_without_proxy_client(self):
        """init_llm should fall back to get_proxy_client() when proxy_client is not passed."""
        with unittest.mock.patch(
            "gen_ai_hub.proxy.langchain.init_models.get_proxy_client",
            return_value=self.proxy_client,
        ):
            model = init_llm("gpt-5")
        self.assertIsInstance(model, openai.ChatOpenAI)

    def test_init_embedding_model_without_proxy_client(self):
        """init_embedding_model should fall back to get_proxy_client() when proxy_client is not passed."""
        with unittest.mock.patch(
            "gen_ai_hub.proxy.langchain.init_models.get_proxy_client",
            return_value=self.proxy_client,
        ):
            model = init_embedding_model("text-embedding-3-small")
        self.assertIsInstance(model, openai.OpenAIEmbeddings)

    def test_init_llm(self):
        model_kwargs = {"top_k": 3}
        for model_name, model_class in self.llm.items():
            initiated_model = init_llm(
                model_name, proxy_client=self.proxy_client, **model_kwargs
            )
            self.assertIsInstance(initiated_model, model_class)

    def test_init_llm_without_parameters(self):
        """init_llm should initialize each provider's model when no sampling
        parameters are passed (google, openai, amazon anthropic + titan)."""
        for model_name, model_class in self.llm.items():
            initiated_model = init_llm(model_name, proxy_client=self.proxy_client)
            self.assertIsInstance(initiated_model, model_class)

    def _recording_init_func(self):
        calls = []

        def init_func(proxy_client, deployment, **kwargs):
            calls.append(kwargs)
            return object()

        return init_func, calls

    def test_init_llm_forwards_all_parameters_unfiltered(self):
        init_func, calls = self._recording_init_func()
        init_llm("gpt-5", proxy_client=self.proxy_client, init_func=init_func)
        self.assertEqual(calls[-1], {})

        params = {
            "temperature": 0.2,
            "max_tokens": 5,
            "top_k": 3,
            "top_p": 0.9,
            "stop_sequences": ["x"],
            "model_id": "",
            "config": "my-config",
            "any_new_hyperparameter": 42,
        }
        init_llm("gpt-5", proxy_client=self.proxy_client, init_func=init_func, **params)
        self.assertEqual(calls[-1], params)

    def test_init_llm_does_not_forward_model_identification(self):
        init_func, calls = self._recording_init_func()
        init_llm(
            model_name="gpt-5",
            deployment_id="gpt-5-deployment_id",
            proxy_client=self.proxy_client,
            init_func=init_func,
            max_tokens=5,
        )
        self.assertEqual(calls[-1], {"max_tokens": 5})
        init_llm(
            "gpt-5", proxy_client=self.proxy_client, init_func=init_func, max_tokens=5
        )
        self.assertEqual(calls[-1], {"max_tokens": 5})

    def test_unset_parameters_are_not_passed_to_model_classes(self):
        """Parameters the caller did not set must not be handed to the model class,
        so that the model's own defaults are used."""
        cases = [
            ("gpt-5", openai, "ChatOpenAI"),
            ("gemini-2.5-flash-lite", google_genai, "ChatGoogleGenerativeAI"),
            ("amazon--nova-micro", amazon, "ChatBedrockConverse"),
        ]
        for model_name, module, class_name in cases:
            with self.subTest(model=model_name):
                with unittest.mock.patch.object(module, class_name) as model_class:
                    init_llm(model_name, proxy_client=self.proxy_client)
                passed = model_class.call_args.kwargs
                for param in (
                    "temperature",
                    "max_tokens",
                    "max_output_tokens",
                    "top_k",
                    "top_p",
                    "stop_sequences",
                    "model_id",
                    "config",
                ):
                    self.assertNotIn(param, passed)

    def test_init_llm_parameters_reach_amazon_model(self):
        model = init_llm(
            "amazon--nova-micro",
            proxy_client=self.proxy_client,
            temperature=0.5,
            max_tokens=10,
            top_p=0.8,
            top_k=4,
            stop_sequences=["stop"],
        )
        self.assertEqual(model.temperature, 0.5)
        self.assertEqual(model.max_tokens, 10)
        self.assertEqual(model.top_p, 0.8)
        self.assertEqual(model.stop_sequences, ["stop"])
        self.assertEqual(
            model.additional_model_request_fields, {"inferenceConfig": {"topK": 4}}
        )

    def test_init_llm_parameters_reach_google_model(self):
        model = init_llm(
            "gemini-2.5-flash-lite",
            proxy_client=self.proxy_client,
            temperature=0.5,
            max_tokens=10,
            top_k=4,
            top_p=0.8,
        )
        self.assertEqual(model.temperature, 0.5)
        self.assertEqual(model.max_output_tokens, 10)
        self.assertEqual(model.top_k, 4)
        self.assertEqual(model.top_p, 0.8)

    def test_init_llm_passes_additional_parameters_to_model_class(self):
        """Parameters without special handling are handed to the model class as they are."""
        cases = [
            ("gpt-5", openai, "ChatOpenAI"),
            ("gemini-2.5-flash-lite", google_genai, "ChatGoogleGenerativeAI"),
            ("amazon--nova-micro", amazon, "ChatBedrockConverse"),
        ]
        for model_name, module, class_name in cases:
            with self.subTest(model=model_name):
                with unittest.mock.patch.object(module, class_name) as model_class:
                    init_llm(
                        model_name,
                        proxy_client=self.proxy_client,
                        seed=7,
                        temperature=0.3,
                    )
                passed = model_class.call_args.kwargs
                self.assertEqual(passed["seed"], 7)
                self.assertEqual(passed["temperature"], 0.3)

    def test_init_llm_openai_does_not_pass_top_k(self):
        with unittest.mock.patch.object(openai, "ChatOpenAI") as model_class:
            init_llm("gpt-5", proxy_client=self.proxy_client, top_k=3, top_p=0.5)
        passed = model_class.call_args.kwargs
        self.assertNotIn("top_k", passed)
        self.assertEqual(passed["top_p"], 0.5)

    def test_non_existing_model(self):
        with pytest.raises(ValueError):
            init_llm("michelangelo-1475", proxy_client=self.proxy_client)
        with pytest.raises(ValueError):
            init_embedding_model("michelangelo-1475", proxy_client=self.proxy_client)

    def test_custom_model(self):
        model_name = "test-custom-model"
        init_func = google_genai.init_chat_model
        model_class = google_genai.ChatGoogleGenerativeAI
        custom_deployment = self.create_deployment(model_name)
        self.proxy_client._deployments.append(custom_deployment)
        model = init_llm(
            model_name, proxy_client=self.proxy_client, init_func=init_func
        )
        self.assertIsInstance(model, model_class)
        self.proxy_client._get_scenario_deployments.assert_not_called()

    def test_custom_amazon_model(self):
        model_name = "test-custom-amazon-model"
        model_id = f"{model_name}-id"
        init_func = amazon.init_chat_model
        model_class = amazon.ChatBedrock
        custom_deployment = self.create_deployment(model_name)
        self.proxy_client._deployments.append(custom_deployment)
        model = init_llm(
            model_name,
            model_id=model_id,
            proxy_client=self.proxy_client,
            init_func=init_func,
        )
        self.assertIsInstance(model, model_class)
        self.proxy_client._get_scenario_deployments.assert_not_called()

    def test_custom_amazon_embedding_model(self):
        model_name = "test-custom-embed-model"
        model_id = f"{model_name}-id"
        init_func = amazon.init_embedding_model
        model_class = amazon.BedrockEmbeddings
        custom_deployment = self.create_deployment(model_name)
        self.proxy_client._deployments.append(custom_deployment)
        model = init_embedding_model(
            model_name,
            model_id=model_id,
            proxy_client=self.proxy_client,
            init_func=init_func,
        )
        self.assertIsInstance(model, model_class)
        self.proxy_client._get_scenario_deployments.assert_not_called()

    def test_update_deployments_called_for_custom_model(self):
        model_name = "test-custom-model"
        init_func = google_genai.init_chat_model
        model_class = google_genai.ChatGoogleGenerativeAI
        custom_deployment = self.create_deployment(model_name)
        deployments = self.create_gen_ai_hub_deployments()
        deployments.append(custom_deployment)
        deployments_dict = {}
        for i in range(len(deployments)):
            deployments_dict[i] = deployments[i]
        self.proxy_client._get_scenario_deployments.return_value = deployments_dict
        model = init_llm(
            model_name, proxy_client=self.proxy_client, init_func=init_func
        )
        self.assertIsInstance(model, model_class)
        self.proxy_client._get_scenario_deployments.assert_called_once_with(
            self.proxy_client.foundational_model_scenarios[0]
        )

    def test_custom_model_fails_if_deployment_does_not_exist(self):
        model_name = "not-existing-model"
        init_func = google_genai.init_chat_model
        model_class = google_genai.ChatGoogleGenerativeAI
        deployments = self.create_gen_ai_hub_deployments()
        deployments_dict = {}
        for i in range(len(deployments)):
            deployments_dict[i] = deployments[i]
        self.proxy_client._get_scenario_deployments.return_value = deployments_dict

        with self.assertRaises(ValueError) as cm:
            init_llm(model_name, proxy_client=self.proxy_client, init_func=init_func)
        self.assertIn("No deployment found", cm.exception.args[0])
        self.assertIn(model_name, cm.exception.args[0])
