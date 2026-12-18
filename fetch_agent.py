"""Fetch.ai mailbox adapter for a bounded public-repository interview job.

Run with Python 3.12 and uagents>=0.25.5 after AGENT_SEED is set privately.
Registration, agent profile, and continuous hosting require separate approval.
"""

from __future__ import annotations

import asyncio
import os

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement, ChatMessage, TextContent, chat_protocol_spec,
)

from agent_router import AgentRouter

AGENT_SLA_SECONDS = 18
JOB_TIMEOUT_SECONDS = 18
seed = os.environ.get("AGENT_SEED")
if not seed:
    raise RuntimeError("Set AGENT_SEED in the server environment; do not put it in source control.")

agent = Agent(name="grill-me-on-my-code", seed=seed, mailbox=True, publish_agent_details=True)
chat = Protocol(spec=chat_protocol_spec)
router = AgentRouter()


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, message: ChatMessage):
    # The acknowledgement precedes network retrieval; ASI:One need not wait in silence.
    await ctx.send(sender, ChatAcknowledgement(acknowledged_msg_id=message.msg_id))
    text = " ".join(item.text for item in message.content if isinstance(item, TextContent))
    ctx.logger.info("chat message received: %r", text[:160])
    if not text.strip():
        reply = "Send one public GitHub repository URL to get five source-verified interview questions."
    else:
        try:
            # GitHub's stdlib calls block; run them off the message event loop.
            reply = await asyncio.wait_for(asyncio.to_thread(router.handle, sender, text), JOB_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            reply = "The repository check exceeded 18 seconds. No questions were issued; try again later."
        except Exception as exc:
            # Provider and unsupported-repository failures become clear user-facing messages.
            reply = f"I could not build the question set: {exc}"
    await ctx.send(sender, ChatMessage(content=[TextContent(type="text", text=reply)]))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, message: ChatAcknowledgement):
    ctx.logger.info("The reply was acknowledged.")


agent.include(chat, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
