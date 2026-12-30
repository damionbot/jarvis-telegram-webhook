import os
import threading
from collections import OrderedDict
import requests
import urllib.parse
from flask import Flask, request, jsonify

app = Flask(__name__)

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
GITHUB_REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "").strip()
GITHUB_BRANCH = os.environ.get("GITHUB_BRANCH", "main")
LAUNCHER_GITHUB_TOKEN = os.environ.get("LAUNCHER_GITHUB_TOKEN", "").strip() or GITHUB_TOKEN
LAUNCHER_REPOSITORY = os.environ.get("LAUNCHER_REPOSITORY", "damionbot/jarvis-studio-launcher.").strip()
LAUNCHER_WORKFLOW = os.environ.get("LAUNCHER_WORKFLOW", "launch.yml").strip()
CLIPPER_WORKFLOW = os.environ.get("CLIPPER_WORKFLOW", "clipper.yml").strip()
FASHION_WORKFLOW = os.environ.get("FASHION_WORKFLOW", "fashion.yml").strip()
ALLOWED_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
PINTEREST_ACCESS_TOKEN = os.environ.get("PINTEREST_ACCESS_TOKEN", "").strip()
PINTEREST_API = "https://api.pinterest.com/v5"
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")
OWNER_CLAIM_CODE = os.environ.get("OWNER_CLAIM_CODE", "").strip()

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
WEBHOOK_URL = os.environ.get(
    "WEBHOOK_URL",
    "https://jarvis-telegram-webhook.onrender.com/webhook",
).strip()
GITHUB_API = "https://api.github.com"


def register_webhook():
    """Register the endpoint and log safe Telegram delivery diagnostics."""
    if not BOT_TOKEN:
        print("TELEGRAM_DIAGNOSTIC: TELEGRAM_BOT_TOKEN is missing", flush=True)
        return

    payload = {"url": WEBHOOK_URL}
    if WEBHOOK_SECRET:
        payload["secret_token"] = WEBHOOK_SECRET

    try:
        response = requests.post(f"{API}/setWebhook", json=payload, timeout=20)
        response.raise_for_status()
        result = response.json()
        print(
            "TELEGRAM_DIAGNOSTIC: setWebhook ok=%s description=%s endpoint=%s"
            % (result.get("ok"), result.get("description", ""), WEBHOOK_URL),
            flush=True,
        )

        info_response = requests.get(f"{API}/getWebhookInfo", timeout=20)
        info_response.raise_for_status()
        info_result = info_response.json()
        info = info_result.get("result") or {}
        print(
            "TELEGRAM_DIAGNOSTIC: getWebhookInfo ok=%s url=%s pending_update_count=%s "
            "last_error_date=%s last_error_message=%s"
            % (
                info_result.get("ok"),
                info.get("url", ""),
                info.get("pending_update_count", 0),
                info.get("last_error_date", ""),
                info.get("last_error_message", ""),
            ),
            flush=True,
        )
    except requests.RequestException as exc:
        # Never print request URLs or exception text: Telegram API URLs contain the bot token.
        print(
            "TELEGRAM_DIAGNOSTIC: Telegram API network/HTTP failure type=%s status=%s"
            % (type(exc).__name__, getattr(getattr(exc, "response", None), "status_code", None)),
            flush=True,
        )
    except Exception as exc:
        print(
            "TELEGRAM_DIAGNOSTIC: unexpected registration failure type=%s"
            % type(exc).__name__,
            flush=True,
        )


# Gunicorn imports this module when the Render service starts. Registration is
# safe to repeat and avoids requiring the bot token to be copied into a browser.
register_webhook()
user_states = {}

# Telegram may retry webhook deliveries when a sleeping host is waking up.
# Track completed/in-flight update IDs so retries never launch the same action twice.
processed_updates = OrderedDict()
in_flight_updates = set()
update_lock = threading.Lock()
MAX_REMEMBERED_UPDATES = 1000


def send_message(chat_id, text, keyboard=None):
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is missing from the hosting environment.")
    data = {"chat_id": chat_id, "text": text}
    if keyboard:
        data["reply_markup"] = keyboard
    response = requests.post(f"{API}/sendMessage", json=data, timeout=15)
    response.raise_for_status()
    result = response.json()
    if not result.get("ok"):
        raise RuntimeError("Telegram sendMessage failed: " + str(result.get("description", "unknown Telegram API error")))


