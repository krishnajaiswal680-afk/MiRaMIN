import os
import uuid
import asyncio
import logging
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware

from ag_ui.core import (
    RunAgentInput,
    EventType,
    RunStartedEvent,
    RunFinishedEvent,
    RunErrorEvent,
    TextMessageContentEvent,
    ToolCallStartEvent,
    ToolCallArgsEvent,
    ToolCallEndEvent,
)
from ag_ui.encoder import EventEncoder

# Import your existing MCP client
from client import FlightOpsMCPClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("FlightOps.AGUIServer")

app = FastAPI(title="FlightOps AG-UI Server")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/")
async def flightops_endpoint(input_data: RunAgentInput, request: Request):
    """FlightOps AG-UI endpoint"""
    accept_header = request.headers.get("accept")
    encoder = EventEncoder(accept=accept_header)

    async def event_generator():
        mcp_client = None
        try:
            # Emit RUN_STARTED
            yield encoder.encode(
                RunStartedEvent(
                    type=EventType.RUN_STARTED,
                    thread_id=input_data.thread_id,
                    run_id=input_data.run_id
                )
            )

            # Initialize MCP client
            mcp_client = FlightOpsMCPClient()
            await mcp_client.connect()

            # Extract user query from last message
            last_message = input_data.messages[-1] if input_data.messages else None
            user_query = last_message.content if last_message else ""

            logger.info(f"Processing query: {user_query}")

            # Run MCP query
            result = await mcp_client.run_query(user_query)

            message_id = str(uuid.uuid4())

            # Stream the summary as text
            if result.get("summary", {}).get("summary"):
                summary_text = result["summary"]["summary"]
                
                yield encoder.encode(
                    TextMessageContentEvent(
                        type=EventType.TEXT_MESSAGE_CONTENT,
                        message_id=message_id,
                        delta=summary_text
                    )
                )

            # Emit tool calls if present
            if result.get("plan"):
                for step in result["plan"]:
                    tool_call_id = f"tool_{uuid.uuid4()}"
                    
                    yield encoder.encode(
                        ToolCallStartEvent(
                            type=EventType.TOOL_CALL_START,
                            tool_call_id=tool_call_id,
                            tool_call_name=step.get("tool"),
                            parent_message_id=message_id
                        )
                    )

                    yield encoder.encode(
                        ToolCallArgsEvent(
                            type=EventType.TOOL_CALL_ARGS,
                            tool_call_id=tool_call_id,
                            delta=str(step.get("arguments", {}))
                        )
                    )

                    yield encoder.encode(
                        ToolCallEndEvent(
                            type=EventType.TOOL_CALL_END,
                            tool_call_id=tool_call_id
                        )
                    )

            # Emit RUN_FINISHED
            yield encoder.encode(
                RunFinishedEvent(
                    type=EventType.RUN_FINISHED,
                    thread_id=input_data.thread_id,
                    run_id=input_data.run_id
                )
            )

        except Exception as error:
            logger.exception("Error in AG-UI endpoint")
            yield encoder.encode(
                RunErrorEvent(
                    type=EventType.RUN_ERROR,
                    message=str(error)
                )
            )
        finally:
            if mcp_client:
                await mcp_client.disconnect()

    return StreamingResponse(
        event_generator(),
        media_type=encoder.get_content_type()
    )

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("AGUI_PORT", "8001"))
    uvicorn.run(app, host="0.0.0.0", port=port)