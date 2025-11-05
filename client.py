# # import os
# # import json
# # import logging
# # import asyncio
# # from typing import List, Dict, Any

# # from dotenv import load_dotenv
# # from openai import AzureOpenAI
# # from mcp import ClientSession
# # from mcp.client.streamable_http import streamablehttp_client

# # from tool_registry import TOOLS

# # # Load environment variables
# # load_dotenv()

# # MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8000").rstrip("/")

# # # Azure OpenAI configuration
# # AZURE_OPENAI_KEY = os.getenv("AZURE_OPENAI_KEY")
# # AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
# # AZURE_OPENAI_DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
# # AZURE_API_VERSION = os.getenv("AZURE_API_VERSION", "2024-12-01-preview")

# # if not AZURE_OPENAI_KEY:
# #     raise RuntimeError("❌ AZURE_OPENAI_KEY not set in environment")

# # logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
# # logger = logging.getLogger("FlightOps.MCPClient")

# # # Initialize Azure OpenAI client
# # client_azure = AzureOpenAI(
# #     api_key=AZURE_OPENAI_KEY,
# #     api_version=AZURE_API_VERSION,
# #     azure_endpoint=AZURE_OPENAI_ENDPOINT
# # )

# # # ---------------------------------------------------------------------
# # #  SYSTEM PROMPTS
# # # ---------------------------------------------------------------------
# # def _build_tool_prompt() -> str:
# #     """Convert TOOLS dict into compact text to feed the LLM."""
# #     lines = []
# #     for name, meta in TOOLS.items():
# #         arg_str = ", ".join(meta["args"])
# #         lines.append(f"- {name}({arg_str}): {meta['desc']}")
# #     return "\n".join(lines)


# # SYSTEM_PROMPT_PLAN = f"""
# # You are an assistant that converts user questions into MCP tool calls.

# # Available tools:
# # {_build_tool_prompt()}

# # You may also generate a MongoDB query directly when the question is complex
# # (e.g., involves filtering, ranges, aggregation, or comparisons between flights).

# # When using 'raw_mongodb_query':
# # - Always include a key "query_json" as a valid MongoDB query (stringified JSON).
# # - Optionally include "limit" to restrict results.
# # - Use fields defined in the schema (like flightLegState.carrier, startStation, delays.total, etc).
# # - Never invent fields or operators.
# # - Use JSON, not Mongo shell syntax.
# # - for passenger information in mongodb its in "flightLegState.pax.passengerCount" 
# # - always

# # Example valid output:
# # {{
# #   "plan": [
# #     {{
# #       "tool": "raw_mongodb_query",
# #       "arguments": {{
# #         "query_json": "{{ 'flightLegState.startStation': 'DEL', 'flightLegState.endStation': 'BOM', 'flightLegState.delays.total': {{ '$gt': '00:30' }} }}",
# #         "limit": 10
# #       }}
# #     }}
# #   ]
# # }}

# # Rules:
# # 1. Output only valid JSON.
# # 2. Always return a top-level key 'plan' as a list.
# # 3. If the query is simple (single flight or delay info), use existing tools.
# # 4. If it’s complex, use raw_mongodb_query.
# # 5. Do not invent tool names.
# # """

# # SYSTEM_PROMPT_SUMMARIZE = """
# # You are an assistant that summarizes tool outputs into a concise, readable answer.
# # Be factual, short, and helpful.
# # """

# # # ---------------------------------------------------------------------
# # #  FLIGHTOPS MCP CLIENT CLASS
# # # ---------------------------------------------------------------------
# # class FlightOpsMCPClient:
# #     def __init__(self, base_url: str = None):
# #         self.base_url = (base_url or MCP_SERVER_URL).rstrip("/")
# #         self.session: ClientSession = None
# #         self._client_context = None

