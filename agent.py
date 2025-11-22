from __future__ import annotations

import asyncio
import logging
from dotenv import load_dotenv
import json
import os
from typing import Any

from livekit import rtc, api
from livekit.agents import (
    AgentSession,
    Agent,
    JobContext,
    RunContext,
    get_job_context,
    cli,
    WorkerOptions,
    RoomInputOptions,
)
from livekit.plugins import (
    deepgram,
    openai,
    cartesia,
    silero,
    noise_cancellation,  # noqa: F401
)
from livekit.plugins.turn_detector.english import EnglishModel

# Import tool factories
from tools import (
    create_end_call_tool,
    create_detected_answering_machine_tool,
    # Uncomment these when you're ready to use them:
    # create_transfer_call_tool,
    # create_look_up_availability_tool,
    # create_confirm_appointment_tool,
)

# Import MCP support from LiveKit
from livekit.agents import mcp


# load environment variables, this is optional, only used for local development
load_dotenv(dotenv_path=".env.local")
logger = logging.getLogger("outbound-caller")
logger.setLevel(logging.INFO)

outbound_trunk_id = os.getenv("SIP_OUTBOUND_TRUNK_ID")

# Timeout for waiting for call to be answered (in seconds)
CALL_TIMEOUT = 10


def load_agent_instructions() -> str:
    """Load agent instructions from external file"""
    instructions_file = os.path.join(
        os.path.dirname(__file__), 
        "agent_instructions.txt"
    )
    try:
        with open(instructions_file, "r", encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        logger.error(f"Instructions file not found: {instructions_file}")
        # Fallback to default instructions
        return """
        Apologizes and hang up as soon as the conversation begins.
        """


class OutboundCaller(Agent):
    def __init__(
        self,
        *,
        name: str,
        appointment_time: str,
        dial_info: dict[str, Any],
    ):
        # Store dial_info before creating tools (tools need access to it via closure)
        self.dial_info = dial_info
        
        # keep reference to the participant for transfers
        self.participant: rtc.RemoteParticipant | None = None
        
        # Create base tools with access to self via closures
        tools = [
            create_end_call_tool(self),
            create_detected_answering_machine_tool(self),
            # Uncomment these when you're ready to use them:
            # create_transfer_call_tool(self),
            # create_look_up_availability_tool(self),
            # create_confirm_appointment_tool(self),
        ]
        
        # Get MCP server URL from environment
        mcp_server_url = os.getenv("MCP_SERVER_URL")
        mcp_servers = []
        
        if mcp_server_url:
            logger.info(f"🔌 Configuring MCP server: {mcp_server_url}")
            mcp_servers = [mcp.MCPServerHTTP(mcp_server_url)]
        else:
            logger.warning("⚠️ MCP_SERVER_URL not set, MCP tools will not be loaded")
        
        super().__init__(
            instructions=load_agent_instructions(),
            tools=tools,
            mcp_servers=mcp_servers
        )

    def set_participant(self, participant: rtc.RemoteParticipant):
        self.participant = participant

    async def hangup(self):
        """Helper function to hang up the call by deleting the room"""

        job_ctx = get_job_context()
        await job_ctx.api.room.delete_room(
            api.DeleteRoomRequest(
                room=job_ctx.room.name,
            )
        )


async def entrypoint(ctx: JobContext):
    logger.info(f"connecting to room {ctx.room.name}")
    await ctx.connect()

        
    is_console = ctx.room.name.startswith("mock")

    if is_console:
        # ----- MODO CONSOLE: sin SIP, sin metadata -----
        logger.info("running in console mode, skipping SIP dialing")

        # dial_info dummy solo para que el agente no rompa
        agent = OutboundCaller(
            name="Jayden",
            appointment_time="next Tuesday at 3pm",
            dial_info={},  # no necesitamos phone_number acá
        )

        session = AgentSession(
            vad=silero.VAD.load(),
            llm=openai.realtime.RealtimeModel(),
        )

        # En console simplemente arrancamos la sesión y nos quedamos ahí
        await session.start(
            agent=agent,
            room=ctx.room,
            room_input_options=RoomInputOptions(
                noise_cancellation=noise_cancellation.BVCTelephony(),
            ),
        )
        # Cuando cierres el console (Ctrl+C) termina todo
        return

    # when dispatching the agent, we'll pass it the approriate info to dial the user
    # dial_info is a dict with the following keys:
    # - phone_number: the phone number to dial
    # - transfer_to: the phone number to transfer the call to when requested
    dial_info = json.loads(ctx.job.metadata)
    participant_identity = phone_number = dial_info["phone_number"]

    # look up the user's phone number and appointment details
    # MCP tools will be loaded automatically from the server configured in OutboundCaller
    agent = OutboundCaller(
        name="Jayden",
        appointment_time="next Tuesday at 3pm",
        dial_info=dial_info,
    )

    # using OpenAI's Realtime API for speech-to-speech processing
    session = AgentSession(
        vad=silero.VAD.load(),
        llm=openai.realtime.RealtimeModel(),
    )

    # start the session first before dialing, to ensure that when the user picks up
    # the agent does not miss anything the user says
    session_started = asyncio.create_task(
        session.start(
            agent=agent,
            room=ctx.room,
            room_input_options=RoomInputOptions(
                # enable Krisp background voice and noise removal
                noise_cancellation=noise_cancellation.BVCTelephony(),
            ),
        )
    )

    # `create_sip_participant` starts dialing the user
    try:
        await asyncio.wait_for(
            ctx.api.sip.create_sip_participant(
                api.CreateSIPParticipantRequest(
                    room_name=ctx.room.name,
                    sip_trunk_id=outbound_trunk_id,
                    sip_call_to=phone_number,
                    participant_identity=participant_identity,
                    # function blocks until user answers the call, or if the call fails
                    wait_until_answered=True,
                )
            ),
            timeout=CALL_TIMEOUT
        )

        # wait for the agent session start and participant join
        await session_started
        participant = await ctx.wait_for_participant(identity=participant_identity)
        logger.info(f"participant joined: {participant.identity}")

        agent.set_participant(participant)

    except asyncio.TimeoutError:
        logger.warning(
            f"Call to {phone_number} timed out after {CALL_TIMEOUT} seconds - no answer"
        )
        await session_started  # Ensure session is properly terminated
        ctx.shutdown()

    except api.TwirpError as e:
        logger.error(
            f"error creating SIP participant: {e.message}, "
            f"SIP status: {e.metadata.get('sip_status_code')} "
            f"{e.metadata.get('sip_status')}"
        )
        ctx.shutdown()


if __name__ == "__main__":
    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            agent_name="outbound-caller",
        )
    )
