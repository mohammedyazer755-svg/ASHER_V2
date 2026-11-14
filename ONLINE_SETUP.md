# Online reasoning setup

## Gemini

The current local configuration selects Gemini. Enter your own Google AI Studio key in `D:\VOICE AI\.env` and save it.

```dotenv
ASHER_CLOUD_PROVIDER=gemini
GEMINI_API_KEY=PASTE_YOUR_KEY_HERE_LOCALLY
ASHER_GEMINI_MODEL=gemini-3.1-flash-lite
```

Then reopen `START_ASHER_ONLINE.cmd`. The ordinary `START_ASHER.cmd` selects local reasoning. ASHER uses Google's documented OpenAI-compatible Chat Completions endpoint with strict plan JSON and local validation. The existing OpenAI SDK supplies this transport. Speech recognition runs locally through Whisper, and Windows SAPI handles speech output. A reasoning-provider key does not repair muted microphone input. [Google compatibility documentation](https://aistudio.google.com/docs/openai)

Google currently lists Gemini 3.1 Flash-Lite with a free tier. Account limits and model availability apply. Google states that free-tier content can be used to improve its products. Review that policy before using private content online. Obtain and enter credentials locally. [API keys](https://aistudio.google.com/apikey), [pricing and data-use disclosure](https://aistudio.google.com/docs/pricing#gemini-3.1-flash-lite)

The Gemini transport, strict validation, privacy context and incomplete-response rejection have deterministic tests. A real Gemini request is pending an owner-entered key.

## Groq

Local ASHER works without a cloud key. For this setup use **Groq**, model **`openai/gpt-oss-20b`**. Despite the model name's `openai/` prefix, its credential is a **Groq key**, not an OpenAI or Google/Gemini key.

## Get a key and enter it locally

1. Create/sign into your own [Groq account and API keys page](https://console.groq.com/keys).
2. Stay on the free plan for a no-cost trial; check your account's model availability and quota.
3. Open **`D:\VOICE AI\.env`** locally and add:

```dotenv
GROQ_API_KEY=PASTE_YOUR_GROQ_KEY_HERE_LOCALLY
ASHER_CLOUD_PROVIDER=groq
ASHER_GROQ_MODEL=openai/gpt-oss-20b
```

Do not paste a real key into chat, source code, screenshots or a Git commit. `.env` is ignored by Git. Preserve your other `.env` entries.

4. Double-click **`START_ASHER_ONLINE.cmd`**. This launcher explicitly sets `ASHER_REASONING_MODE=cloud_first` and `ASHER_ALLOW_CLOUD_REASONING=true` for that app process. The regular `START_ASHER.cmd` remains offline-only even if a key exists.

Alternative: store the key in Windows Credential Manager with hidden console input:

```powershell
cd 'D:\VOICE AI'
.\.venv\Scripts\python.exe -B scripts/configure_cloud_key.py
```

Then add `ASHER_CREDENTIAL_STORE=windows` to `.env`. Do not add `GROQ_API_KEY` if using the credential store exclusively. Restart ASHER after adding/changing credentials so the selected provider is reconstructed.

## Parameters already implemented

| Parameter | Value |
|---|---|
| Provider | Groq |
| API key variable | `GROQ_API_KEY` |
| Model | `openai/gpt-oss-20b` |
| Endpoint | `https://api.groq.com/openai/v1/responses` |
| Reasoning effort | `low` |
| Maximum output tokens | 2048 |
| Output | Strict ASHER plan JSON, validated locally |
| Streaming | Off for Groq structured output |
| Timeout / automatic retries | 25 seconds / zero |
| Local speech | CPU Whisper and Windows SAPI; Groq key is not used for speech |

Known simple tools still use deterministic handlers first. Cloud output proposes typed plans only; existing permissions, confirmation, cancellation and Windows authentication decide execution. On a provider failure, the existing routing may fall back locally and reports its actual route. Raw local conversation and saved memory are not added to the cloud context by this adapter; explicit user requests are sent when online reasoning is used.

## Free-tier limits and troubleshooting

Checked against [Groq's official rate limits](https://console.groq.com/docs/rate-limits) on **2026-11-13**: the listed GPT-OSS 20B row is 30 requests/minute, 1,000 requests/day, 8,000 tokens/minute and 200,000 tokens/day. Your account's Limits page is authoritative; limits/availability can change. “Free tier” does not mean unlimited requests or guaranteed availability. If quota returns 429, wait for the provider's reset; do not bypass it with alternate accounts.

The integration follows [Groq's OpenAI compatibility guide](https://console.groq.com/docs/openai), [Responses API](https://console.groq.com/docs/responses-api) and [strict structured output support](https://console.groq.com/docs/structured-outputs). Its smaller bounded context/tool-schema budget helps fit the free-tier token allowance. Groq receives online inference requests; its [data policy](https://console.groq.com/docs/your-data) describes retention exceptions. ASHER does not claim that `store=false` overrides the provider's service policies.

* **Missing key:** online launcher stops with a setup message. Local launcher still works.
* **Authentication error:** check that the value is a Groq key and not a Gemini/OpenAI key; restart after changing it.
* **Quota/error:** inspect the actual route in Diagnostics; no successful cloud turn is claimed merely because a key is configured.
* **Speech:** a Groq key does not supply OpenAI TTS/ASR. Leave the offline voice selected.

The initial recovery used deterministic transport/schema/privacy fixtures. In a follow-up on 2026-11-13, the owner-entered key was moved from the tracked `.env.example` template to the ignored `.env` file without displaying it. The launcher credential check then exited 0. A public greeting through the real Groq provider returned validated plan JSON in 3.105 seconds using `openai/gpt-oss-20b`, with zero tool steps and no private context. Groq's rejection of a vacuous `required: []` on an empty argument object was reproduced and fixed without relaxing closed-object or local tool validation. This confirms that connection, not every cloud-assisted workflow or future quota availability.
