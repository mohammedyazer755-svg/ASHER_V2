"""Truthful provider configuration labels; never publish keys or endpoint values."""
from .theme_tokens import PALETTE

LOCAL_BADGE = '\U0001f7e2 100% Local Processing (Whisper + Ollama)'
CLOUD_BADGE = '\U0001f7e1 Cloud Provider Configured'


def privacy_snapshot(status):
    cloud = bool(getattr(status, 'cloud_provider_configured', False) or getattr(status, 'api_configured', False))
    return {'label': CLOUD_BADGE if cloud else LOCAL_BADGE,
            'cloudConfigured': cloud,
            'color': PALETTE['warning'] if cloud else PALETTE['positive'],
            'description': getattr(status, 'privacy_description', '') or
                'The badge describes processing providers, not external search or communication tools. Cloud configuration does not imply a request was sent.'}
