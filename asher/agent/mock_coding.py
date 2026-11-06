"""Deterministic, in-memory replay adapter. Only disposable fixtures use it."""
from dataclasses import dataclass
from uuid import uuid4

from asher.agent.project_contracts import AgentCapabilities, AgentEvent, AgentStatus, confined_file


@dataclass(frozen=True)
class ReplayTurn:
    patches: tuple[tuple[str, str], ...] = ()
    statuses: tuple[AgentStatus, ...] = (AgentStatus.RUNNING, AgentStatus.COMPLETE)


class MockCodingAgentAdapter:
    def __init__(self, turns: tuple[ReplayTurn, ...]):
        self.turns = tuple(turns)
        self.sessions = {}
        self.submissions = 0

    def probe_capabilities(self):
        return AgentCapabilities()

    def open_session(self, profile):
        identity = uuid4().hex
        self.sessions[identity] = {'profile': profile, 'turn': -1, 'position': 0, 'sequence': 0, 'keys': set(), 'cancelled': False}
        return identity

    def submit(self, session, prompt, idempotency_key, token):
        state = self.sessions[session]
        token.raise_if_cancelled()
        if state['cancelled']:
            raise RuntimeError('Mock session is cancelled')
        if idempotency_key in state['keys']:
            return
        state['keys'].add(idempotency_key)
        state['turn'] += 1
        state['position'] = 0
        self.submissions += 1
        if state['turn'] >= len(self.turns):
            raise RuntimeError('Replay fixture exhausted')
        for name, content in self.turns[state['turn']].patches:
            token.raise_if_cancelled()
            # The fixture can intentionally violate the profile's allowed-file
            # list, so the independent supervisor must detect that violation.
            # It can never escape the disposable root or alter Git metadata.
            if name.casefold().startswith(('.git', '.env')):
                raise ValueError('Fixture cannot alter Git metadata or secrets')
            path = confined_file(state['profile'].repo_root, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding='utf-8')

    continue_session = submit

    def get_status(self, session):
        state = self.sessions[session]
        if state['cancelled']:
            return AgentEvent(AgentStatus.CANCELLED, state['sequence'] + 1)
        statuses = self.turns[state['turn']].statuses
        status = statuses[min(state['position'], len(statuses) - 1)]
        state['position'] += 1
        state['sequence'] += 1
        return AgentEvent(status, state['sequence'], 30 if status is AgentStatus.QUOTA else None)

    def fetch_artifacts(self, session):
        state = self.sessions[session]
        return tuple(name for name, _ in self.turns[state['turn']].patches)

    def cancel(self, session):
        self.sessions[session]['cancelled'] = True
