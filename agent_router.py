"""Routes ASI:One messages between the five-question interview and the branch coach."""

from __future__ import annotations

from card_coach import CARD_START_COMMANDS, CardCoachStore
from coach import COACH_START_COMMANDS, CoachStore
from fetch_interview import InterviewStore, PUBLIC_REPO, strip_mentions

HELP_TEXT = (
    "**Copy and send one of these:**\n\n"
    "1. Interview https://github.com/pramodh-bn/conversation-sparring\n"
    "   (or replace the link with any public GitHub repo URL for five source-verified questions)\n"
    "2. coach\n"
    "   (a short dogfooding demo on Grill Me on My Code's own prototype server.py, not your repository)\n"
    "3. coach evict\n"
    "   (a second dogfooding branch: session store eviction at MAX_SESSIONS)\n\n"
    "After a question, reply yes or no then explain, or send numbered answers like \"1) 30 seconds\"."
)


class AgentRouter:
    def __init__(self, interviews=None, coach=None, card_coach=None):
        self.interviews = interviews or InterviewStore()
        self.coach = coach or CoachStore()
        self.card_coach = card_coach or CardCoachStore()

    def handle(self, sender: str, message: str) -> str:
        clean = strip_mentions(message)
        command = clean.lower().strip(" .!")
        if self.card_coach.has_session(sender) and not PUBLIC_REPO.search(clean):
            return self.card_coach.handle(sender, clean)
        if command in CARD_START_COMMANDS:
            self.interviews.clear(sender)
            self.coach.clear(sender)
            return self.card_coach.start(sender, "evict")
        if self.coach.has_session(sender) and not PUBLIC_REPO.search(clean):
            return self.coach.handle(sender, clean)
        if command in COACH_START_COMMANDS:
            self.interviews.clear(sender)
            self.card_coach.clear(sender)
            return self.coach.start(sender)
        if PUBLIC_REPO.search(clean):
            self.coach.clear(sender)
            self.card_coach.clear(sender)
            return self.interviews.handle(sender, message)
        if self.interviews.has_session(sender):
            return self.interviews.handle(sender, message)
        return HELP_TEXT
