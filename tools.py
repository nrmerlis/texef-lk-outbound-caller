"""
Function tools for the outbound caller agent.
Each factory function creates a tool with closure over the agent instance.
"""

import asyncio
import logging
from livekit.agents import function_tool, RunContext, get_job_context
from livekit import api

logger = logging.getLogger("outbound-caller.tools")


def create_end_call_tool(agent):
    """Factory function that creates the end_call tool with closure over agent"""
    
    @function_tool()
    async def end_call(ctx: RunContext):
        """Called when the user wants to end the call"""
        logger.info(f"ending the call for {agent.participant.identity}")
        
        # let the agent finish speaking before hanging up
        await ctx.wait_for_playout()
        
        await agent.hangup()
    
    return end_call


def create_detected_answering_machine_tool(agent):
    """Factory function that creates the detected_answering_machine tool with closure over agent"""
    
    @function_tool()
    async def detected_answering_machine(ctx: RunContext):
        """Called when the call reaches voicemail. Use this tool AFTER you hear the voicemail greeting"""
        logger.info(f"detected answering machine for {agent.participant.identity}")
        await agent.hangup()
    
    return detected_answering_machine


def create_transfer_call_tool(agent):
    """Factory function that creates the transfer_call tool with closure over agent"""
    
    @function_tool()
    async def transfer_call(ctx: RunContext):
        """Transfer the call to a human agent, called after confirming with the user"""
        
        transfer_to = agent.dial_info["transfer_to"]
        if not transfer_to:
            return "cannot transfer call"
        
        logger.info(f"transferring call to {transfer_to}")
        
        # let the message play fully before transferring
        await ctx.session.generate_reply(
            instructions="let the user know you'll be transferring them"
        )
        
        job_ctx = get_job_context()
        try:
            await job_ctx.api.sip.transfer_sip_participant(
                api.TransferSIPParticipantRequest(
                    room_name=job_ctx.room.name,
                    participant_identity=agent.participant.identity,
                    transfer_to=f"tel:{transfer_to}",
                )
            )
            
            logger.info(f"transferred call to {transfer_to}")
        except Exception as e:
            logger.error(f"error transferring call: {e}")
            await ctx.session.generate_reply(
                instructions="there was an error transferring the call."
            )
            await agent.hangup()
    
    return transfer_call


def create_look_up_availability_tool(agent):
    """Factory function that creates the look_up_availability tool with closure over agent"""
    
    @function_tool()
    async def look_up_availability(
        ctx: RunContext,
        date: str,
    ):
        """Called when the user asks about alternative appointment availability
        
        Args:
            date: The date of the appointment to check availability for
        """
        logger.info(
            f"looking up availability for {agent.participant.identity} on {date}"
        )
        await asyncio.sleep(3)
        return {
            "available_times": ["1pm", "2pm", "3pm"],
        }
    
    return look_up_availability


def create_confirm_appointment_tool(agent):
    """Factory function that creates the confirm_appointment tool with closure over agent"""
    
    @function_tool()
    async def confirm_appointment(
        ctx: RunContext,
        date: str,
        time: str,
    ):
        """Called when the user confirms their appointment on a specific date.
        Use this tool only when they are certain about the date and time.
        
        Args:
            date: The date of the appointment
            time: The time of the appointment
        """
        logger.info(
            f"confirming appointment for {agent.participant.identity} on {date} at {time}"
        )
        return "reservation confirmed"
    
    return confirm_appointment

