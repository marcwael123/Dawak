"""Gemini adapter for the assistant's bounded, application-owned tool loop."""
import json
from contextlib import asynccontextmanager

from google import genai
from google.genai import errors, types


class ModelRateLimited(Exception):
    """The model refused this request because of rate or quota limits."""


class GeminiProvider:
    def __init__(self, client, model, output_tokens):
        self.client = client
        self.model = model
        self.output_tokens = output_tokens
        self.contents = []
        self.last_calls = {}

    async def decide(self, messages, tools):
        if not self.contents:
            self.contents.append(types.Content(role="user", parts=[types.Part(text=messages[1]["content"])]))
        else:
            previous = messages[-1]
            name, native_id = self.last_calls[previous["tool_call_id"]]
            payload = json.loads(previous["content"])
            self.contents.append(types.Content(role="user", parts=[types.Part(
                function_response=types.FunctionResponse(name=name, id=native_id, response=payload))]))
        declarations = [types.FunctionDeclaration(
            name=entry["function"]["name"], description=entry["function"]["description"],
            parameters_json_schema=entry["function"]["parameters"]) for entry in tools]
        try:
            response = await self.client.models.generate_content(
                model=self.model, contents=self.contents,
                config=types.GenerateContentConfig(
                    system_instruction=messages[0]["content"], max_output_tokens=self.output_tokens,
                    candidate_count=1, thinking_config=types.ThinkingConfig(thinking_level="minimal"),
                    tools=[types.Tool(function_declarations=declarations)] if declarations else None,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)))
        except errors.APIError as error:
            if error.code == 429:
                raise ModelRateLimited() from None
            raise
        content = response.candidates[0].content if response.candidates else None
        if not content or not content.parts:
            raise ValueError("No model response.")
        # Replay native content unchanged so Gemini receives opaque thought signatures.
        self.contents.append(content)
        self.last_calls.clear()
        calls = []
        for part in content.parts:
            if part.function_call:
                call = part.function_call
                local_id = call.id or f"gemini-{len(self.contents)}-{len(calls)}"
                self.last_calls[local_id] = (call.name, call.id)
                calls.append({"id": local_id, "type": "function", "function": {
                    "name": call.name, "arguments": json.dumps(call.args or {})}})
        answer = "".join(part.text for part in content.parts if part.text and not part.thought)
        if not answer and not calls:
            raise ValueError("No usable model response.")
        return {"content": answer, "tool_calls": calls}


@asynccontextmanager
async def gemini_provider(config):
    options = types.HttpOptions(
        api_version="v1", timeout=config["LLM_REQUEST_TIMEOUT"] * 1000,
        retry_options=types.HttpRetryOptions(attempts=1),
        async_client_args={"trust_env": False})
    async with genai.Client(api_key=config["GEMINI_API_KEY"], vertexai=False, http_options=options).aio as client:
        yield GeminiProvider(client, config["GEMINI_MODEL"], config["LLM_MAX_OUTPUT_TOKENS"])
