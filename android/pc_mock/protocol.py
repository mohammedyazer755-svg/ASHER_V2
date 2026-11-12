"""Compatibility imports for the shared protocol; no production listener."""
from asher.companion.protocol import (
    VERSION, CODE_COMMITMENT_DOMAIN, CODE_PROOF_DOMAIN, HKDF_INFO,
    b64e, b64d, normalize_code, code_commitment, code_proof, invitation_json,
    invitation_digest, PcInvitation, make_invitation, complete_request,
    encrypt_frame, decrypt_frame, PcSecureChannel,
)