# #     # -------------------- CONNECTION HANDLERS -------------------------
# #     async def connect(self):
# #         try:
# #             logger.info(f"Connecting to MCP server at {self.base_url}")
# #             self._client_context = streamablehttp_client(self.base_url)
# #             read_stream, write_stream, _ = await self._client_context.__aenter__()
# #             self.session = ClientSession(read_stream, write_stream)
# #             await self.session.__aenter__()
# #             await self.session.initialize()
# #             logger.info("✅ Connected to MCP server successfully")
# #         except Exception as e:
# #             logger.error(f"Failed to connect to MCP server: {e}")
# #             raise

# #     async def disconnect(self):
# #         try:
# #             if self.session:
# #                 await self.session.__aexit__(None, None, None)
# #             if self._client_context:
# #                 await self._client_context.__aexit__(None, None, None)
# #             logger.info("Disconnected from MCP server")
# #         except Exception as e:
# #             logger.error(f"Error during disconnect: {e}")

# #     # -------------------- AZURE OPENAI WRAPPER -------------------------
# #     def _call_azure_openai(self, messages: list, temperature: float = 0.2, max_tokens: int = 2048) -> str:
# #         try:
# #             completion = client_azure.chat.completions.create(
# #                 model=AZURE_OPENAI_DEPLOYMENT,
# #                 messages=messages,
# #                 temperature=temperature,
# #                 max_tokens=max_tokens,
# #             )
# #             return completion.choices[0].message.content
# #         except Exception as e:
# #             logger.error(f"Azure OpenAI API error: {e}")
# #             return json.dumps({"error": str(e)})

# #     # -------------------- MCP TOOL CALLS -------------------------
# #     async def list_tools(self) -> dict:
# #         try:
# #             if not self.session:
# #                 await self.connect()
# #             tools_list = await self.session.list_tools()
# #             tools_dict = {tool.name: {"description": tool.description, "inputSchema": tool.inputSchema} for tool in tools_list.tools}
# #             return {"tools": tools_dict}
# #         except Exception as e:
# #             logger.error(f"Error listing tools: {e}")
# #             return {"error": str(e)}

# #     async def invoke_tool(self, tool_name: str, args: dict) -> dict:
# #         try:
# #             if not self.session:
# #                 await self.connect()
# #             logger.info(f"Calling tool: {tool_name} with args: {args}")
# #             result = await self.session.call_tool(tool_name, args)

# #             if result.content:
# #                 content_items = []
# #                 for item in result.content:
# #                     if hasattr(item, 'text'):
# #                         try:
# #                             content_items.append(json.loads(item.text))
# #                         except json.JSONDecodeError:
# #                             content_items.append(item.text)
# #                 if len(content_items) == 1:
# #                     return content_items[0]
# #                 return {"results": content_items}

# #             return {"error": "No content in response"}
# #         except Exception as e:
# #             logger.error(f"Error invoking tool {tool_name}: {e}")
# #             return {"error": str(e)}

# #     # -------------------- LLM PLANNING & SUMMARIZATION -------------------------
# #     def plan_tools(self, user_query: str) -> dict:
# #         """
# #         Ask the LLM to produce a valid JSON plan for which MCP tools to call.
# #         Cleans out Markdown-style fences (```json ... ```), which some models add.
# #         """
# #         messages = [
# #             {"role": "system", "content": SYSTEM_PROMPT_PLAN},
# #             {"role": "user", "content": user_query},
# #         ]

# #         content = self._call_azure_openai(messages, temperature=0.1)
# #         if not content:
# #             logger.warning("⚠️ LLM returned empty response during plan generation.")
# #             return {"plan": []}

        
# #         cleaned = content.strip()
# #         if cleaned.startswith("```"):
            
# #             cleaned = cleaned.strip("`")
# #             if cleaned.lower().startswith("json"):
# #                 cleaned = cleaned[4:].strip()
            