def dispatch_story(mode, prompt="", video_format="short"):
    """Trigger story generation on the public launcher, which checks out private source."""
    if not LAUNCHER_GITHUB_TOKEN:
        raise RuntimeError("LAUNCHER_GITHUB_TOKEN (or GITHUB_TOKEN) is missing from the hosting environment.")
    if not LAUNCHER_REPOSITORY:
        raise RuntimeError("LAUNCHER_REPOSITORY is missing from the hosting environment.")
    url = (
        f"{GITHUB_API}/repos/{LAUNCHER_REPOSITORY}"
        f"/actions/workflows/{LAUNCHER_WORKFLOW}/dispatches"
    )
    headers = {
        "Authorization": f"Bearer {LAUNCHER_GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    payload = {
        "ref": "main",
        "inputs": {
            "mode": mode,
            "prompt": prompt[:4000],
            "count": "1",
            "visual_type": "video",
            "format": video_format,
        },
    }
    response = requests.post(url, headers=headers, json=payload, timeout=20)
    if response.status_code >= 400:
        detail = ""
        try:
            detail = response.json().get("message", "")
        except Exception:
            detail = response.text[:300]
        raise RuntimeError(
            f"Launcher dispatch failed (HTTP {response.status_code}): {detail or 'check token permissions and workflow name'}"
        )
    app.logger.info("Story workflow dispatched to %s/%s", LAUNCHER_REPOSITORY, LAUNCHER_WORKFLOW)




def check_pinterest_access(chat_id):
    """Read-only check of the owner's Pinterest account, boards, and first board's Pins."""
    if not PINTEREST_ACCESS_TOKEN:
        send_message(chat_id, "Pinterest isn't connected yet. Add PINTEREST_ACCESS_TOKEN to the Render service environment, then redeploy.")
        return

    headers = {
        "Authorization": f"Bearer {PINTEREST_ACCESS_TOKEN}",
        "Accept": "application/json",
    }
    try:
        account_response = requests.get(f"{PINTEREST_API}/user_account", headers=headers, timeout=20)
        if account_response.status_code >= 400:
            send_message(chat_id, f"Pinterest connection check failed at account access (HTTP {account_response.status_code}). Check token validity and granted scopes.")
            return
        account = account_response.json() or {}

        boards_response = requests.get(
            f"{PINTEREST_API}/boards",
            headers=headers,
            params={"page_size": 10},
            timeout=20,
        )
        if boards_response.status_code >= 400:
            send_message(chat_id, f"Pinterest account connected, but reading boards failed (HTTP {boards_response.status_code}).")
            return
        boards = (boards_response.json() or {}).get("items") or []

        pin_count = None
        if boards:
            board_id = boards[0].get("id")
            if board_id:
                pins_response = requests.get(
                    f"{PINTEREST_API}/boards/{urllib.parse.quote(str(board_id), safe='')}/pins",
                    headers=headers,
                    params={"page_size": 10},
                    timeout=20,
                )
                if pins_response.status_code < 400:
                    pin_count = len((pins_response.json() or {}).get("items") or [])
                else:
                    send_message(chat_id, f"Pinterest account and boards are readable, but reading Pins failed (HTTP {pins_response.status_code}).")

        username = account.get("username") or "your account"
        result = (
            "✅ Pinterest read-only connection is working.\\n\\n"
            f"Account: {username}\\n"
            f"Boards returned: {len(boards)}"
        )
        if pin_count is not None:
            result += f"\\nPins in first board (up to 10 checked): {pin_count}"
        elif not boards:
            result += "\\nNo boards were returned to test Pins."
        send_message(chat_id, result)
    except requests.RequestException:
        send_message(chat_id, "Pinterest connection test couldn't reach the API. Check Render's network/logs and try again.")
    except (ValueError, TypeError, KeyError):
        send_message(chat_id, "Pinterest returned an unexpected response. Check the token and API access.")


def command_name(text):
    """Return /command without an optional @botname suffix."""
    if not text.startswith("/"):
        return ""
    return text.split()[0].split("@")[0].lower()

