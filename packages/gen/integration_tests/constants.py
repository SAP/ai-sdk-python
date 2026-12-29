# The models below are used for testing purposes in the integration tests.
# The models are chosen based on the following criteria
# - to cover a variety of functionalities and capabilities across different providers, and
# - to save costs by using smaller models where possible, and
# - to ensure that the latest models are used for testing.

AMAZON_NOVA_MICRO_TEST_MODEL = "amazon--nova-micro"
AMAZON_TITAN_EMBEDDING_TEST_MODEL = "amazon--titan-embed-text"
CLAUDE_4_5_SONNET_TEST_MODEL = "anthropic--claude-4.5-sonnet"
CLAUDE_4_5_HAIKU_TEST_MODEL = "anthropic--claude-4.5-haiku"
CLAUDE_4_6_SONNET_TEST_MODEL = "anthropic--claude-4.6-sonnet"
CLAUDE_4_8_OPUS_TEST_MODEL = "anthropic--claude-4.8-opus"
GEMINI_3_8_FLASH_TEST_MODEL = "gemini-3.8-flash"
GOOGLE_EMBEDDING_TEST_MODEL = "gemini-embedding"
NVIDIA_EMBEDDING_TEST_MODEL = "nvidia--llama-3.2-nv-embedqa-1b"
OPENAI_EMBEDDING_TEST_MODEL = "text-embedding-3-small"
OPENAI_GPT_4O_MINI_TEST_MODEL = "gpt-4o-mini"
OPENAI_GPT_5_TEST_MODEL_NANO = "gpt-5-nano"
OPENAI_GPT_5_TEST_MODEL = "gpt-5"
OPENAI_GPT_5_MINI_TEST_MODEL = "gpt-5-mini"
OPENAI_GPT_5_3_CODEX_TEST_MODEL = "gpt-5.3-codex"
OPENAI_GPT_5_6_TERRA_TEST_MODEL = "gpt-5.6-terra"
MISTRAL_TEST_MODEL = "mistralai--mistral-small-instruct"
PERPLEXITY_TEST_MODEL = "sonar"
PERPLEXITY_SONAR_DEEP_RESEARCH_TEST_MODEL = "sonar-deep-research"
COHERE_COMMAND_A_TEST_MODEL = "cohere--command-a-reasoning"
SAP_RPT_1_0_TEST_MODEL = "sap-rpt-1-small"
SAP_RPT_1_5_TEST_MODEL = "sap-rpt-1.5"
SAP_RPT_1_6_TEST_MODEL = "sap-rpt-1.6"
DROPPED_MODEL_PARAMS_HEADER = "x-orchestration-dropped-model-params"
DROP_TRIGGER_PARAMS = {"frequency_penalty": 0.5}