# #             cleaned = cleaned.replace("```", "").strip()

        
# #         if cleaned != content:
# #             logger.debug(f"🔍 Cleaned LLM plan output:\n{cleaned}")

       
# #         try:
# #             plan = json.loads(cleaned)
# #             if isinstance(plan, dict) and "plan" in plan:
# #                 return plan
# #             else:
# #                 logger.warning("⚠️ LLM output did not contain 'plan' key.")
# #                 return {"plan": []}
# #         except json.JSONDecodeError:
# #             logger.warning(f"❌ Could not parse LLM plan output after cleaning:\n{cleaned}")
# #             return {"plan": []}


# #     def summarize_results(self, user_query: str, plan: list, results: list) -> dict:
# #         messages = [
# #             {"role": "system", "content": SYSTEM_PROMPT_SUMMARIZE},
# #             {"role": "user", "content": f"Question:\n{user_query}"},
# #             {"role": "assistant", "content": f"Plan:\n{json.dumps(plan, indent=2)}"},
# #             {"role": "assistant", "content": f"Results:\n{json.dumps(results, indent=2)}"},
# #         ]
# #         summary = self._call_azure_openai(messages, temperature=0.3)
# #         return {"summary": summary}

   
# #     async def run_query(self, user_query: str) -> dict:
# #         """
# #         Full flow:
# #         1. LLM plans which tools to call (including possible MongoDB query).
# #         2. Execute tools sequentially via MCP.
# #         3. Summarize results using LLM.
# #         """
# #         try:
# #             logger.info(f"User query: {user_query}")
# #             plan_data = self.plan_tools(user_query)
# #             plan = plan_data.get("plan", [])
# #             if not plan:
# #                 return {"error": "LLM did not produce a valid tool plan."}

# #             results = []
# #             for step in plan:
# #                 tool = step.get("tool")
# #                 args = step.get("arguments", {})

# #                 # Clean up bad args
# #                 args = {k: v for k, v in args.items() if v and str(v).strip().lower() != "unknown"}

# #                 # Safety for MongoDB query
# #                 if tool == "raw_mongodb_query":
# #                     query_json = args.get("query_json", "")
# #                     if not query_json:
# #                         results.append({"raw_mongodb_query": {"error": "Empty query_json"}})
# #                         continue
# #                     # Enforce safe default limit
# #                     args["limit"] = int(args.get("limit", 50))
# #                     logger.info(f"Executing raw MongoDB query: {query_json}")

# #                 resp = await self.invoke_tool(tool, args)
# #                 results.append({tool: resp})

# #             summary = self.summarize_results(user_query, plan, results)
# #             return {"plan": plan, "results": results, "summary": summary}
# #         except Exception as e:
# #             logger.error(f"Error in run_query: {e}")
# #             return {"error": str(e)}














# import os
# import json
# import logging
# import asyncio
# from typing import List, Dict, Any

# from dotenv import load_dotenv
# from openai import AzureOpenAI
# from mcp import ClientSession
# from mcp.client.streamable_http import streamablehttp_client

# from tool_registry import TOOLS  # Must exist and define TOOLS

# # Load environment variables
# load_dotenv()

# MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8000").rstrip("/")

# # Azure OpenAI configuration
# AZURE_OPENAI_KEY = os.getenv("AZURE_OPENAI_KEY")
# AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
# AZURE_OPENAI_DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
# AZURE_API_VERSION = os.getenv("AZURE_API_VERSION", "2024-12-01-preview")

# if not AZURE_OPENAI_KEY:
#     raise RuntimeError("❌ AZURE_OPENAI_KEY not set in environment")

# logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
# logger = logging.getLogger("FlightOps.MCPClient")

# # Initialize Azure OpenAI client
# client_azure = AzureOpenAI(
#     api_key=AZURE_OPENAI_KEY,
#     api_version=AZURE_API_VERSION,
#     azure_endpoint=AZURE_OPENAI_ENDPOINT
# )

