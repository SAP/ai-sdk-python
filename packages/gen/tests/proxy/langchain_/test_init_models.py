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
    "amazon--titan-embed-text": amazon.BedrockEmbeddings,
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
        """Initialize each provider's model without explicit model parameters."""
        for model_name, model_class in self.llm.items():
            initiated_model = init_llm(model_name, proxy_client=self.proxy_client)
            self.assertIsInstance(initiated_model, model_class)

    def test_init_llm_passes_parameters_to_model_class(self):
        """All model parameters are forwarded directly to the provider's model class."""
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

    def test_init_embedding_model_passes_parameters_to_model_class(self):
        cases = [
            (
                "amazon--titan-embed-text",
                amazon,
                "BedrockEmbeddings",
                {"model_id": "amazon.titan-embed-text-v2:0", "normalize": True},
            ),
            (
                "gemini-embedding",
                google_genai,
                "GoogleGenerativeAIEmbeddings",
                {"task_type": "retrieval_query", "output_dimensionality": 64},
            ),
            (
                "text-embedding-3-small",
                openai,
                "OpenAIEmbeddings",
                {"dimensions": 64, "chunk_size": 8},
            ),
        ]
        for model_name, module, class_name, params in cases:
            for init_func in (None, module.init_embedding_model):
                with self.subTest(model=model_name, custom=init_func is not None):
                    with unittest.mock.patch.object(module, class_name) as model_class:
                        init_embedding_model(
                            model_name,
                            proxy_client=self.proxy_client,
                            init_func=init_func,
                            **params,
                        )
                    for name, value in params.items():
                        self.assertEqual(model_class.call_args.kwargs[name], value)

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
