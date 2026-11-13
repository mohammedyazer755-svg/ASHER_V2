"""Owner-run, hidden-input credential setup. Never prints or saves a plaintext key."""
import getpass
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asher.security.secrets import WindowsCredentialStore

def main():
    key = getpass.getpass('Paste your Groq API key (hidden; press Enter): ').strip()
    if not key:
        raise SystemExit('No key entered; nothing changed.')
    WindowsCredentialStore().set('groq', key, confirmed=True)
    print('Groq credential saved in Windows Credential Manager. The key was not printed.')
    print('Set ASHER_CREDENTIAL_STORE=windows in .env, then use START_ASHER_ONLINE.cmd.')

if __name__ == '__main__':
    main()
