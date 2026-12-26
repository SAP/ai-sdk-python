import unittest
from parameterized import parameterized
from pydantic import BaseModel

from ..constants import (
    MISTRAL_TEST_MODEL,
    OPENAI_EMBEDDING_TEST_MODEL,
    OPENAI_GPT_5_6_TERRA_TEST_MODEL,
    OPENAI_GPT_5_MINI_TEST_MODEL,
    OPENAI_GPT_4O_MINI_TEST_MODEL,
    OPENAI_GPT_5_TEST_MODEL_NANO,
    NVIDIA_EMBEDDING_TEST_MODEL,
    PERPLEXITY_TEST_MODEL,
    COHERE_COMMAND_A_TEST_MODEL,
    OPENAI_GPT_5_TEST_MODEL,
)
from ..test_helpers import retry_on_429_or_503_class

try:
    import openai
    from gen_ai_hub.proxy.native.openai import AsyncOpenAI, OpenAI
    from gen_ai_hub.proxy.native.openai.clients import ChatCompletions
    from openai.types import Completion, CreateEmbeddingResponse
    from openai.types.chat import (
        ChatCompletion,
        ChatCompletionChunk,
        ChatCompletionUserMessageParam,
    )
    from openai.types.responses import Response

    no_openai = False
except ImportError:
    no_openai = True

from ..setup_aicore import TestCaseAICoreSetupMixin


class Person(BaseModel):
    """
    A simple Pydantic model for testing structured outputs with OpenAI.
    """

    name: str
    age: int