def is_authorized_message(message):
    """Allow only the configured account in a one-to-one private chat."""
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    chat_id = str(chat.get("id", ""))
    sender_id = str(sender.get("id", ""))
    is_private = chat.get("type") == "private"
    chat_match = bool(ALLOWED_CHAT_ID) and chat_id == ALLOWED_CHAT_ID
    sender_match = bool(ALLOWED_CHAT_ID) and sender_id == ALLOWED_CHAT_ID

    app.logger.warning(
        "Telegram auth diagnostic: chat_type=%s configured_id_present=%s chat_match=%s sender_match=%s sender_present=%s",
        chat.get("type", "missing"), bool(ALLOWED_CHAT_ID), chat_match, sender_match, bool(sender_id),
    )
    # Require the configured owner ID to match BOTH the private chat and sender.
    # This prevents commands from groups or any other Telegram account.
    return is_private and bool(ALLOWED_CHAT_ID) and chat_match and sender_match

def dispatch_clipper(video_url, chat_id, telegram_file_id=""):
    """Trigger AI Clipper and pass the actual requesting private chat for completion alerts."""
    if not LAUNCHER_GITHUB_TOKEN or not LAUNCHER_REPOSITORY:
        raise RuntimeError("The JARVIS Launcher GitHub connection is not configured on the webhook host.")
    url = (
        f"{GITHUB_API}/repos/{LAUNCHER_REPOSITORY}"
        f"/actions/workflows/{CLIPPER_WORKFLOW}/dispatches"
    )
    headers = {
        "Authorization": f"Bearer {LAUNCHER_GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    payload = {"ref": "main", "inputs": {
        "video_url": video_url or "",
        "telegram_chat_id": str(chat_id),
        "telegram_file_id": telegram_file_id or "",
    }}
    response = requests.post(url, headers=headers, json=payload, timeout=20)
    if response.status_code >= 400:
        try:
            detail = response.json().get("message", "")
        except Exception:
            detail = response.text[:300]
        raise RuntimeError(
            f"AI Clipper launcher dispatch failed (HTTP {response.status_code}): "
            f"{detail or 'check launcher token permissions and clipper.yml'}"
        )
    app.logger.info("AI Clipper dispatched to %s/%s", LAUNCHER_REPOSITORY, CLIPPER_WORKFLOW)