# # ---------------------------------------------------------------------
# #  SYSTEM PROMPTS
# # ---------------------------------------------------------------------
# def _build_tool_prompt() -> str:
#     """Convert TOOLS dict into compact text to feed the LLM."""
#     lines = []
#     for name, meta in TOOLS.items():
#         arg_str = ", ".join(meta.get("args", []))
#         lines.append(f"- {name}({arg_str}): {meta.get('desc', '')}")
#     return "\n".join(lines)


# SYSTEM_PROMPT_PLAN = f"""
# You are an assistant that converts user questions into MCP tool calls.

# Available tools:
# {_build_tool_prompt()}

# You may also generate a MongoDB query directly when the question is complex
# (e.g., involves filtering, ranges, aggregation, or comparisons between flights).

# When using 'raw_mongodb_query':
# - Always include a key "query_json" as a valid MongoDB query (stringified JSON).
# - Optionally include "limit" to restrict results.
# - Use fields defined in the schema (like flightLegState.carrier, startStation, delays.total, etc).
# - Never invent fields or operators.
# - Use JSON, not Mongo shell syntax.
# - for passenger information in mongodb its in "flightLegState.pax.passengerCount" 
# - always

# Example valid output:
# {{
#   "plan": [
#     {{
#       "tool": "raw_mongodb_query",
#       "arguments": {{
#         "query_json": "{{ 'flightLegState.startStation': 'DEL', 'flightLegState.endStation': 'BOM', 'flightLegState.delays.total': {{ '$gt': '00:30' }} }}",
#         "limit": 10
#       }}
#     }}
#   ]
# }}

# Rules:
# 1. Output only valid JSON.
# 2. Always return a top-level key 'plan' as a list.
# 3. If the query is simple (single flight or delay info), use existing tools.
# 4. If it’s complex, use raw_mongodb_query.
# 5. Do not invent tool names.
# """

# SYSTEM_PROMPT_SUMMARIZE = """
# You are an assistant that summarizes tool outputs into a concise, readable answer.
# Be factual, short, and helpful.
# """

# # ---------------------------------------------------------------------
# #  FLIGHTOPS MCP CLIENT CLASS
# # ---------------------------------------------------------------------
# class FlightOpsMCPClient:
#     def __init__(self, base_url: str = None):
#         self.base_url = (base_url or MCP_SERVER_URL).rstrip("/")
#         self.session: ClientSession = None
#         self._client_context = None

#     # -------------------- CONNECTION HANDLERS -------------------------
#     async def connect(self):
#         try:
#             logger.info(f"Connecting to MCP server at {self.base_url}")
#             self._client_context = streamablehttp_client(self.base_url)
#             read_stream, write_stream, _ = await self._client_context.__aenter__()
#             self.session = ClientSession(read_stream, write_stream)
#             await self.session.__aenter__()
#             await self.session.initialize()
#             logger.info("✅ Connected to MCP server successfully")
#         except Exception as e:
#             logger.error(f"Failed to connect to MCP server: {e}")
#             raise

#     async def disconnect(self):
#         try:
#             if self.session:
#                 await self.session.__aexit__(None, None, None)
#             if self._client_context:
#                 await self._client_context.__aexit__(None, None, None)
#             logger.info("Disconnected from MCP server")
#         except Exception as e:
#             logger.error(f"Error during disconnect: {e}")

#     # -------------------- AZURE OPENAI WRAPPER -------------------------
#     def _call_azure_openai(self, messages: list, temperature: float = 0.2, max_tokens: int = 2048) -> str:
#         try:
#             completion = client_azure.chat.completions.create(
#                 model=AZURE_OPENAI_DEPLOYMENT,
#                 messages=messages,
#                 temperature=temperature,
#                 max_tokens=max_tokens,
#             )
#             return completion.choices[0].message.content
#         except Exception as e:
#             logger.error(f"Azure OpenAI API error: {e}")
#             return json.dumps({"error": str(e)})

