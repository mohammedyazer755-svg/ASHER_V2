"""Honest manual fallback: installed IDE is not an installed agent CLI."""
import shutil

from asher.agent.project_contracts import AgentCapabilities


class AntigravityAdapter:
    def probe_capabilities(self):
        installed = bool(shutil.which('agy'))
        return AgentCapabilities(submit=False, status=False, continuation=False, cancel=False,
            live=True, provider='antigravity', events=False, artifacts=False,
            reason=('agy is installed but its version/permission contract has not been validated.' if installed else
                    'Documented agy agent CLI is not installed on PATH; the IDE alone is unsupported.')
                   + ' Review and paste the scoped manual handoff yourself.')

    def open_session(self, profile):
        raise ValueError(self.probe_capabilities().reason)

    def submit(self, *args):
        raise ValueError('Antigravity programmatic submission unsupported')

    get_status = fetch_artifacts = continue_session = cancel = submit
