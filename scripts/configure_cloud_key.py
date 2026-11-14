"""Owner-run, hidden-input credential setup. Never prints or saves a plaintext key."""
import getpass
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asher.security.secrets import WindowsCredentialStore

def main():
    parser = argparse.ArgumentParser(description='Store an owner-provided cloud credential locally.')
    parser.add_argument('--provider', choices=('groq','gemini','openai'), default='groq')
    provider = parser.parse_args().provider
    key = getpass.getpass(f'Paste your {provider} API key (hidden; press Enter): ').strip()
    if not key:
        raise SystemExit('No key entered; nothing changed.')
    WindowsCredentialStore().set(provider, key, confirmed=True)
    print(f'{provider} credential saved in Windows Credential Manager.')
    print('Set ASHER_CREDENTIAL_STORE=windows in .env, then use START_ASHER_ONLINE.cmd.')

if __name__ == '__main__':
    main()