#     # -------------------- MCP TOOL CALLS -------------------------
#     async def list_tools(self) -> dict:
#         try:
#             if not self.session:
#                 await self.connect()
#             tools_list = await self.session.list_tools()
#             tools_dict = {tool.name: {"description": tool.description, "inputSchema": tool.inputSchema} for tool in tools_list.tools}
#             return {"tools": tools_dict}
#         except Exception as e:
#             logger.error(f"Error listing tools: {e}")
#             return {"error": str(e)}

#     async def invoke_tool(self, tool_name: str, args: dict) -> dict:
#         try:
#             if not self.session:
#                 await self.connect()
#             logger.info(f"Calling tool: {tool_name} with args: {args}")
#             result = await self.session.call_tool(tool_name, args)

#             if result.content:
#                 content_items = []
#                 for item in result.content:
#                     if hasattr(item, 'text'):
#                         try:
#                             content_items.append(json.loads(item.text))
#                         except json.JSONDecodeError:
#                             content_items.append(item.text)
#                 if len(content_items) == 1:
#                     return content_items[0]
#                 return {"results": content_items}

#             return {"error": "No content in response"}
#         except Exception as e:
#             logger.error(f"Error invoking tool {tool_name}: {e}")
#             return {"error": str(e)}

#     # -------------------- LLM PLANNING & SUMMARIZATION -------------------------
#     def plan_tools(self, user_query: str) -> dict:
#         messages = [
#             {"role": "system", "content": SYSTEM_PROMPT_PLAN},
#             {"role": "user", "content": user_query},
#         ]

#         content = self._call_azure_openai(messages, temperature=0.1)
#         if not content:
#             logger.warning("⚠️ LLM returned empty response during plan generation.")
#             return {"plan": []}

#         cleaned = content.strip()
#         if cleaned.startswith("```"):
#             cleaned = cleaned.strip("`")
#             if cleaned.lower().startswith("json"):
#                 cleaned = cleaned[4:].strip()
#             cleaned = cleaned.replace("```", "").strip()

#         try:
#             plan = json.loads(cleaned)
#             if isinstance(plan, dict) and "plan" in plan:
#                 return plan
#             else:
#                 logger.warning("⚠️ LLM output did not contain 'plan' key.")
#                 return {"plan": []}
#         except json.JSONDecodeError:
#             logger.warning(f"❌ Could not parse LLM plan output after cleaning:\n{cleaned}")
#             return {"plan": []}

#     def summarize_results(self, user_query: str, plan: list, results: list) -> dict:
#         messages = [
#             {"role": "system", "content": SYSTEM_PROMPT_SUMMARIZE},
#             {"role": "user", "content": f"Question:\n{user_query}"},
#             {"role": "assistant", "content": f"Plan:\n{json.dumps(plan, indent=2)}"},
#             {"role": "assistant", "content": f"Results:\n{json.dumps(results, indent=2)}"},
#         ]
#         summary = self._call_azure_openai(messages, temperature=0.3)
#         return {"summary": summary}

#     # -------------------- MAIN QUERY HANDLER -------------------------
#     async def run_query(self, user_query: str) -> dict:
#         """
#         Full flow:
#         1. Detect direct UTC → local time conversion requests.
#         2. Else, LLM plans which tools to call (including possible MongoDB query).
#         3. Execute tools sequentially via MCP.
#         4. Summarize results using LLM.
#         """
#         try:
#             logger.info(f"User query: {user_query}")

#             # 🕒 Step 1: Handle direct UTC → local time request
#             if "utc" in user_query.lower() and "time" in user_query.lower():
#                 try:
#                     from time_converter_tool import handle_time_request
#                     response = handle_time_request(user_query)
#                     return {
#                         "plan": [{"tool": "convert_utc_to_local_time", "arguments": {"user_input": user_query}}],
#                         "results": [{"convert_utc_to_local_time": response}],
#                         "summary": {"summary": response},
#                     }
#                 except Exception as e:
#                     logger.error(f"Time conversion error: {e}")