def dispatch_fashion(chat_id):
    """Trigger the JARVIS Fashion workflow through the free public launcher."""
    if not LAUNCHER_GITHUB_TOKEN or not LAUNCHER_REPOSITORY:
        raise RuntimeError("The JARVIS Launcher GitHub connection is not configured on the webhook host.")
    url = f"{GITHUB_API}/repos/{LAUNCHER_REPOSITORY}/actions/workflows/{FASHION_WORKFLOW}/dispatches"
    headers = {
        "Authorization": f"Bearer {LAUNCHER_GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    payload = {"ref": "main", "inputs": {"telegram_chat_id": str(chat_id), "test_only": True}}
    response = requests.post(url, headers=headers, json=payload, timeout=20)
    if response.status_code >= 400:
        try:
            detail = response.json().get("message", "")
        except Exception:
            detail = response.text[:300]
        raise RuntimeError(
            f"Fashion workflow dispatch failed (HTTP {response.status_code}): "
            f"{detail or 'check launcher token permissions and fashion.yml'}"
        )
    app.logger.info("JARVIS Fashion dispatched to %s/%s", LAUNCHER_REPOSITORY, FASHION_WORKFLOW)


def start_fashion_request(chat_id):
    user_states.pop(chat_id, None)
    send_message(chat_id, "💗 JARVIS is preparing a TEST render of the 38-second, 12-round This-or-That Short. It will not publish to YouTube.")
    try:
        dispatch_fashion(chat_id)
        send_message(chat_id, "📨 Fashion request accepted by GitHub. I’m waiting for a runner to start; I’ll send a separate confirmation when generation actually begins.")
    except Exception as exc:
        send_message(chat_id, f"❌ I couldn't start the Fashion workflow: {exc}")


def start_clip_request(chat_id):
    user_states[chat_id] = {"state": "clip_url"}
    keyboard = {
        "keyboard": [[{"text": "❌ Cancel"}]],
        "resize_keyboard": True,
    }
    send_message(
        chat_id,
        "✂️ JARVIS AI Clipper\\n\\n"
        "Send a YouTube, Twitch, or Snaptube share link for a video you own or have permission to edit. "
        "JARVIS will find multiple highlights and combine them into one vertical Short (up to 120 seconds).",
        keyboard,
    )


def launch_clipper(chat_id, video_url):
    parsed = urllib.parse.urlparse(video_url)
    host = (parsed.hostname or "").lower()
    allowed = ("youtube.com", "youtu.be", "twitch.tv", "getsnap.link", "thedylink.com")
    if parsed.scheme != "https" or not any(host == d or host.endswith("." + d) for d in allowed):
        send_message(chat_id, "Please send a valid HTTPS YouTube, Twitch, or Snaptube share link.")
        return

    # Snaptube sometimes shares an AppsFlyer/TheDyLink wrapper. Resolve its
    # embedded Snaptube URL instead of handing the app-store deep link to yt-dlp.
    if host == "thedylink.com" or host.endswith(".thedylink.com"):
        params = urllib.parse.parse_qs(parsed.query)
        candidates = params.get("link", []) + params.get("afl", [])
        resolved = ""
        for candidate in candidates:
            nested = urllib.parse.urlparse(candidate)
            nested_host = (nested.hostname or "").lower()
            if nested.scheme == "https" and (nested_host == "getsnap.link" or nested_host.endswith(".getsnap.link")):
                resolved = candidate
                break
        if not resolved:
            send_message(chat_id, "I couldn't find a Snaptube share link inside that redirect. Please copy the Snaptube link again.")
            return
        video_url = resolved

    user_states.pop(chat_id, None)
    send_message(chat_id, "🎬 JARVIS is analysing the video and selecting multiple highlights...")
    try:
        dispatch_clipper(video_url, chat_id)
        send_message(chat_id, "✅ JARVIS AI Clipper has started. I'll message you when the Short is ready.")
    except Exception as exc:
        send_message(chat_id, f"❌ I couldn't start the clipping workflow: {exc}")


def show_story_options(chat_id):
    user_states[chat_id] = {"state": "story_options"}
    keyboard = {
        "keyboard": [
            [{"text": "🤖 AI Generated"}, {"text": "✍️ Custom Prompt"}],
            [{"text": "❌ Cancel"}],
        ],
        "resize_keyboard": True,
    }
    send_message(
        chat_id,
        "📖 Create New Story\n\nChoose how you want your story created:",
        keyboard,
    )


def show_format_options(chat_id, mode, prompt=""):
    """Keep story type/prompt, then ask for Short or Full Video."""
    user_states[chat_id] = {
        "state": "story_format",
        "mode": mode,
        "prompt": prompt,
    }
    keyboard = {
        "keyboard": [
            [{"text": "📱 Short — up to 2:30"}],
            [{"text": "🎬 Full Video — 8–10 minutes"}],
            [{"text": "❌ Cancel"}],
        ],
        "resize_keyboard": True,
    }
    send_message(
        chat_id,
        "🎞️ Choose your video format:\n\n"
        "📱 Short — up to 2 minutes 30 seconds\n"
        "🎬 Full Video — target 8–10 minutes",
        keyboard,
    )


def start_ai_story(chat_id):
    show_format_options(chat_id, "story", "")


def start_custom_story(chat_id):
    user_states[chat_id] = {"state": "custom_story"}
    keyboard = {
        "keyboard": [[{"text": "❌ Cancel"}]],
        "resize_keyboard": True,
    }
    send_message(chat_id, "✍️ Send the story prompt you want JARVIS to use.", keyboard)


def start_new_story(chat_id, idea=""):
    if idea:
        show_format_options(chat_id, "story", idea)
        return
    show_story_options(chat_id)


def launch_selected_story(chat_id, video_format):
    state = user_states.get(chat_id) or {}
    mode = state.get("mode", "story")
    prompt = state.get("prompt", "")
    user_states.pop(chat_id, None)

    label = "Short (up to 2:30)" if video_format == "short" else "Full Video (8–10 minutes)"
    send_message(chat_id, f"🎬 JARVIS is creating your {label}...")
    try:
        dispatch_story(mode, prompt, video_format)
        send_message(chat_id, f"✅ JARVIS has started your {label} story!")
    except Exception as exc:
        send_message(chat_id, f"❌ I couldn't start the story: {exc}")


def request_continuation(chat_id, details=""):
    if details:
        user_states.pop(chat_id, None)
        send_message(chat_id, "➡️ Sending your continuation request to JARVIS...")
        try:
            # Continuations keep the existing Shorts behaviour unless a separate
            # continuation-format selector is added later.
            dispatch_story("continue", details, "short")
            send_message(
                chat_id,
                "✅ JARVIS has started the next part.\n\n"
                "Include the previous part or a detailed recap in your message "
                "so the continuation can stay consistent.",
            )
        except Exception as exc:
            send_message(chat_id, f"❌ I couldn't start the next part: {exc}")
        return

    user_states[chat_id] = {"state": "continue_story"}
    send_message(
        chat_id,
        "➡️ Which story should I continue?\n\n"
        "Send the story title, the previous part (or a detailed recap), "
        "and what you'd like to happen next.\n\n"
        "JARVIS needs that context to continue the same story accurately.",
    )



def latest_workflow_status(repository, workflow, token, branch=None):
    """Return the newest manually dispatched run for one workflow."""
    if not repository or not token:
        return {"error": "GitHub status access is not configured."}
    url = f"{GITHUB_API}/repos/{repository}/actions/workflows/{workflow}/runs"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    params = {"event": "workflow_dispatch", "per_page": 1}
    if branch:
        params["branch"] = branch
    response = requests.get(url, headers=headers, params=params, timeout=20)
    if response.status_code >= 400:
        app.logger.warning("Workflow status lookup failed for %s/%s: HTTP %s", repository, workflow, response.status_code)
        return {"error": f"GitHub couldn't read {workflow} status (HTTP {response.status_code})."}
    runs = response.json().get("workflow_runs") or []
    return {"run": runs[0]} if runs else {"run": None}


def show_status(chat_id):
    """Show the latest story, clipper and fashion workflow states."""
    send_message(chat_id, "🔎 Checking JARVIS workflow status...")
    story = latest_workflow_status(LAUNCHER_REPOSITORY, LAUNCHER_WORKFLOW, LAUNCHER_GITHUB_TOKEN, "main")
    clipper = latest_workflow_status(LAUNCHER_REPOSITORY, CLIPPER_WORKFLOW, LAUNCHER_GITHUB_TOKEN, "main")
    fashion = latest_workflow_status(LAUNCHER_REPOSITORY, FASHION_WORKFLOW, LAUNCHER_GITHUB_TOKEN, "main")

    def describe(label, result):
        if result.get("error"):
            return f"{label}: ⚠️ {result['error']}"
        run_data = result.get("run")
        if not run_data:
            return f"{label}: No manual runs found yet."
        state = run_data.get("status", "unknown")
        conclusion = run_data.get("conclusion")
        if state == "completed":
            if conclusion == "success":
                icon, wording = "✅", "Completed successfully"
            elif conclusion == "cancelled":
                icon, wording = "⏹️", "Cancelled"
            else:
                icon, wording = "❌", f"Finished: {conclusion or 'unknown result'}"
        elif state == "in_progress":
            icon, wording = "⚙️", "Running"
        elif state == "queued":
            icon, wording = "⏳", "Queued"
        else:
            icon, wording = "🔄", state.replace("_", " ").title()
        link = run_data.get("html_url", "")
        suffix = f"\n{link}" if link else ""
        return f"{label}: {icon} {wording}{suffix}"

    send_message(chat_id, "📊 JARVIS STATUS\n\n" + describe("📖 Reddit Story", story) + "\n\n" + describe("✂️ AI Clipper", clipper) + "\n\n" + describe("💗 Fashion Shorts", fashion))


def handle_message(message):
    chat_id = str(message["chat"]["id"])
    text = message.get("text", "").strip()

    if not is_authorized_message(message):
        return

    cmd = command_name(text)

    if cmd in ("/start", "/help", "/create"):
        user_states.pop(chat_id, None)
        keyboard = {
            "keyboard": [
                [{"text": "💗 Fashion This or That"}],
                [{"text": "✂️ AI Clipper (legacy)"}, {"text": "📊 Status"}],
                [{"text": "📖 Reddit Stories (legacy)"}],
                [{"text": "❌ Cancel"}],
            ],
            "resize_keyboard": True,
        }
        send_message(
            chat_id,
            "JARVIS Fashion Shorts is ready.\n\n"
            "💗 /fashion — create a This-or-That outfit Short\n"
            "📌 /pinterest — test read-only Pinterest connection\\n"
            "✂️ /clip — legacy video clipper\n"
            "📊 /status — check workflow runs\n"
            "📖 /story and /part — legacy story tools\n"
            "❌ /cancel — cancel the current request",
            keyboard,
        )
        return

    if cmd == "/pinterest":
        check_pinterest_access(chat_id)
        return

    if cmd == "/fashion" or text == "💗 Fashion This or That":
        start_fashion_request(chat_id)
        return

    if cmd == "/status" or text == "📊 Status":
        show_status(chat_id)
        return

    if cmd == "/clip":
        # Accept /clip <URL> in one message so a Render restart cannot lose
        # the pending conversation state between the command and the link.
        argument = text.split(maxsplit=1)
        if len(argument) > 1:
            launch_clipper(chat_id, argument[1].strip())
        else:
            start_clip_request(chat_id)
        return

    if cmd == "/story":
        argument = text.split(maxsplit=1)
        start_new_story(chat_id, argument[1].strip() if len(argument) > 1 else "")
        return

    if text in ("✂️ AI Clipper", "✂️ AI Clipper (legacy)"):
        start_clip_request(chat_id)
        return

    if text == "📖 Reddit Stories (legacy)":
        show_story_options(chat_id)
        return

    if cmd == "/part":
        argument = text.split(maxsplit=1)
        request_continuation(chat_id, argument[1].strip() if len(argument) > 1 else "")
        return

    if cmd == "/cancel" or text == "❌ Cancel":
        user_states.pop(chat_id, None)
        send_message(chat_id, "❌ Request cancelled.")
        return

    if text in ("📖 New Reddit Story", "📖 Create New Story", "Create New Story"):
        show_story_options(chat_id)
        return

    if text in ("🤖 AI Generated", "AI Generated"):
        start_ai_story(chat_id)
        return

    if text in ("✍️ Custom Prompt", "Custom Prompt"):
        start_custom_story(chat_id)
        return

    if text in ("📱 Short — up to 2:30", "📱 Short - up to 2:30", "Short"):
        state = user_states.get(chat_id) or {}
        if state.get("state") == "story_format":
            launch_selected_story(chat_id, "short")
        else:
            send_message(chat_id, "Start a new story first with 📖 New Reddit Story.")
        return

    if text in ("🎬 Full Video — 8–10 minutes", "🎬 Full Video - 8–10 minutes", "Full Video"):
        state = user_states.get(chat_id) or {}
        if state.get("state") == "story_format":
            launch_selected_story(chat_id, "full")
        else:
            send_message(chat_id, "Start a new story first with 📖 New Reddit Story.")
        return

    if text == "➡️ Continue a Story":
        request_continuation(chat_id)
        return

    state_data = user_states.get(chat_id) or {}
    state = state_data.get("state")

    # Stateless fallback: if Render has restarted and cleared user_states,
    # a pasted supported video URL still starts the clipper instead of being
    # silently treated as an unrelated chat message.
    if not state and text.startswith("https://"):
        parsed_link = urllib.parse.urlparse(text)
        link_host = (parsed_link.hostname or "").lower()
        clip_domains = ("youtube.com", "youtu.be", "twitch.tv", "getsnap.link", "thedylink.com")
        if any(link_host == d or link_host.endswith("." + d) for d in clip_domains):
            launch_clipper(chat_id, text)
            return

    if state == "clip_url":
        if not text:
            send_message(chat_id, "Please send a YouTube, Twitch, or Snaptube share link, or tap ❌ Cancel.")
            return
        launch_clipper(chat_id, text)
        return

    if state == "story_options":
        send_message(chat_id, "Choose 🤖 AI Generated or ✍️ Custom Prompt, or tap ❌ Cancel.")
        return

    if state == "custom_story":
        if not text:
            send_message(chat_id, "Please send your story prompt, or tap ❌ Cancel.")
            return
        show_format_options(chat_id, "story", text)
        return

    if state == "story_format":
        send_message(chat_id, "Choose 📱 Short or 🎬 Full Video, or tap ❌ Cancel.")
        return

    if state == "continue_story":
        if not text:
            send_message(chat_id, "Please send the previous part or a recap and what should happen next.")
            return
        request_continuation(chat_id, text)
        return

    if text:
        send_message(chat_id, "Use /fashion for a new This-or-That fashion Short. Legacy tools: /clip, /story and /part. Type /help for commands.")


@app.get("/")
def home():
    return "JARVIS Fashion Shorts Telegram webhook is online!"


@app.get("/healthz")
def healthz():
    """A lightweight host health check that does not call Telegram or GitHub."""
    return jsonify({"ok": True, "service": "jarvis-telegram-webhook"})


@app.post("/webhook")
def webhook():
    if WEBHOOK_SECRET:
        supplied = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if supplied != WEBHOOK_SECRET:
            app.logger.warning("Rejected Telegram webhook request: invalid secret header")
            return "Unauthorized", 403

    update = request.get_json(silent=True) or {}
    update_id = update.get("update_id")

    # Telegram retries failed deliveries. A retry of a completed update is safe
    # to acknowledge; a concurrent retry should be retried after the first run.
    if update_id is not None:
        with update_lock:
            if update_id in processed_updates:
                return jsonify({"ok": True, "duplicate": True})
            if update_id in in_flight_updates:
                return jsonify({"ok": False, "description": "Update is still being processed"}), 503
            in_flight_updates.add(update_id)

    try:
        message = update.get("message")
        if message:
            app.logger.info("Received Telegram update (update_id=%s)", update_id)
            chat = message.get("chat") or {}
            incoming_text = (message.get("text") or "").strip()
            parts = incoming_text.split()
            claim_command = bool(parts) and parts[0].split("@")[0].lower() == "/claim"
            claim_code_match = len(parts) == 2 and bool(OWNER_CLAIM_CODE) and parts[1] == OWNER_CLAIM_CODE
            if claim_command:
                app.logger.warning(
                    "Owner claim diagnostic: private=%s code_configured=%s code_match=%s supplied_parts=%s",
                    chat.get("type") == "private", bool(OWNER_CLAIM_CODE), claim_code_match, len(parts),
                )
            if (
                OWNER_CLAIM_CODE
                and chat.get("type") == "private"
                and claim_command
                and claim_code_match
            ):
                claimed_chat_id = str(chat.get("id", ""))
                app.logger.warning("Owner claim accepted for private chat_id=%s", claimed_chat_id)
                send_message(
                    claimed_chat_id,
                    "✅ Owner claim verified. Your chat has been identified; the administrator can now lock JARVIS to this chat.",
                )
            elif not is_authorized_message(message):
                app.logger.warning("Ignored Telegram message from an unapproved sender or non-private chat")
            else:
                media = message.get("video") or message.get("document")
                media_mime = str((media or {}).get("mime_type") or "")
                is_video_upload = bool(message.get("video")) or (
                    bool(message.get("document")) and media_mime.startswith("video/")
                )
                if is_video_upload:
                    media = media or {}
                    file_id = str(media.get("file_id") or "")
                    file_size = int(media.get("file_size") or 0)
                    if not file_id:
                        send_message(str(chat.get("id")), "I couldn't read that video attachment. Please try sending it again.")
                    elif file_size > 20 * 1024 * 1024:
                        send_message(str(chat.get("id")), "That upload is over Telegram's 20 MB bot-download limit. Please send a supported video link instead.")
                    else:
                        send_message(str(chat.get("id")), "🎬 Video received! JARVIS is identifying the content and preparing your clips...")
                        dispatch_clipper("", str(chat.get("id")), file_id)
                        send_message(str(chat.get("id")), "✅ Your uploaded video has been sent to Clipper 2.")
                else:
                    handle_message(message)
    except Exception:
        if update_id is not None:
            with update_lock:
                in_flight_updates.discard(update_id)
        app.logger.exception("Telegram update handling failed")
        # A non-2xx response lets Telegram retry after transient startup/errors.
        return jsonify({"ok": False, "description": "JARVIS failed to process this Telegram update"}), 500

    if update_id is not None:
        with update_lock:
            in_flight_updates.discard(update_id)
            processed_updates[update_id] = True
            processed_updates.move_to_end(update_id)
            while len(processed_updates) > MAX_REMEMBERED_UPDATES:
                processed_updates.popitem(last=False)

    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
