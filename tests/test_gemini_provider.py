import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from google.genai import errors, types

from assistant_agent import interact, run_loop
from gemini_provider import GeminiProvider, ModelRateLimited, gemini_provider


class GeminiTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_function_round_trip_preserves_signature_and_id(self):
        native = types.Content(role="model", parts=[types.Part(
            thought_signature=b"fixture", function_call=types.FunctionCall(
                id="call-1", name="search_medications", args={"query": "Feverelle"}))])
        model = SimpleNamespace(generate_content=AsyncMock(side_effect=[
            types.GenerateContentResponse(candidates=[types.Candidate(content=native)]),
            types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(
                role="model", parts=[types.Part(text="Found one listing.")]))]),
        ]))
        provider = GeminiProvider(SimpleNamespace(models=model), "gemini-3.5-flash-lite", 300)
        tool = SimpleNamespace(name="search_medications", description="Search", inputSchema={
            "type": "object", "properties": {"query": {"type": "string"}}},
            annotations=SimpleNamespace(readOnlyHint=True))
        session = SimpleNamespace(
            list_tools=AsyncMock(return_value=SimpleNamespace(tools=[tool])),
            call_tool=AsyncMock(return_value=SimpleNamespace(isError=False, structuredContent={"listings": [1]})))
        answer, steps, proposal = await run_loop(provider, session, "Find Feverelle")
        self.assertEqual(answer, "Found one listing.")
        self.assertIsNone(proposal)
        self.assertEqual(len(steps), 1)
        options = model.generate_content.await_args.kwargs
        self.assertTrue(options["config"].automatic_function_calling.disable)
        self.assertEqual(options["config"].max_output_tokens, 300)
        self.assertEqual(options["contents"][1].parts[0].thought_signature, b"fixture")
        result = options["contents"][2].parts[0].function_response
        self.assertEqual((result.id, result.name), ("call-1", "search_medications"))
        self.assertEqual(result.response["untrusted_data"], {"listings": [1]})
        session.call_tool.assert_awaited_once_with("search_medications", {"query": "Feverelle"})

    async def test_http_429_is_not_retried(self):
        generate = AsyncMock(side_effect=errors.ClientError(429, {"error": {"message": "test quota"}}))
        provider = GeminiProvider(SimpleNamespace(models=SimpleNamespace(generate_content=generate)), "test", 300)
        with self.assertRaises(ModelRateLimited):
            await provider.decide([{"content": "system"}, {"content": "user"}], [])
        self.assertEqual(generate.await_count, 1)
        with patch("assistant_agent.mcp_session", side_effect=ExceptionGroup("transport", [ModelRateLimited()])):
            with self.assertRaises(ModelRateLimited):
                await interact({"LLM_TOTAL_TIMEOUT": 5}, "test")

    async def test_official_client_initializes_without_network_request(self):
        async with gemini_provider({"GEMINI_API_KEY": "test-only", "GEMINI_MODEL": "test",
                                    "LLM_MAX_OUTPUT_TOKENS": 256, "LLM_REQUEST_TIMEOUT": 3}) as provider:
            self.assertEqual(provider.output_tokens, 256)

    async def test_model_and_tool_limits(self):
        tool = SimpleNamespace(name="search_medications", description="Search",
                               inputSchema={"type": "object"}, annotations=SimpleNamespace(readOnlyHint=True))
        reply = {"tool_calls": [{"id": "x", "function": {"name": tool.name, "arguments": json.dumps({})}}]}
        for model_limit, tool_limit, expected_models in ((1, 4, 1), (5, 1, 2)):
            session = SimpleNamespace(list_tools=AsyncMock(return_value=SimpleNamespace(tools=[tool])),
                                      call_tool=AsyncMock(return_value=SimpleNamespace(
                                          structuredContent={}, isError=False)))
            provider = SimpleNamespace(decide=AsyncMock(return_value=reply))
            answer, _, _ = await run_loop(provider, session, "Find", model_limit, tool_limit)
            self.assertIn("limit", answer)
            self.assertEqual(provider.decide.await_count, expected_models)
            self.assertEqual(session.call_tool.await_count, 1)