#             # 🧠 Step 2: LLM Planning
#             plan_data = self.plan_tools(user_query)
#             plan = plan_data.get("plan", [])
#             if not plan:
#                 return {"error": "LLM did not produce a valid tool plan."}

#             results = []
#             for step in plan:
#                 tool = step.get("tool")
#                 args = step.get("arguments", {})

#                 # Clean up bad args
#                 args = {k: v for k, v in args.items() if v and str(v).strip().lower() != "unknown"}

#                 # MongoDB safeguard
#                 if tool == "raw_mongodb_query":
#                     query_json = args.get("query_json", "")
#                     if not query_json:
#                         results.append({"raw_mongodb_query": {"error": "Empty query_json"}})
#                         continue
#                     args["limit"] = int(args.get("limit", 50))
#                     logger.info(f"Executing raw MongoDB query: {query_json}")

#                 resp = await self.invoke_tool(tool, args)
#                 results.append({tool: resp})

#             # Step 3: Summarize
#             summary = self.summarize_results(user_query, plan, results)
#             return {"plan": plan, "results": results, "summary": summary}

#         except Exception as e:
#             logger.error(f"Error in run_query: {e}")
#             return {"error": str(e)}




# #----------------------- updated code ------------------------




import os
import json
import logging
import asyncio
from typing import List, Dict, Any

from dotenv import load_dotenv
from openai import AzureOpenAI
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from tool_registry import TOOLS

# Color reset function
def reset_terminal_colors():
    """Reset terminal colors to prevent light text issues"""
    print("\033[0m", end="")

# Load environment variables
load_dotenv()

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8000").rstrip("/")

# Azure OpenAI configuration
AZURE_OPENAI_KEY = os.getenv("AZURE_OPENAI_KEY")
AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
AZURE_API_VERSION = os.getenv("AZURE_API_VERSION", "2024-12-01-preview")

if not AZURE_OPENAI_KEY:
    raise RuntimeError("❌ AZURE_OPENAI_KEY not set in environment")

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("FlightOps.MCPClient")

# Initialize Azure OpenAI client
client_azure = AzureOpenAI(
    api_key=AZURE_OPENAI_KEY,
    api_version=AZURE_API_VERSION,
    azure_endpoint=AZURE_OPENAI_ENDPOINT
)


def _build_tool_prompt() -> str:
    """Convert TOOLS dict into compact text to feed the LLM."""
    lines = []
    for name, meta in TOOLS.items():
        arg_str = ", ".join(meta["args"])
        lines.append(f"- {name}({arg_str}): {meta['desc']}")
    return "\n".join(lines)


# SYSTEM_PROMPT_PLAN = f"""
# You are an assistant that converts user questions into MCP tool calls.
# Use only these tools exactly as defined below:

# {_build_tool_prompt()}

# Rules:
# 1. Output only valid JSON.
# 2. Always return a top-level key 'plan' as a list.
# 3. If the user asks about current time or converting UTC to local time,
#    use the tool "convert_utc_to_local_time" with arguments:
#    - utc_time_str: (UTC datetime string, e.g. "2024-06-23 13:25")
#    - timezone_str: (e.g. "Asia/Kolkata", "America/New_York")
# 4. For flight info, use get_flight_basic_info or get_delay_summary.
# 5. Do not invent tool names.
# 6. If carrier or date not mentioned, omit them instead of writing 'unknown'.
# 7. Only use "tool" as key, not "name".
# """

# SYSTEM_PROMPT_SUMMARIZE = """
# You are an assistant that summarizes tool outputs into a concise answer.
# Focus on clarity and readability.
# """



