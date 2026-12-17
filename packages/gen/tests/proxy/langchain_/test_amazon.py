import io
import json
import unittest
import warnings
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from botocore.config import Config
from langchain_classic.chains import LLMChain
from langchain_classic.prompts import (
    AIMessagePromptTemplate,
    ChatPromptTemplate,
    HumanMessagePromptTemplate,
    SystemMessagePromptTemplate,
)

from gen_ai_hub.proxy.langchain.amazon import (
    BedrockEmbeddings,
    ChatBedrock,
    ChatBedrockConverse,
    _build_bedrock_model_kwargs,
    init_chat_converse_model,
    init_chat_model,
)
from tests.mock import (
    AMAZON_TITAN_EMBED_QUERY_RESPONSE,
    AMAZON_BEDROCK_INVOKE_RESPONSE,
    get_mocked_ai_core_client,
)


class TestAmazonLangchain(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.proxy_client = get_mocked_ai_core_client()

    def test_model_kwargs(self):
        model_kwargs = {"top_k": 3, "stop_sequences": ["abc"]}
        chat_model = init_chat_model(
            self.proxy_client,
            deployment=self.proxy_client.select_deployment(
                model_name="amazon--nova-premier"
            ),
            **model_kwargs,
        )
        self.assertIsInstance(chat_model, ChatBedrock)

    @patch("langchain_classic.chains.base.Chain.invoke")
    def test_chat_model(self, mock_chain_invoke):
        mock_chain_invoke.return_value = AMAZON_BEDROCK_INVOKE_RESPONSE
        chat_model = ChatBedrock(
            model_name="amazon--nova-premier", proxy_client=self.proxy_client
        )

        template = "You are a helpful assistant that translates english to pirate."

        system_message_prompt = SystemMessagePromptTemplate.from_template(template)

        example_human = HumanMessagePromptTemplate.from_template("Hi")
        example_ai = AIMessagePromptTemplate.from_template("Ahoy!")
        human_template = "{text}"

        human_message_prompt = HumanMessagePromptTemplate.from_template(human_template)
        chat_prompt = ChatPromptTemplate.from_messages(
            [system_message_prompt, example_human, example_ai, human_message_prompt]
        )

        chain = LLMChain(llm=chat_model, prompt=chat_prompt)
        response = chain.invoke("I love programming")
        self.assertIsInstance(response["text"], str)

    @patch("langchain_aws.embeddings.bedrock.BedrockEmbeddings.embed_query")
    def test_embedding_model(self, mock_chain_invoke):
        mock_chain_invoke.return_value = AMAZON_TITAN_EMBED_QUERY_RESPONSE
        embedding_model = BedrockEmbeddings(
            model_name="amazon--titan-embed-text", proxy_client=self.proxy_client
        )
        response = embedding_model.embed_query("Your text string goes here")
        self.assertIsInstance(response["embedding"], list)
        self.assertTrue(all(isinstance(item, float) for item in response["embedding"]))

    def test_no_model_id(self):
        with self.assertRaises(ValueError):
            BedrockEmbeddings(proxy_client=self.proxy_client)
        with self.assertRaises(ValueError):
            ChatBedrock(proxy_client=self.proxy_client)
        with self.assertRaises(ValueError):
            ChatBedrockConverse(proxy_client=self.proxy_client)

    def test_no_model_name(self):
        with self.assertRaises(ValueError):
            ChatBedrock.get_corresponding_model_id(full_model_name="")

    def test_model_id_not_empty(self):
        with self.assertRaises(ValueError):
            BedrockEmbeddings(model_id="abc", proxy_client=self.proxy_client)
        with self.assertRaises(ValueError):
            ChatBedrock(model_id="abc", proxy_client=self.proxy_client)
        with self.assertRaises(ValueError):
            ChatBedrockConverse(model_id="abc", proxy_client=self.proxy_client)

    @patch("langchain_classic.chains.base.Chain.invoke")
    def test_chat_converse(self, mock_chain_invoke):
        mock_chain_invoke.return_value = AMAZON_BEDROCK_INVOKE_RESPONSE
        chat_model = ChatBedrockConverse(
            model_name="amazon--nova-premier",
            proxy_client=self.proxy_client,
            model="amazon--nova-premier",
        )
        template = "You are a helpful assistant that translates english to pirate."

        system_message_prompt = SystemMessagePromptTemplate.from_template(template)

        example_human = HumanMessagePromptTemplate.from_template("Hi")
        example_ai = AIMessagePromptTemplate.from_template("Ahoy!")
        human_template = "{text}"

        human_message_prompt = HumanMessagePromptTemplate.from_template(human_template)
        chat_prompt = ChatPromptTemplate.from_messages(
            [system_message_prompt, example_human, example_ai, human_message_prompt]
        )

        chain = LLMChain(llm=chat_model, prompt=chat_prompt)
        response = chain.invoke("I love programming")
        self.assertIsInstance(response["text"], str)

    def test_chat_model_config(self):
        boto_config = Config(connect_timeout=59, read_timeout=299)

        chat_model = ChatBedrockConverse(
            model_name="amazon--nova-premier",
            proxy_client=self.proxy_client,
            model="amazon--nova-premier",
            config=boto_config,
        )
        self.assertTrue(
            chat_model.client.meta.config.read_timeout == 299,
            "Read Timeout not applied",
        )

        self.assertTrue(
            chat_model.client.meta.config.connect_timeout == 59,
            "Connect Timeout not applied",
        )

    def test_init_chat_model_config_reaches_client(self):
        # Invoke path: botocore Config must be applied to the boto client and
        # must not leak into model_kwargs (which is sent to the AWS API).
        boto_config = Config(connect_timeout=59, read_timeout=299)
        chat_model = init_chat_model(
            self.proxy_client,
            deployment=self.proxy_client.select_deployment(
                model_name="amazon--nova-premier"
            ),
            temperature=0.5,
            config=boto_config,
        )
        self.assertEqual(chat_model.client.meta.config.read_timeout, 299)
        self.assertEqual(chat_model.client.meta.config.connect_timeout, 59)
        self.assertNotIn("config", chat_model.model_kwargs or {})


class _StubDeployment:
    """Minimal stand-in for Deployment (only model_name / deployment_id are read)."""

    def __init__(self, model_name, deployment_id="d-test"):
        self.model_name = model_name
        self.deployment_id = deployment_id


class TestBuildBedrockModelKwargs(unittest.TestCase):
    def test_none_values_are_dropped(self):
        model_kwargs = _build_bedrock_model_kwargs(
            deployment=_StubDeployment("anthropic--claude-4.5-sonnet"),
            temperature=0.5,
            max_tokens=None,
            top_k=None,
            top_p=None,
            stop_sequences=None,
        )
        self.assertEqual(model_kwargs, {"temperature": 0.5})


class TestBedrockRequestPayload(unittest.TestCase):
    """End-to-end: check the parameters that actually reach the boto client."""

    @staticmethod
    def _fake_boto_client(model_name):
        client = MagicMock()
        client.aicore_deployment.model_name = model_name
        client.aicore_deployment.model_version = "latest"
        client.converse.side_effect = lambda **_: {
            "output": {"message": {"role": "assistant", "content": [{"text": "hi"}]}},
            "usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2},
            "stopReason": "end_turn",
            "ResponseMetadata": {},
        }
        body = {
            "content": [{"type": "text", "text": "hi"}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
        client.invoke_model.side_effect = lambda **_: {
            "body": io.BytesIO(json.dumps(body).encode()),
            "ResponseMetadata": {"HTTPHeaders": {}},
        }
        return client

    @staticmethod
    @contextmanager
    def _patched(client):
        # The AI Core boto client is replaced by ``client``; langchain_aws'
        # control-plane ("bedrock") client creation is stubbed out as well.
        with (
            patch("gen_ai_hub.proxy.langchain.amazon.Session") as session,
            patch(
                "langchain_aws.chat_models.bedrock_converse.create_aws_client",
                return_value=MagicMock(),
            ),
            patch(
                "langchain_aws.llms.bedrock.create_aws_client", return_value=MagicMock()
            ),
        ):
            session.return_value.client.return_value = client
            yield

    def _invoke(self, init_func, model_name, model_id, **params):
        client = self._fake_boto_client(model_name)
        with self._patched(client):
            chat_model = init_func(
                None, _StubDeployment(model_name), model_id=model_id, **params
            )
            chat_model.invoke("hello")
        return client

    def test_converse_api_defaults_send_no_inference_params(self):
        client = self._invoke(
            init_chat_converse_model,
            "anthropic--claude-4.5-sonnet",
            "anthropic.claude-sonnet-4-5",
        )
        request = client.converse.call_args.kwargs
        self.assertFalse(request.get("inferenceConfig"))
        self.assertNotIn("additionalModelRequestFields", request)

    def test_caller_model_kwargs_not_mutated(self):
        proxy_client = get_mocked_ai_core_client()
        for cls in (ChatBedrock, ChatBedrockConverse):
            caller_kwargs = {"temperature": 0.2}
            cls(
                model_name="amazon--nova-premier",
                proxy_client=proxy_client,
                model_kwargs=caller_kwargs,
            )
            self.assertEqual(caller_kwargs, {"temperature": 0.2}, cls.__name__)


class TestInitChatConverseModel(unittest.TestCase):
    """init_llm routes amazon/anthropic LLMs through init_chat_converse_model
    (the Converse API / ChatBedrockConverse)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.proxy_client = get_mocked_ai_core_client()

    def _init(self, **kwargs):
        return init_chat_converse_model(
            self.proxy_client,
            deployment=self.proxy_client.select_deployment(
                model_name="amazon--nova-premier"
            ),
            **kwargs,
        )

    def test_no_client_params_warning(self):
        """client_params is injected via model_kwargs, so langchain_aws must not
        warn that it is not a default parameter."""
        deployment = self.proxy_client.select_deployment(
            model_name="amazon--nova-premier"
        )
        for init_func in (init_chat_converse_model, init_chat_model):
            with self.subTest(init_func=init_func.__name__):
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    init_func(self.proxy_client, deployment=deployment)
                self.assertEqual(
                    [
                        str(w.message)
                        for w in caught
                        if "client_params" in str(w.message)
                    ],
                    [],
                )

    def test_nova_top_k_goes_to_nested_inference_config(self):
        chat_model = self._init(top_k=10)
        self.assertEqual(
            chat_model.additional_model_request_fields,
            {"inferenceConfig": {"topK": 10}},
        )

    def test_top_level_params_are_set(self):
        chat_model = self._init(temperature=0.5, max_tokens=100, top_p=0.9)
        self.assertEqual(chat_model.temperature, 0.5)
        self.assertEqual(chat_model.max_tokens, 100)
        self.assertEqual(chat_model.top_p, 0.9)
