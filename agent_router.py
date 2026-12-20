"""Routes ASI:One messages between the five-question interview and the branch coach."""

from __future__ import annotations

from card_coach import CARD_START_COMMANDS, CardCoachStore
from coach import COACH_START_COMMANDS, CoachStore
from coach_presentation import welcome_reply
from fetch_interview import CardReply, InterviewStore, PUBLIC_REPO, PROVIDER_LABELS, PROVIDER_WORDS, strip_mentions

HELP_TEXT = (
    "Copy and send one of these:\n\n"
    "1. Interview <paste a public GitHub repo URL>\n"
    "   (five source-verified questions from that repo)\n"
    "2. coach\n"
    "   (a short dogfooding demo on Grill Me on My Code's own prototype server.py, not your repository)\n"
    "3. coach evict\n"
    "   (a second dogfooding branch: session store eviction at MAX_SESSIONS)\n\n"
    "You can also choose a lens before a repository URL: backend, frontend, security, or design.\n"
    "To switch model providers, send shipmas, nexus, nebius, or fireworks.\n\n"
    "After a question, reply yes or no then explain, or send numbered answers like \"1) 30 seconds\"."
)
HELP_COMMANDS = {"help", "start", "examples", "menu", "hello", "hi"}


class AgentRouter:
    def __init__(self, interviews=None, coach=None, card_coach=None, cards: bool = True):
        self.interviews = interviews or InterviewStore()
        self.coach = coach or CoachStore(cards=cards)
        self.card_coach = card_coach or CardCoachStore(cards=cards)
        self.cards = cards

    def handle(self, sender: str, message: str) -> str | CardReply:
        clean = strip_mentions(message)
        command = clean.lower().strip(" .!")
        if command in PROVIDER_WORDS:
            provider = self.interviews.set_provider(sender, PROVIDER_WORDS[command])
            return f"Using {PROVIDER_LABELS[provider]} for the next interview."
        if command.startswith("use "):
            token = command[4:].strip(" .!")
            if token in PROVIDER_WORDS:
                provider = self.interviews.set_provider(sender, PROVIDER_WORDS[token])
                return f"Using {PROVIDER_LABELS[provider]} for the next interview."
        if command == "provider":
            provider = self.interviews.provider_for(sender)
            return f"Current provider: {PROVIDER_LABELS[provider]}."
        if command in HELP_COMMANDS:
            return welcome_reply() if self.cards else HELP_TEXT
        # Explicit starter buttons must work even while another session is active.
        if command in CARD_START_COMMANDS:
            self.interviews.clear(sender)
            self.coach.clear(sender)
            return self.card_coach.start(sender, "evict")
        if command in COACH_START_COMMANDS:
            self.interviews.clear(sender)
            self.card_coach.clear(sender)
            return self.coach.start(sender)
        if self.card_coach.has_session(sender) and not PUBLIC_REPO.search(clean):
            return self.card_coach.handle(sender, clean)
        if self.coach.has_session(sender) and not PUBLIC_REPO.search(clean):
            return self.coach.handle(sender, clean)
        if PUBLIC_REPO.search(clean):
            self.coach.clear(sender)
            self.card_coach.clear(sender)
            return self.interviews.handle(sender, message)
        if self.interviews.has_session(sender):
            return self.interviews.handle(sender, message)
        return welcome_reply() if self.cards else HELP_TEXT