@unittest.skipIf(no_openai, "openai not installed")
@retry_on_429_or_503_class()
class OpenAITests(TestCaseAICoreSetupMixin, unittest.TestCase):
    def test_client_discovery(self):
        self.assertGreater(
            len(self.proxy_client.deployments), 0, "No deployments found"
        )

    def test_embedding(self, model=OPENAI_EMBEDDING_TEST_MODEL):
        kwargs = {"input": "Your text string goes here", "model_name": model}
        response = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).embeddings.create(**kwargs)
        self.assertIsInstance(response, CreateEmbeddingResponse)
        response = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).with_raw_response.embeddings.create(**kwargs)
        self.assertIsInstance(response, openai._legacy_response.LegacyAPIResponse)

    def test_embedding_global(self, model=OPENAI_EMBEDDING_TEST_MODEL):
        kwargs = {"input": "Your text string goes here", "model_name": model}
        from gen_ai_hub.proxy.native.openai import embeddings

        response = embeddings.create(**kwargs)
        self.assertIsInstance(response, CreateEmbeddingResponse)

    def test_nvidia_embedding(self, model=NVIDIA_EMBEDDING_TEST_MODEL):
        kwargs = {
            "input": "Your text string goes here",
            "model_name": model,
            "extra_body": {
                "input_type": "query"
            },  # NVIDIA embedding model requires input_type
        }
        response = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).embeddings.create(**kwargs)
        self.assertIsInstance(response, CreateEmbeddingResponse)
        response = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).with_raw_response.embeddings.create(**kwargs)
        self.assertIsInstance(response, openai._legacy_response.LegacyAPIResponse)

    @parameterized.expand([OPENAI_GPT_5_TEST_MODEL_NANO])
    def test_chat_completion(self, model=OPENAI_GPT_5_TEST_MODEL_NANO):
        messages = self._get_test_messages()
        kwargs = dict(
            model_name=model, messages=messages, max_completion_tokens=1024, seed=42
        )
        response = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).chat.completions.create(**kwargs)
        self.assertIsInstance(response, ChatCompletion)
        response = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).with_raw_response.chat.completions.create(**kwargs)
        self.assertIsInstance(response, openai._legacy_response.LegacyAPIResponse)

    def test_gpt_version_models(self, config_name="gpt-5-nano-latest"):
        messages = self._get_test_messages()
        kwargs = dict(config_name=config_name, messages=messages, seed=42)
        response = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).chat.completions.create(**kwargs)
        self.assertIsInstance(response, ChatCompletion)
        response = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).with_raw_response.chat.completions.create(**kwargs)
        self.assertIsInstance(response, openai._legacy_response.LegacyAPIResponse)

    def test_gpt_model_version_in_params(
        self, model_name=OPENAI_GPT_5_TEST_MODEL_NANO, model_version="latest"
    ):
        messages = self._get_test_messages()
        kwargs = dict(
            model_name=model_name,
            model_version=model_version,
            messages=messages,
            seed=42,
        )
        response = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).chat.completions.create(**kwargs)
        self.assertIsInstance(response, ChatCompletion)
        response = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).with_raw_response.chat.completions.create(**kwargs)
        self.assertIsInstance(response, openai._legacy_response.LegacyAPIResponse)

    def test_chat_completion_global(self, model=OPENAI_GPT_5_TEST_MODEL_NANO):
        from gen_ai_hub.proxy.native.openai import chat

        messages = self._get_test_messages()
        kwargs = dict(model_name=model, messages=messages, seed=42)
        response = chat.completions.create(**kwargs)
        self.assertIsInstance(response, ChatCompletion)

    def test_reasoning_model_rejects_explicit_temperature(
        self, model=OPENAI_GPT_5_TEST_MODEL_NANO
    ):
        """Contract: temperature is no longer silently stripped. Passing it
        explicitly to a reasoning model that rejects it surfaces the provider's
        400 instead of being dropped. If this starts passing, model-aware
        temperature filtering was reintroduced somewhere.
        """
        messages = self._get_test_messages()
        with self.assertRaises(openai.BadRequestError):
            OpenAI(
                proxy_client=self.proxy_client, max_retries=0
            ).chat.completions.create(
                model_name=model, messages=messages, temperature=0, seed=42
            )

    def test_completion(self, model=MISTRAL_TEST_MODEL):
        prompt = ["This is a test"]
        kwargs = dict(model_name=model, prompt=prompt, temperature=0, seed=42)
        response = OpenAI(proxy_client=self.proxy_client).completions.create(**kwargs)
        self.assertIsInstance(response, Completion)
        response = OpenAI(
            proxy_client=self.proxy_client
        ).with_raw_response.completions.create(**kwargs)
        self.assertIsInstance(response, openai._legacy_response.LegacyAPIResponse)

    def test_completion_global(self, model=MISTRAL_TEST_MODEL):
        from gen_ai_hub.proxy.native.openai import completions

        prompt = ["This is a test"]
        kwargs = dict(model_name=model, prompt=prompt, temperature=0, seed=42)
        response = completions.create(**kwargs)
        self.assertIsInstance(response, Completion)

    def test_structured_outputs(self, model=OPENAI_GPT_4O_MINI_TEST_MODEL):
        client = OpenAI(proxy_client=self.proxy_client, max_retries=10)
        response = client.chat.completions.parse(
            model=model,
            messages=[
                ChatCompletionUserMessageParam(
                    role="user", content="Tell me about John Doe aged 30."
                )
            ],
            response_format=Person,
        )
        person = response.choices[0].message.parsed  # Fully typed Person object
        self.assertIsInstance(person, Person)

    @parameterized.expand(
        [OPENAI_GPT_5_MINI_TEST_MODEL, OPENAI_GPT_5_6_TERRA_TEST_MODEL]
    )
    def test_chat_completion_streaming(self, model=OPENAI_GPT_5_6_TERRA_TEST_MODEL):
        messages = self._get_test_messages()
        kwargs = {"model_name": model, "messages": messages, "stream": True, "seed": 42}
        generator = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).chat.completions.create(**kwargs)
        self.assertIsInstance(generator, openai.Stream)
        chunks = [value for value in generator]
        self.assertTrue(all(isinstance(chunk, ChatCompletionChunk) for chunk in chunks))
        self.assertGreater(
            len(chunks), 1, "Only one chunk received - stream seems to be buffered."
        )

    def test_structured_outputs_with_streaming(
        self, model=OPENAI_GPT_4O_MINI_TEST_MODEL
    ):
        """
        streaming structured outputs requires the full object to be returned.
        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        client = OpenAI(proxy_client=self.proxy_client, max_retries=10)
        with client.chat.completions.with_streaming_response.parse(
            model=model,
            messages=[
                ChatCompletionUserMessageParam(
                    role="user", content="Tell me about a person named John who is 30"
                )
            ],
            response_format=Person,
            temperature=0,
            seed=42,
        ) as stream:
            response = stream.parse()
            person = response.choices[0].message.parsed
            self.assertIsInstance(person, Person)

    def test_structured_outputs_with_beta_client_streaming(
        self, model=OPENAI_GPT_4O_MINI_TEST_MODEL
    ):
        client = OpenAI(proxy_client=self.proxy_client, max_retries=10)
        with client.beta.chat.completions.stream(
            model=model,
            messages=[
                ChatCompletionUserMessageParam(
                    role="user", content="Tell me about a person named John who is 30"
                )
            ],
            response_format=Person,
            temperature=0,
            seed=42,
        ) as stream:
            response = (
                stream.get_final_completion()
            )  # This will wait for the full response to be received
            person = response.choices[0].message.parsed
            self.assertIsInstance(person, Person)

    def test_responses(self, model=OPENAI_GPT_5_TEST_MODEL):
        client = OpenAI(proxy_client=self.proxy_client, max_retries=10)
        response = client.responses.create(
            model=model,
            instructions="You are a helpful assistant.",
            input="What is the capital of France?",
        )
        self.assertIsInstance(response, Response)

    def test_responses_streaming(self, model=OPENAI_GPT_5_TEST_MODEL):
        client = OpenAI(proxy_client=self.proxy_client, max_retries=10)
        response = client.responses.create(
            model=model,
            instructions="You are a helpful assistant.",
            input="What is the capital of France?",
            stream=True,
        )
        assert isinstance(response, openai.Stream)

    def test_responses_global(self, model=OPENAI_GPT_5_TEST_MODEL):
        from gen_ai_hub.proxy.native.openai import responses

        response = responses.create(
            model=model,
            instructions="You are a helpful assistant.",
            input="What is the capital of France?",
        )
        self.assertIsInstance(response, Response)

    def test_responses_structured_outputs(self, model=OPENAI_GPT_5_TEST_MODEL):
        client = OpenAI(proxy_client=self.proxy_client, max_retries=10)
        response = client.responses.parse(
            model=model, input="Tell me about John Doe aged 30.", text_format=Person
        )
        person = response.output_parsed
        self.assertIsInstance(person, Person)

    @unittest.skip("Web search tool temporary is not supported.")
    def test_responses_with_web_search_tool(self, model=OPENAI_GPT_5_TEST_MODEL):
        client = OpenAI(proxy_client=self.proxy_client, max_retries=10)
        response = client.responses.create(
            model=model,
            instructions="You are a helpful assistant.",
            input="What is the current weather in Tbilisi?",
            tools=[{"type": "web_search_preview"}],
        )
        self.assertIsInstance(response, Response)

    @staticmethod
    def _get_test_messages():
        return [
            {
                "role": "user",
                "content": "Does Azure OpenAI support customer managed keys?",
            },
            {
                "role": "assistant",
                "content": "Yes, customer managed keys are supported by Azure OpenAI.",
            },
            {
                "role": "user",
                "content": "Do other Azure Cognitive Services support this too?",
            },
        ]

    def test_cohere_command_a_reasoning(self, model=COHERE_COMMAND_A_TEST_MODEL):
        messages = self._get_test_messages()
        # Note: temperature should be automatically removed for reasoning models
        kwargs = dict(model_name=model, messages=messages, temperature=0.5, seed=42)
        response = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).chat.completions.create(**kwargs)
        self.assertIsInstance(response, ChatCompletion)
        self.assertIsNotNone(response.model_extra["message"]["content"][0])
        self.assertIsNotNone(response.model_extra["message"]["content"][1])

    def test_function_calling(self):
        student_custom_functions = [
            {
                "name": "extract_student_info",
                "description": "Get the student information from the body of the input text",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Name of the person"},
                        "major": {"type": "string", "description": "Major subject."},
                        "school": {
                            "type": "string",
                            "description": "The university name.",
                        },
                    },
                },
            }
        ]
        student_1_description = "David Nguyen is a sophomore majoring in computer science at Stanford University. He is Asian American and has a 3.8 GPA. David is known for his programming skills and is an active member of the university's Robotics Club. He hopes to pursue a career in artificial intelligence after graduating."

        kwargs = dict(
            model=OPENAI_GPT_5_6_TERRA_TEST_MODEL,
            messages=[{"role": "user", "content": student_1_description}],
            functions=student_custom_functions,
            function_call="auto",
            seed=42,
        )
        response = OpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).chat.completions.create(**kwargs)
        # Loading the response as a JSON object
        func_response = response.choices[0].message.function_call.arguments
        self.assertEqual(response.choices[0].finish_reason, "function_call")
        self.assertEqual(
            response.choices[0].message.function_call.name, "extract_student_info"
        )
        import ast

        func_response_dict = ast.literal_eval(func_response)
        self.assertTrue(all(k in func_response for k in func_response_dict))


@unittest.skipIf(no_openai, "openai not installed")
class AsyncOpenAITests(TestCaseAICoreSetupMixin, unittest.IsolatedAsyncioTestCase):
    async def test_async_embedding(self, model=OPENAI_EMBEDDING_TEST_MODEL):
        kwargs = {"input": "Your text string goes here", "model_name": model}
        response = await AsyncOpenAI(max_retries=10).embeddings.create(**kwargs)
        self.assertIsInstance(response, CreateEmbeddingResponse)
        response = await AsyncOpenAI(
            max_retries=10
        ).with_raw_response.embeddings.create(**kwargs)
        self.assertIsInstance(response, openai._legacy_response.LegacyAPIResponse)

    async def test_async_nvidia_embedding(self, model=NVIDIA_EMBEDDING_TEST_MODEL):
        kwargs = {
            "input": "Your text string goes here",
            "model_name": model,
            "extra_body": {
                "input_type": "query"
            },  # NVIDIA embedding model requires input_type
        }
        response = await AsyncOpenAI(max_retries=10).embeddings.create(**kwargs)
        self.assertIsInstance(response, CreateEmbeddingResponse)
        response = await AsyncOpenAI(
            max_retries=10
        ).with_raw_response.embeddings.create(**kwargs)
        self.assertIsInstance(response, openai._legacy_response.LegacyAPIResponse)

    @parameterized.expand([OPENAI_GPT_5_TEST_MODEL_NANO])
    async def test_async_chat_completion(self, model=OPENAI_GPT_5_TEST_MODEL_NANO):
        prompt = "Why is the sky blue?"
        kwargs = dict(
            model_name=model, messages=[{"role": "user", "content": prompt}], seed=42
        )
        response = await AsyncOpenAI(max_retries=10).chat.completions.create(**kwargs)
        self.assertIsInstance(response, ChatCompletion)
        response = await AsyncOpenAI(
            max_retries=10
        ).with_raw_response.chat.completions.create(**kwargs)
        self.assertIsInstance(response, openai._legacy_response.LegacyAPIResponse)

    async def test_async_chat_completion_with_model_version_param(
        self, model=OPENAI_GPT_5_TEST_MODEL_NANO
    ):
        prompt = "Why is the sky blue?"
        kwargs = dict(
            model_name=model,
            messages=[{"role": "user", "content": prompt}],
            seed=42,
            model_version="latest",
        )
        response = await AsyncOpenAI(max_retries=10).chat.completions.create(**kwargs)
        self.assertIsInstance(response, ChatCompletion)
        response = await AsyncOpenAI(
            max_retries=10
        ).with_raw_response.chat.completions.create(**kwargs)
        self.assertIsInstance(response, openai._legacy_response.LegacyAPIResponse)

    @parameterized.expand([OPENAI_GPT_5_6_TERRA_TEST_MODEL, PERPLEXITY_TEST_MODEL])
    async def test_async_chat_completion_streaming(
        self, model=OPENAI_GPT_5_6_TERRA_TEST_MODEL
    ):
        messages = OpenAITests._get_test_messages()
        generator = await AsyncOpenAI(
            proxy_client=self.proxy_client, max_retries=10
        ).chat.completions.create(model_name=model, messages=messages, stream=True)
        self.assertIsInstance(generator, openai.AsyncStream)
        chunks = [value async for value in generator]
        self.assertTrue(all(isinstance(chunk, ChatCompletionChunk) for chunk in chunks))
        self.assertGreater(
            len(chunks), 1, "Only one chunk received - stream seems to be buffered."
        )

    async def test_async_completion(self, model=MISTRAL_TEST_MODEL):
        prompt = ["This is a test"]
        kwargs = dict(model_name=model, prompt=prompt, temperature=0, seed=42)
        response = await AsyncOpenAI(proxy_client=self.proxy_client).completions.create(
            **kwargs
        )
        self.assertIsInstance(response, Completion)
        response = await AsyncOpenAI(
            proxy_client=self.proxy_client
        ).with_raw_response.completions.create(**kwargs)
        self.assertIsInstance(response, openai._legacy_response.LegacyAPIResponse)

    async def test_async_structured_outputs(self, model=OPENAI_GPT_4O_MINI_TEST_MODEL):
        client = AsyncOpenAI(proxy_client=self.proxy_client, max_retries=10)
        response = await client.chat.completions.parse(
            model=model,
            messages=[
                ChatCompletionUserMessageParam(
                    role="user", content="Tell me about John Doe aged 30."
                )
            ],
            response_format=Person,
        )
        person = response.choices[0].message.parsed  # Fully typed Person object
        print(person)
        self.assertIsInstance(person, Person)

    async def test_async_structured_outputs_with_streaming(
        self, model=OPENAI_GPT_4O_MINI_TEST_MODEL
    ):
        """
        streaming structured outputs requires the full object to be returned.
        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        client = AsyncOpenAI(proxy_client=self.proxy_client, max_retries=10)
        async with client.chat.completions.with_streaming_response.parse(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": "Tell me about a person named John who is 30",
                }
            ],
            response_format=Person,
            temperature=0,
            seed=42,
        ) as stream:
            response = await stream.parse()
            person = response.choices[0].message.parsed
            self.assertIsInstance(person, Person)

    async def test_async_structured_outputs_with_beta_client_streaming(
        self, model=OPENAI_GPT_4O_MINI_TEST_MODEL
    ):
        client = AsyncOpenAI(proxy_client=self.proxy_client, max_retries=10)
        async with client.beta.chat.completions.stream(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": "Tell me about a person named John who is 30",
                }
            ],
            response_format=Person,
            temperature=0,
            seed=42,
        ) as stream:
            response = (
                await stream.get_final_completion()
            )  # This will wait for the full response to be received
            person = response.choices[0].message.parsed
            self.assertIsInstance(person, Person)

    async def test_async_responses(self, model=OPENAI_GPT_5_TEST_MODEL):
        client = AsyncOpenAI(proxy_client=self.proxy_client, max_retries=10)
        response = await client.responses.create(
            model=model,
            instructions="You are a helpful assistant.",
            input="What is the capital of France?",
        )
        self.assertIsInstance(response, Response)

    async def test_async_responses_streaming(self, model=OPENAI_GPT_5_TEST_MODEL):
        client = AsyncOpenAI(proxy_client=self.proxy_client, max_retries=10)
        response = await client.responses.create(
            model=model,
            instructions="You are a helpful assistant.",
            input="What is the capital of France?",
            stream=True,
        )
        assert isinstance(response, openai.AsyncStream)

    async def test_async_responses_structured_outputs(
        self, model=OPENAI_GPT_5_TEST_MODEL
    ):
        client = AsyncOpenAI(proxy_client=self.proxy_client, max_retries=10)
        response = await client.responses.parse(
            model=model, input="Tell me about John Doe aged 30.", text_format=Person
        )
        person = response.output_parsed
        self.assertIsInstance(person, Person)


if __name__ == "__main__":
    unittest.main()
