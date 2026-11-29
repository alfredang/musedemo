# AI Coaching Chatbot (Muse Wonder)

[![Model](https://img.shields.io/badge/Model-muse--wonder--1.0-0B6E75?style=for-the-badge)](https://dev.meta.ai/docs/protocols/responses)
[![Python](https://img.shields.io/badge/Python-3.9%2B-092F57?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![No dependencies](https://img.shields.io/badge/Dependencies-none-F4B942?style=for-the-badge)](#run-locally)

A simple coaching role-play chatbot built on Meta's **Muse Wonder** API, based on
[AICoaching](https://github.com/alfredang/AICoaching). You play a manager; Muse Wonder plays a
staff member who fears AI agents will take their job. When you finish, **Get Coach Feedback**
scores your turns on the GROW model plus empathy and job-redesign concreteness.

![AI Coaching Chatbot home screen](screenshot.png)

## Six coaching scenarios

| Person | Role | Coaching tension |
|---|---|---|
| Sarah | Marketing Executive | Fear and work identity |
| David | Customer Service Officer | Anger and betrayal |
| Mei Ling | Data Analyst | Anxiety and withdrawal |
| Arjun | Software Developer | Scepticism and professional pride |
| Aisha | Web Operations Executive | Control and accountability |
| Farah | HR Executive | Ethics and human purpose |

## Run locally

You need Python 3 and a Muse API key from [dev.meta.ai](https://dev.meta.ai/). Nothing to install.

```bash
git clone https://github.com/alfredang/musedemo.git
cd musedemo
cp .env.example .env        # then paste your key after MODEL_API_KEY=
python3 server.py
```

Open http://localhost:8000. The server re-reads `.env` on every request, so a new key takes
effect without a restart. A real `MODEL_API_KEY` environment variable overrides `.env`.

## How it works

- `server.py` serves `public/` and forwards chat turns to `https://api.meta.ai/v1/responses`.
  The API key stays on the server and never reaches the browser.
- The scenario prompts and the coach rubric live in `scenarios.json` on the server, so the page
  can only run the six role-plays, not arbitrary prompts.
- Each request sends the persona as `instructions` and the conversation as `input`
  (`input_text` for your turns, `output_text` for the staff member's replies).
- Muse Wonder reasons at `max` by default, which is slow for chat. `.env` sets
  `MUSE_CHAT_EFFORT=low` and `MUSE_FEEDBACK_EFFORT=medium`; change them if you like.
- Because it needs a server to hold the key, the app is not hosted on GitHub Pages: run it locally.

### Settings (`.env`)

| Setting | Default | Purpose |
|---|---|---|
| `MODEL_API_KEY` | (empty) | Your Muse API key |
| `MUSE_MODEL` | `muse-wonder-1.0` | Model name |
| `MUSE_CHAT_EFFORT` | `low` | Reasoning depth for replies: `minimal`, `low`, `medium`, `high`, `xhigh`, `max` |
| `MUSE_FEEDBACK_EFFORT` | `medium` | Reasoning depth for coach feedback |
| `PORT` | `8000` | Local port |

### Troubleshooting

| Message | Meaning |
|---|---|
| No API key yet | `MODEL_API_KEY` in `.env` is empty |
| The Muse API rejected the key (401) | The key is wrong or revoked |
| Billing issue (402) | Your Muse API team must resolve billing at dev.meta.ai/billing. Billing is per team, so a new key from the same team gets the same error |
| Rate limit or quota (429) | Wait a moment and try again |

## Project structure

```text
.
├── public/index.html   the chat page
├── server.py           local server and Muse API proxy (standard library only)
├── scenarios.json      six scenarios and the coach rubric
├── .env.example        settings template (copy to .env; .env is git-ignored)
├── screenshot.png
└── README.md
```

## Responsible use

- All scenarios are fictional and for manager-development practice.
- Do not enter real employee, applicant, client or confidential company data.
- AI feedback is developmental, not an employment assessment.

## Credits

Created by Dr Alfred Ang. Powered by [Tertiary Infotech Academy Pte Ltd](https://www.tertiaryinfotech.com/).
