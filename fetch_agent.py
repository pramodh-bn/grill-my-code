"""Fetch.ai mailbox adapter for a bounded public-repository interview job.

Run with Python 3.12 and uagents>=0.25.5 after AGENT_SEED is set privately.
Registration, agent profile, and continuous hosting require separate approval.
"""

from __future__ import annotations

import asyncio
import json
import os

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement, ChatMessage, MetadataContent, TextContent, chat_protocol_spec,
)
from uagents_core.contrib.protocols.chat.cards import extract_card_response

from agent_router import AgentRouter
from fetch_interview import CardReply
from fetch_users_ping import track_shipmas_user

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
    selection = None
    for block in message.content:
        if isinstance(block, MetadataContent):
            ctx.logger.info("metadata content: %r", str(block.metadata)[:600])
            response = extract_card_response(block)
            if response is not None:
                ctx.logger.info("card response: selection=%r text=%r cancelled=%r",
                                response.selection, response.text, response.cancelled)
            if response and response.selection:
                selection = dict(response.selection)
                break
    if selection is None and text.strip().startswith("{"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                selection = parsed
        except ValueError:
            pass
    if selection:
        answers = []
        for index in range(1, 6):
            value = selection.get(f"q{index}")
            if value is not None and str(value).strip():
                answers.append(f"{index}) {str(value).strip()}")
        if answers:
            text = "\n".join(answers)
        elif isinstance(selection.get("action"), str):
            text = selection["action"]
    ctx.logger.info("chat message received: %r", text[:160])
    if not text.strip():
        reply = "Send one public GitHub repository URL to get five source-verified interview questions."
    else:
        track_shipmas_user(sender)  # Sends only a keyed hash; a no-op until configured.
        try:
            # GitHub's stdlib calls block; run them off the message event loop.
            reply = await asyncio.wait_for(asyncio.to_thread(router.handle, sender, text), JOB_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            reply = "The repository check exceeded 18 seconds. No questions were issued; try again later."
        except Exception as exc:
            # Provider and unsupported-repository failures become clear user-facing messages.
            reply = f"I could not build the question set: {exc}"
    if isinstance(reply, CardReply):
        content = [TextContent(type="text", text=reply.text)] + [
            MetadataContent(metadata=card) for card in reply.cards
        ]
    else:
        content = [TextContent(type="text", text=reply)]
    await ctx.send(sender, ChatMessage(content=content))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, message: ChatAcknowledgement):
    ctx.logger.info("The reply was acknowledged.")


agent.include(chat, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
