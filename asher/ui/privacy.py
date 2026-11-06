"""Truthful provider configuration labels; never publish keys or endpoint values."""
from .theme_tokens import PALETTE

LOCAL_BADGE = '\U0001f7e2 Local reasoning only'
CLOUD_BADGE = '\U0001f7e1 Cloud Provider Configured'


def route_label(route):
    if route is None or route.status == 'not_used':
        return ''
    location = 'Local' if route.local else 'Cloud'
    model = (' / ' + route.model) if route.model else ''
    failed = any(item.get('status') == 'failed' for item in route.attempts)
    return f'{location}: {route.provider}{model} · {route.status} · {route.latency_ms:.0f} ms' + (' · after provider failure' if failed else '')


def privacy_snapshot(status):
    cloud = bool(getattr(status, 'cloud_provider_configured', False) or getattr(status, 'api_configured', False))
    mode = getattr(status, 'reasoning_mode', None)
    label = ('\U0001f7e2 Local reasoning only · cloud configured' if cloud else LOCAL_BADGE) if mode == 'offline_only' else CLOUD_BADGE if cloud else LOCAL_BADGE
    route = getattr(status, 'last_reasoning_route', None)
    used = (route.provider + (' / ' + route.model if route.model else '') + ' · ' + route.status) if route and route.status != 'not_used' else ''
    return {'label': label,
            'cloudConfigured': cloud,
            'color': PALETTE['warning'] if cloud else PALETTE['positive'],
            'description': (getattr(status, 'privacy_description', '') or
                'The badge describes processing providers, not external search or communication tools. Cloud configuration does not imply a request was sent.') + (' Last reasoning: ' + used if used else '')}