SYSTEM_PROMPT_PLAN = f"""
You are an assistant that converts user questions into MCP tool calls.
Use only these tools exactly as defined below:

{_build_tool_prompt()}

Rules:
1. Output only valid JSON.
2. Always return a top-level key 'plan' as a list.
3. If the user asks about current time or converting UTC to local time,
   use the tool "convert_utc_to_local_time" with arguments:
   - utc_time_str: (UTC datetime string, e.g. "2024-06-23 13:25")
   - timezone_str: (e.g. "Asia/Kolkata", "America/New_York")
   Note: The conversion adds +5 hours and 30 minutes (IST offset) to the UTC time by default.
4. For flight info, use get_flight_basic_info or get_delay_summary.
5. Do not invent tool names.
6. If carrier or date not mentioned, omit them instead of writing 'unknown'.
7. Only use "tool" as key, not "name".
"""

SYSTEM_PROMPT_SUMMARIZE = """
You are an assistant that summarizes tool outputs into a concise and user-friendly answer.
When summarizing time conversions, clearly mention the UTC time, the +5:30 hour offset applied,
and the resulting local (IST) time. Focus on clarity and readability.
"""


class FlightOpsMCPClient:
    def __init__(self, base_url: str = None):
        self.base_url = (base_url or MCP_SERVER_URL).rstrip("/")
        self.session: ClientSession = None
        self._client_context = None

    async def connect(self):
        """Connect to the MCP server using streamable-http transport."""
        try:
            logger.info(f"Connecting to MCP server at {self.base_url}")
            self._client_context = streamablehttp_client(self.base_url)
            read_stream, write_stream, _ = await self._client_context.__aenter__()
            self.session = ClientSession(read_stream, write_stream)
            await self.session.__aenter__()
            await self.session.initialize()
            logger.info("✅ Connected to MCP server successfully")
        except Exception as e:
            logger.error(f"Failed to connect to MCP server: {e}")
            reset_terminal_colors()
            raise

    async def disconnect(self):
        """Disconnect from the MCP server."""
        try:
            if self.session:
                await self.session.__aexit__(None, None, None)
            if self._client_context:
                await self._client_context.__aexit__(None, None, None)
            logger.info("Disconnected from MCP server")
        except Exception as e:
            logger.error(f"Error during disconnect: {e}")

    def _call_azure_openai(self, messages: list, temperature: float = 0.2, max_tokens: int = 2048) -> str:
        """Internal helper for Azure OpenAI chat completions."""
        try:
            completion = client_azure.chat.completions.create(
                model=AZURE_OPENAI_DEPLOYMENT,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return completion.choices[0].message.content
        except Exception as e:
            logger.error(f"Azure OpenAI API error: {e}")
            return json.dumps({"error": str(e)})

    # ---------- MCP Server Interaction ----------

    async def list_tools(self) -> dict:
        """List available tools from the MCP server."""
        try:
            if not self.session:
                await self.connect()

            tools_list = await self.session.list_tools()
            tools_dict = {}
            for tool in tools_list.tools:
                tools_dict[tool.name] = {
                    "description": tool.description,
                    "inputSchema": tool.inputSchema,
                }
            return {"tools": tools_dict}
        except Exception as e:
            logger.error(f"Error listing tools: {e}")
            return {"error": str(e)}

    async def invoke_tool(self, tool_name: str, args: dict) -> dict:
        """Invoke a tool by name with arguments via MCP protocol."""
        try:
            if not self.session:
                await self.connect()

            logger.info(f"Calling tool: {tool_name} with args: {args}")
            result = await self.session.call_tool(tool_name, args)

            if result.content:
                content_items = []
                for item in result.content:
                    if hasattr(item, "text"):
                        try:
                            content_items.append(json.loads(item.text))
                        except json.JSONDecodeError:
                            content_items.append(item.text)

                if len(content_items) == 1:
                    return content_items[0]
                return {"results": content_items}

            return {"error": "No content in response"}
        except Exception as e:
            logger.error(f"Error invoking tool {tool_name}: {e}")
            return {"error": str(e)}

    # ---------- LLM Wrappers ----------

    def plan_tools(self, user_query: str) -> dict:
        """Use Azure OpenAI to generate a plan of tool calls."""
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT_PLAN},
            {"role": "user", "content": user_query},
        ]
        content = self._call_azure_openai(messages, temperature=0.1)

        if not content:
            logger.warning("⚠️ LLM returned empty plan response.")
            return {"plan": []}

        # Clean markdown fences ```json ... ```
        cleaned = content.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.lower().startswith("json"):
                cleaned = cleaned[4:].strip()
            cleaned = cleaned.replace("```", "").strip()

        try:
            plan = json.loads(cleaned)
            if isinstance(plan, dict) and "plan" in plan:
                return plan
            else:
                logger.warning("⚠️ Parsed JSON does not contain 'plan' key.")
                return {"plan": []}
        except json.JSONDecodeError:
            logger.warning(f"❌ Could not parse LLM plan output:\n{cleaned}")
            return {"plan": []}

    def summarize_results(self, user_query: str, plan: list, results: list) -> dict:
        """Use Azure OpenAI to summarize results into human-friendly output."""
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT_SUMMARIZE},
            {"role": "user", "content": f"Question:\n{user_query}"},
            {"role": "assistant", "content": f"Plan:\n{json.dumps(plan, indent=2)}"},
            {"role": "assistant", "content": f"Results:\n{json.dumps(results, indent=2)}"},
        ]
        summary = self._call_azure_openai(messages, temperature=0.3)
        return {"summary": summary}

    # ---------- Orchestration ----------

    async def run_query(self, user_query: str) -> dict:
        """
        Full flow:
        1. Use LLM to plan tool calls.
        2. Execute tools sequentially on MCP server.
        3. Summarize results via LLM.
        """
        try:
            logger.info(f"User query: {user_query}")
            plan_data = self.plan_tools(user_query)
            plan = plan_data.get("plan", [])

            if not plan:
                return {"error": "LLM did not produce a valid tool plan."}

            results = []
            for step in plan:
                tool = step.get("tool")
                args = step.get("arguments", {})

                args = {
                    k: v for k, v in args.items()
                    if v is not None and str(v).strip() != "" and str(v).lower() != "unknown"
                }

                if not tool:
                    continue

                logger.info(f"Invoking tool: {tool} with args: {args}")
                resp = await self.invoke_tool(tool, args)
                results.append({tool: resp})

            summary = self.summarize_results(user_query, plan, results)
            return {"plan": plan, "results": results, "summary": summary}
        except Exception as e:
            logger.error(f"Error in run_query: {e}")
            return {"error": str(e)}


