import unittest

import pytest
from langchain_classic.chains import LLMChain
from langchain_classic.prompts.chat import (
    AIMessagePromptTemplate,
    ChatPromptTemplate,
    HumanMessagePromptTemplate,
    SystemMessagePromptTemplate,
)
from langchain_core.messages import AIMessage, HumanMessage, AIMessageChunk
from parameterized import parameterized
from pydantic import BaseModel

from gen_ai_hub.proxy.langchain.amazon import (
    BedrockEmbeddings,
    ChatBedrock,
    ChatBedrockConverse,
)
from integration_tests.constants import (
    AMAZON_TITAN_EMBEDDING_TEST_MODEL,
    CLAUDE_4_5_SONNET_TEST_MODEL,
    AMAZON_NOVA_MICRO_TEST_MODEL,
    CLAUDE_4_5_HAIKU_TEST_MODEL,
    CLAUDE_4_6_SONNET_TEST_MODEL,
    CLAUDE_4_8_OPUS_TEST_MODEL,
)
from integration_tests.setup_aicore import TestCaseBedrockSetupMixin


@pytest.mark.bedrock
class TestAmazonLLM(TestCaseBedrockSetupMixin, unittest.TestCase):
    """
    Titan models were retired and replaced by (multimodal) nova models.
    Documentation on nova models: https://docs.aws.amazon.com/nova/latest/userguide/what-is-nova.html
    https://docs.aws.amazon.com/bedrock/latest/userguide/inference-methods.html
    """

    def test_invoke(self, model=CLAUDE_4_5_SONNET_TEST_MODEL):
        with self.subTest(model=model):
            chat_model = ChatBedrock(
                model_name=model,
                model_kwargs={"temperature": 0.0},
                proxy_client=self.proxy_client,
            )
            template = "You are a helpful assistant that translates english to pirate."

            system_message_prompt = SystemMessagePromptTemplate.from_template(template)

            example_human = HumanMessagePromptTemplate.from_template("Hi")
            example_ai = AIMessagePromptTemplate.from_template("Ahoy!")
            human_template = "{text}"

            human_message_prompt = HumanMessagePromptTemplate.from_template(
                human_template
            )
            chat_prompt = ChatPromptTemplate.from_messages(
                [system_message_prompt, example_human, example_ai, human_message_prompt]
            )

            chain = LLMChain(llm=chat_model, prompt=chat_prompt)
            response = chain.invoke("I love programming")
            self.assertIsInstance(response["text"], str)

    def test_invoke_with_top_k(self, model=CLAUDE_4_5_SONNET_TEST_MODEL):
        # The Bedrock Invoke API accepts top_k for Anthropic Claude models.
        with self.subTest(model=model):
            chat_model = ChatBedrock(
                model_name=model,
                model_kwargs={"temperature": 0.0, "top_k": 10},
                proxy_client=self.proxy_client,
            )
            response = chat_model.invoke(
                [HumanMessage(content="Say hello in one word.")]
            )
            self.assertIsInstance(response, AIMessage)

    def test_converse(self, model=AMAZON_NOVA_MICRO_TEST_MODEL):
        with self.subTest(model=model):
            chat_model = ChatBedrockConverse(
                model_name=model,
                model_kwargs={"temperature": 0.0},
                proxy_client=self.proxy_client,
            )
            template = "You are a helpful assistant that translates english to pirate."

            system_message_prompt = SystemMessagePromptTemplate.from_template(template)

            example_human = HumanMessagePromptTemplate.from_template("Hi")
            example_ai = AIMessagePromptTemplate.from_template("Ahoy!")
            human_template = "{text}"

            human_message_prompt = HumanMessagePromptTemplate.from_template(
                human_template
            )
            chat_prompt = ChatPromptTemplate.from_messages(
                [system_message_prompt, example_human, example_ai, human_message_prompt]
            )

            chain = LLMChain(llm=chat_model, prompt=chat_prompt)
            response = chain.invoke("I love programming")
            self.assertIsInstance(response["text"], str)

    @parameterized.expand([CLAUDE_4_5_SONNET_TEST_MODEL, CLAUDE_4_5_HAIKU_TEST_MODEL])
    def test_stream(self, model=CLAUDE_4_5_SONNET_TEST_MODEL):
        with self.subTest(model=model):
            chat_model = ChatBedrock(
                model_name=model,
                model_kwargs={"temperature": 0.0},
                proxy_client=self.proxy_client,
                streaming=True,
            )

            chunks = [
                chunk
                for chunk in chat_model.stream(
                    [HumanMessage(content="Why is the sky blue?")]
                )
            ]
            self.assertTrue(all(isinstance(chunk, AIMessageChunk) for chunk in chunks))
            if (
                "anthropic" in model
            ):  # Token by token streaming is only supported for anthropic models
                self.assertGreater(
                    len(chunks),
                    1,
                    "Only one chunk received - stream seems to be buffered.",
                )

    def test_embed_query(self):
        embedding_model = BedrockEmbeddings(
            model_name=AMAZON_TITAN_EMBEDDING_TEST_MODEL, proxy_client=self.proxy_client
        )
        response = embedding_model.embed_query("Your text string goes here")
        self.assertIsInstance(response, list)
        self.assertTrue(all(isinstance(item, float) for item in response))

    def test_structured_output(self):

        class Mountain(BaseModel):
            name: str
            country: str
            height_in_meters: int

        chat_model = ChatBedrock(
            model_name=CLAUDE_4_5_SONNET_TEST_MODEL,
            model_kwargs={"temperature": 0.0},
            proxy_client=self.proxy_client,
        )

        chat_model = chat_model.with_structured_output(Mountain)
        mountain = chat_model.invoke(
            [HumanMessage(content="What is the highest mountain in Japan?")]
        )

        self.assertIsInstance(mountain, Mountain)
        self.assertIn("Fuji", mountain.name)
        self.assertEqual(mountain.country, "Japan")
        self.assertAlmostEqual(mountain.height_in_meters, 3776, delta=100)

    def test_opus_rejects_temperature(self, model=CLAUDE_4_8_OPUS_TEST_MODEL):
        # Claude Opus 4.8 no longer accepts `temperature`; a real request that
        # carries it is rejected by Bedrock, while omitting it (None) succeeds.
        with self.subTest(model=model, temperature="set"):
            chat_model = ChatBedrockConverse(
                model_name=model,
                temperature=0.5,
                proxy_client=self.proxy_client,
            )
            with self.assertRaises(Exception):
                chat_model.invoke([HumanMessage(content="Say hello.")])

        with self.subTest(model=model, temperature="None"):
            chat_model = ChatBedrockConverse(
                model_name=model,
                proxy_client=self.proxy_client,
            )
            response = chat_model.invoke([HumanMessage(content="Say hello.")])
            self.assertIsInstance(response, AIMessage)

    def test_sonnet_rejects_temperature_and_top_p_together(
        self, model=CLAUDE_4_6_SONNET_TEST_MODEL
    ):
        # Claude Sonnet 4.6 accepts either `temperature` or `top_p`, but a real
        # request carrying both is rejected by Bedrock. Passing only one succeeds.
        with self.subTest(model=model, params="both"):
            chat_model = ChatBedrockConverse(
                model_name=model,
                temperature=0.5,
                top_p=0.9,
                proxy_client=self.proxy_client,
            )
            with self.assertRaises(Exception):
                chat_model.invoke([HumanMessage(content="Say hello.")])

        with self.subTest(model=model, params="temperature only"):
            chat_model = ChatBedrockConverse(
                model_name=model,
                temperature=0.5,
                proxy_client=self.proxy_client,
            )
            response = chat_model.invoke([HumanMessage(content="Say hello.")])
            self.assertIsInstance(response, AIMessage)


