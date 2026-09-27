"""Public view and presentation exports for the desktop coordinator."""
from .activity_view import ConversationPage, ActivityPage
from .approvals_view import ConfirmationPage
from .base_page import _Page, scroll_area, format_header
from .companion_presentation import CompanionPresentationMixin
from .companion_view import CompanionModePage
from .home_view import HomePage
from .memory_view import MemoryPage, MemoryActions
from .presentation import PresentationMixin
from .safety_view import UsersPage, PermissionsPage, SafetyActions
from .settings_view import SettingsPage, DiagnosticsPage, SettingsActions
from .recovery_actions import RecoveryActions
from .setup_wizard import SetupWizard, AudioDevice, query_audio_devices, play_test_chime
from .workspace import WorkspaceMixin

__all__ = [
    "_Page",
    "scroll_area",
    "format_header",
    "HomePage",
    "CompanionModePage",
    "ConversationPage",
    "ActivityPage",
    "ConfirmationPage",
    "MemoryPage",
    "UsersPage",
    "PermissionsPage",
    "SettingsPage",
    "DiagnosticsPage",
    "MemoryActions",
    "SafetyActions",
    "SettingsActions",
    "RecoveryActions",
    "SetupWizard",
    "AudioDevice",
    "query_audio_devices",
    "play_test_chime",
    "WorkspaceMixin",
    "CompanionPresentationMixin",
    "PresentationMixin",
]