# ---------- Manual Test Helper ----------

from datetime import datetime, timedelta

async def test_convert_time():
    """
    Test converting a UTC time to local time by first adding 5 hours 30 minutes
    (to simulate manual conversion to IST), then verifying via the MCP tool.
    """
    client = FlightOpsMCPClient()
    await client.connect()

    # Original UTC time
    utc_time_str = "2024-06-23 13:25"
    utc_dt = datetime.strptime(utc_time_str, "%Y-%m-%d %H:%M")

    # Add 5 hours 30 minutes → simulate conversion to IST (Asia/Kolkata)
    local_dt = utc_dt + timedelta(hours=5, minutes=30)
    local_time_str = local_dt.strftime("%Y-%m-%d %H:%M")

    print(f"🕐 Original UTC Time: {utc_time_str}")
    print(f"🇮🇳 Simulated Local Time (+5:30): {local_time_str}")

    # Call MCP tool to validate conversion
    args = {
        "utc_time_str": utc_time_str,
        "timezone_str": "Asia/Kolkata"
    }

    print("\n🚀 Invoking convert_utc_to_local_time tool...\n")
    result = await client.invoke_tool("convert_utc_to_local_time", args)

    print("✅ Tool Response:")
    print(json.dumps(result, indent=2))

    await client.disconnect()



if __name__ == "__main__":
    asyncio.run(test_convert_time())