@pytest.mark.bedrock
class TestAmazonLLMAsync(TestCaseBedrockSetupMixin, unittest.IsolatedAsyncioTestCase):
    async def test_chat_model(self, model=CLAUDE_4_5_SONNET_TEST_MODEL):
        chat_model = ChatBedrock(
            model_name=model,
            model_kwargs={"temperature": 0.0},
            proxy_client=self.proxy_client,
        )
        response = await chat_model.ainvoke(
            [HumanMessage(content="Write me a song about sparkling water.")]
        )
        self.assertIsInstance(response, AIMessage)

    async def test_chat_converse_model(self, model=AMAZON_NOVA_MICRO_TEST_MODEL):
        with self.subTest(model=model):
            chat_model = ChatBedrockConverse(
                model_name=model,
                model_kwargs={"temperature": 0.0},
                proxy_client=self.proxy_client,
            )
            response = await chat_model.ainvoke(
                [HumanMessage(content="Write me a song about sparkling water.")]
            )
            self.assertIsInstance(response, AIMessage)

    async def test_async_chat_streaming(self, model=CLAUDE_4_5_SONNET_TEST_MODEL):
        from langchain_classic.schema import HumanMessage

        chat_model = ChatBedrock(
            model_name=model,
            model_kwargs={"temperature": 0.0},
            proxy_client=self.proxy_client,
            streaming=True,
        )
        chunks = [
            chunk
            async for chunk in chat_model.astream(
                [HumanMessage(content="Write me a song about sparkling water.")]
            )
        ]
        self.assertTrue(all(isinstance(chunk, AIMessageChunk) for chunk in chunks))
        self.assertGreater(
            len(chunks), 1, "Only one chunk received - stream seems to be buffered."
        )
