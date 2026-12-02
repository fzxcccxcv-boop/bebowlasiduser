# ════════════════════════════════════════════════════════════════
#   SID PREMIUM HOSTER BOT + ULTIMATE USERBOT ENGINE (FINAL)
#   • Fixed ParseMode.HTML (Zero BadRequest Entity Crashes)
#   • Telegram Bot API 9.4 Colored Buttons (style) + Animated Icons
#   • Live /setbtnicon Command to Bind Animated Custom Emojis
#   • Per-User Dedicated API_ID & API_HASH (Flood-Free Isolation)
#   • sessions_registry.json & process_manager.json Auto-Sync
# ════════════════════════════════════════════════════════════════

import asyncio
import html
import json
import logging
import os
import random
import re
import shutil
import threading
import time
from collections import defaultdict, deque
from datetime import datetime
from io import BytesIO

try:
    from gtts import gTTS
    GTTS_AVAILABLE = True
except ImportError:
    GTTS_AVAILABLE = False

from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from telethon import TelegramClient, events, utils
from telethon.errors import (
    FloodWaitError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    SessionPasswordNeededError,
)
from telethon.sessions import StringSession
from telethon.tl.functions.channels import (
    EditPhotoRequest,
    EditTitleRequest,
    ToggleSlowModeRequest,
)
from telethon.tl.functions.messages import (
    CreateChatRequest,
    EditChatDefaultBannedRightsRequest,
    EditChatPhotoRequest,
    EditChatTitleRequest,
    UpdatePinnedMessageRequest,
)
from telethon.tl.types import (
    ChatAdminRights,
    ChatBannedRights,
    InputChatUploadedPhoto,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

START_TIME = time.time()

# ─── BOT & STORAGE CONFIGURATION ──────────────────────────────────────────────
BOT_TOKEN = os.getenv("BOT_TOKEN", "9115559521:AAFlnxjHNCtq1F4Ll518Qj3wUPa4KquHeRE")
OWNER_ID = int(os.getenv("OWNER_ID", "8963428089"))
DEFAULT_API_ID = int(os.getenv("TELEGRAM_API_ID", "31145351"))
DEFAULT_API_HASH = os.getenv("TELEGRAM_API_HASH", "c05d53f53042dac5bc26c5e6b6a403b0")
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "@iherholic")
MAX_ACCOUNTS_PER_USER = 5
MAX_USERBOTS = 50

DB_JSON_FILE = os.getenv("DB_JSON_FILE", "hosting_db.json")
SESSIONS_JSON_FILE = os.getenv("SESSIONS_JSON_FILE", "sessions_registry.json")
PROCESS_JSON_FILE = os.getenv("PROCESS_JSON_FILE", "process_manager.json")

ANIME_PFP_URLS = [
    "https://i.waifu.pics/m8~3~5_.jpg",
    "https://i.waifu.pics/Tj6~3kH.jpg",
    "https://i.waifu.pics/2k7~9Lm.jpg",
    "https://i.waifu.pics/q3R~8Np.jpg",
]

# Default Telegram Animated Custom Emoji IDs (Update live via /setbtnicon <key>)
DEFAULT_BTN_ICONS = {
    "host": "5368324170671202286",       # Rocket / Launch animation
    "commands": "5373030690546983952",   # Menu / Terminal animation
    "flow": "5427009714745517609",       # Wave / Flow animation
    "status": "5231200819986047254",     # Pulse / Chart animation
    "logout": "5465665476971471368",     # Warning / Trash animation
    "support": "5334544901428229844",    # Crown / Star animation
    "help": "5373001317042101552",       # Sparkle / Guide animation
    "accounts": "5373141891321699086",   # Users / Shield animation
    "json": "5431449001532594346",       # Folder / Data animation
    "broadcast": "5424972470023104089",  # Megaphone animation
    "settings": "5341715473882955310",   # Gear animation
    "restart": "5210952531676504517",    # Refresh animation
    "confirm": "5206607081334906820",    # Checkmark animation
    "cancel": "5210952531676504517",     # Cross animation
}

ASK_API_ID, ASK_API_HASH, ASK_PHONE, ASK_CODE, ASK_2FA = range(5)
pending_logins: dict = {}

DEFAULT_SLOT_STATE = {
    "bot_on": True,
    "flow_mode": False,
    "saved_texts": [],
    "spray_delay": 0.5,
    "delete_delay": 0.1,
    "auto_reply_on": False,
    "safe_users": [],
    "safe_usernames": {},
    "flow_delay": 0.3,
    "flow_count": 30,
    "fast_gc_trigger": None,
    "fast_gc_template": None,
    "boost_mode": False,
    "critical_mode": False,
}


# ════════════════════════════════════════════════════════════════════════════════
#   TELEGRAM BOT API 9.4 COLORED + ANIMATED INLINE BUTTON BUILDER
# ════════════════════════════════════════════════════════════════════════════════
def styled_btn(
    text: str,
    callback_data: str,
    style: str | None = None,
    icon_key: str | None = None,
    custom_emoji_id: str | None = None,
) -> InlineKeyboardButton:
    """
    Creates an InlineKeyboardButton with Telegram Bot API 9.4 native colors & animated logos:
      - style: 'primary' (Blue), 'success' (Green), 'danger' (Red), or None (Default)
      - icon_custom_emoji_id: Animated custom emoji rendered natively inside the button
    """
    extra: dict = {}
    if style in ("primary", "success", "danger"):
        extra["style"] = style

    emoji_id = custom_emoji_id
    if not emoji_id and icon_key:
        emoji_id = db.get_btn_icon(icon_key)
    if emoji_id and str(emoji_id).isdigit():
        extra["icon_custom_emoji_id"] = str(emoji_id)

    return InlineKeyboardButton(
        text=text,
        callback_data=callback_data,
        api_kwargs=extra if extra else None,
    )


def esc(val) -> str:
    return html.escape(str(val))


# ════════════════════════════════════════════════════════════════════════════════
#   DATABASE & JSON REGISTRY MANAGER
# ════════════════════════════════════════════════════════════════════════════════
class DBManager:
    def __init__(self, filename=DB_JSON_FILE):
        self.filename = filename
        self._lock = threading.RLock()
        self.data = {
            "users": {},
            "user_apis": {},
            "accounts": {},
            "slot_states": {},
            "blocked": [],
            "sudo": [],
            "bot_settings": {"is_on": True},
            "welcome_video": None,
            "anime_pfp_file_id": None,
            "btn_icons": dict(DEFAULT_BTN_ICONS),
        }
        self.load()

    @staticmethod
    def _atomic_write(filepath: str, payload: dict):
        try:
            tmp = f"{filepath}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            os.replace(tmp, filepath)
        except Exception as e:
            logger.warning(f"Failed to write {filepath}: {e}")

    def load(self):
        with self._lock:
            if os.path.exists(self.filename):
                try:
                    with open(self.filename, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                        if isinstance(loaded, dict):
                            self.data.update(loaded)
                            self.data.setdefault("user_apis", {})
                            self.data.setdefault("slot_states", {})
                            merged_icons = dict(DEFAULT_BTN_ICONS)
                            merged_icons.update(self.data.get("btn_icons") or {})
                            self.data["btn_icons"] = merged_icons
                except Exception as e:
                    logger.warning(f"Failed to load DB: {e}")
            self.sync_sessions_json()

    def save(self):
        with self._lock:
            self._atomic_write(self.filename, self.data)
            self.sync_sessions_json()

    def get_btn_icon(self, key: str) -> str | None:
        return self.data.get("btn_icons", {}).get(key)

    def set_btn_icon(self, key: str, custom_emoji_id: str | None):
        with self._lock:
            self.data.setdefault("btn_icons", dict(DEFAULT_BTN_ICONS))
            if custom_emoji_id:
                self.data["btn_icons"][key] = str(custom_emoji_id)
            else:
                self.data["btn_icons"].pop(key, None)
            self.save()

    def sync_sessions_json(self):
        with self._lock:
            registry_users = {}
            total_sessions = 0
            for uid_s, meta in self.data.get("users", {}).items():
                u_api = self.data.get("user_apis", {}).get(uid_s, {})
                raw_accts = self.data.get("accounts", {}).get(uid_s, {})
                acct_list = []
                for slot_s, acct in raw_accts.items():
                    total_sessions += 1
                    is_live = (uid_s, slot_s) in active_runtimes
                    acct_list.append({
                        "slot": int(slot_s),
                        "phone": acct.get("phone", ""),
                        "hosted": bool(acct.get("hosted", False)),
                        "hosted_at": acct.get("hosted_at"),
                        "api_id": acct.get("api_id") or u_api.get("api_id"),
                        "api_hash": acct.get("api_hash") or u_api.get("api_hash"),
                        "session_string": acct.get("session_string", ""),
                        "live_status": "RUNNING" if is_live else "STOPPED",
                        "slot_state": self.get_slot_state(uid_s, slot_s),
                    })
                registry_users[uid_s] = {
                    "user_id": int(uid_s) if uid_s.isdigit() else uid_s,
                    "first_name": meta.get("first_name", "User"),
                    "joined_at": meta.get("joined_at"),
                    "is_blocked": (int(uid_s) in self.data.get("blocked", [])) if uid_s.isdigit() else False,
                    "is_sudo": (int(uid_s) in self.data.get("sudo", [])) if uid_s.isdigit() else False,
                    "personal_api": u_api,
                    "hosted_accounts": acct_list,
                }

            payload = {
                "updated_at": datetime.now().isoformat(),
                "total_users": len(registry_users),
                "total_hosted_sessions": total_sessions,
                "active_running_sessions": len(active_runtimes),
                "users": registry_users,
            }
            self._atomic_write(SESSIONS_JSON_FILE, payload)

    def get_user_api(self, uid) -> dict | None:
        with self._lock:
            entry = self.data.get("user_apis", {}).get(str(uid))
            if entry and entry.get("api_id") and entry.get("api_hash"):
                return {"api_id": int(entry["api_id"]), "api_hash": str(entry["api_hash"])}
            return None

    def set_user_api(self, uid, api_id: int, api_hash: str):
        with self._lock:
            self.data.setdefault("user_apis", {})[str(uid)] = {
                "api_id": int(api_id),
                "api_hash": str(api_hash).strip(),
                "updated_at": int(time.time()),
            }
            self.save()

    def get_anime_pfp(self) -> str | None:
        return self.data.get("anime_pfp_file_id")

    def set_anime_pfp(self, file_id: str):
        with self._lock:
            self.data["anime_pfp_file_id"] = file_id
            self.save()

    def remove_anime_pfp(self):
        with self._lock:
            self.data["anime_pfp_file_id"] = None
            self.save()

    def get_slot_state(self, uid, slot) -> dict:
        with self._lock:
            uid_s, slot_s = str(uid), str(slot)
            raw = self.data.get("slot_states", {}).get(uid_s, {}).get(slot_s, {})
            merged = json.loads(json.dumps(DEFAULT_SLOT_STATE))
            if isinstance(raw, dict):
                merged.update(raw)
            return merged

    def set_slot_state(self, uid, slot, state_dict: dict):
        with self._lock:
            uid_s, slot_s = str(uid), str(slot)
            self.data.setdefault("slot_states", {}).setdefault(uid_s, {})[slot_s] = {
                "bot_on": bool(state_dict.get("bot_on", True)),
                "flow_mode": bool(state_dict.get("flow_mode", False)),
                "saved_texts": list(state_dict.get("saved_texts", [])),
                "spray_delay": float(state_dict.get("spray_delay", 0.5)),
                "delete_delay": float(state_dict.get("delete_delay", 0.1)),
                "auto_reply_on": bool(state_dict.get("auto_reply_on", False)),
                "safe_users": [int(x) for x in state_dict.get("safe_users", [])],
                "safe_usernames": {
                    str(k).lower(): int(v)
                    for k, v in dict(state_dict.get("safe_usernames", {})).items()
                },
                "flow_delay": float(state_dict.get("flow_delay", 0.3)),
                "flow_count": int(state_dict.get("flow_count", 30)),
                "fast_gc_trigger": state_dict.get("fast_gc_trigger"),
                "fast_gc_template": state_dict.get("fast_gc_template"),
                "boost_mode": bool(state_dict.get("boost_mode", False)),
                "critical_mode": bool(state_dict.get("critical_mode", False)),
            }
            self.save()

    def clear_slot_state(self, uid, slot):
        with self._lock:
            uid_s, slot_s = str(uid), str(slot)
            if uid_s in self.data.get("slot_states", {}) and slot_s in self.data["slot_states"][uid_s]:
                del self.data["slot_states"][uid_s][slot_s]
                self.save()

    def is_sudo(self, uid, owner_id):
        return uid == owner_id or uid in self.data.get("sudo", [])

    def is_blocked(self, uid):
        return uid in self.data.get("blocked", [])

    def user_exists(self, uid):
        return str(uid) in self.data.get("users", {})

    def save_user_meta(self, uid, meta):
        with self._lock:
            uid_s = str(uid)
            self.data["users"].setdefault(uid_s, {}).update(meta)
            self.save()

    def get_accounts(self, uid):
        return list(self.data["accounts"].get(str(uid), {}).values())

    def get_account(self, uid, slot):
        return self.data["accounts"].get(str(uid), {}).get(str(slot))

    def add_account(self, uid, acc_dict):
        with self._lock:
            uid_s = str(uid)
            self.data["accounts"].setdefault(uid_s, {})[str(acc_dict["slot"])] = acc_dict
            self.save()

    def remove_account(self, uid, slot):
        with self._lock:
            uid_s = str(uid)
            if uid_s in self.data["accounts"] and str(slot) in self.data["accounts"][uid_s]:
                del self.data["accounts"][uid_s][str(slot)]
                self.save()

    def get_welcome_video(self):
        return self.data.get("welcome_video")

    def set_welcome_video(self, data):
        with self._lock:
            self.data["welcome_video"] = data
            self.save()

    def remove_welcome_video(self):
        with self._lock:
            self.data["welcome_video"] = None
            self.save()

    def hosted_count(self):
        return sum(len(accs) for accs in self.data["accounts"].values())

    def get_all_users(self):
        return list(self.data["users"].keys())

    def user_count(self):
        return len(self.data["users"])

    def get_blocked(self):
        return list(self.data.get("blocked", []))

    def block_user(self, uid):
        with self._lock:
            if uid not in self.data["blocked"]:
                self.data["blocked"].append(uid)
                self.save()

    def unblock_user(self, uid):
        with self._lock:
            if uid in self.data["blocked"]:
                self.data["blocked"].remove(uid)
                self.save()

    def get_sudo_users(self):
        return list(self.data.get("sudo", []))

    def add_sudo(self, uid):
        with self._lock:
            if uid not in self.data["sudo"]:
                self.data["sudo"].append(uid)
                self.save()

    def remove_sudo(self, uid):
        with self._lock:
            if uid in self.data["sudo"]:
                self.data["sudo"].remove(uid)
                self.save()

    def is_bot_on(self):
        return self.data.get("bot_settings", {}).get("is_on", True)

    def set_bot_settings(self, settings):
        with self._lock:
            self.data.setdefault("bot_settings", {}).update(settings)
            self.save()


active_runtimes: dict[tuple[str, str], dict] = {}
_runtime_lock = threading.RLock()
db = DBManager()


# ════════════════════════════════════════════════════════════════════════════════
#   SAFE HTML ANIME CARD HELPERS (FIXES ENTITY PARSE CRASHES)
# ════════════════════════════════════════════════════════════════════════════════
def _pick_anime_pfp() -> str:
    custom = db.get_anime_pfp()
    return custom if custom else random.choice(ANIME_PFP_URLS)


def _strip_html(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text))


async def send_anime_card(bot, chat_id: int, html_text: str, reply_markup=None):
    """Sends an anime PFP header with ParseMode.HTML and guaranteed fallbacks."""
    photo_src = _pick_anime_pfp()
    try:
        if len(html_text) <= 1024:
            return await bot.send_photo(
                chat_id=chat_id,
                photo=photo_src,
                caption=html_text,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
        await bot.send_photo(chat_id=chat_id, photo=photo_src)
        return await bot.send_message(
            chat_id=chat_id,
            text=html_text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
        )
    except Exception as e:
        logger.warning(f"Anime card photo fallback to HTML text: {e}")
        try:
            return await bot.send_message(
                chat_id=chat_id,
                text=html_text,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
        except Exception as e2:
            logger.warning(f"HTML fallback to plain text: {e2}")
            return await bot.send_message(
                chat_id=chat_id,
                text=_strip_html(html_text),
                reply_markup=reply_markup,
            )


async def edit_anime_card(msg, html_text: str, reply_markup=None):
    """Edits an existing anime PFP card caption or text safely in HTML mode."""
    try:
        if getattr(msg, "photo", None) and len(html_text) <= 1024:
            return await msg.edit_caption(
                caption=html_text,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
        return await msg.edit_text(
            text=html_text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
        )
    except Exception:
        try:
            if getattr(msg, "photo", None):
                return await msg.edit_caption(caption=_strip_html(html_text), reply_markup=reply_markup)
            return await msg.edit_text(text=_strip_html(html_text), reply_markup=reply_markup)
        except Exception:
            return msg


# ════════════════════════════════════════════════════════════════════════════════
#   FLOOD-FREE RATE PACER
# ════════════════════════════════════════════════════════════════════════════════
class FloodSafePacer:
    def __init__(self, min_gap: float = 0.25):
        self.min_gap = min_gap
        self._last_sent: dict[int, float] = defaultdict(float)
        self._flood_until: float = 0.0
        self._lock = asyncio.Lock()
        self.total_calls: int = 0
        self.flood_events: int = 0

    async def wait_turn(self, chat_id: int, requested_delay: float = 0.0):
        async with self._lock:
            now = time.monotonic()
            if now < self._flood_until:
                await asyncio.sleep(self._flood_until - now)
                now = time.monotonic()

            effective_gap = max(self.min_gap, requested_delay)
            elapsed = now - self._last_sent[chat_id]
            if elapsed < effective_gap:
                await asyncio.sleep(effective_gap - elapsed)
            self._last_sent[chat_id] = time.monotonic()
            self.total_calls += 1

    async def safe_call(self, chat_id: int, coro_factory, delay: float = 0.0):
        await self.wait_turn(chat_id, delay)
        try:
            return await coro_factory()
        except FloodWaitError as e:
            self.flood_events += 1
            wait_for = float(e.seconds) + 1.0
            self._flood_until = max(self._flood_until, time.monotonic() + wait_for)
            logger.warning(f"FloodWaitError ({e.seconds}s) in chat {chat_id}; backing off {wait_for}s")
            await asyncio.sleep(wait_for)
            return await coro_factory()


# ════════════════════════════════════════════════════════════════════════════════
#   USERBOT ENGINE REGISTRATION (SID ULTIMATE COMPLETE LOGIC)
# ════════════════════════════════════════════════════════════════════════════════
def register_userbot_engine(client: TelegramClient, user_id: int, slot: int = 0, api_id: int = DEFAULT_API_ID):
    pacer = FloodSafePacer(min_gap=0.25)
    client._sid_pacer = pacer

    RAID_TEXTS = [
        "तेरे मां के दूदू के बीच मेरा lund fas gaya oops 🤪（ ͜.🍆 ͜.）",
        "𝐓ᴇʀʏ 𝐁ʜᴇ𝐍 𝐊ᴇ ( ͜. ㅅ ͜. )🥛 ʏᴜᴍᴍʏ ",
        "𓂃☁︎ 𓂃𝐒ɪᴅᴇ 𝐇ᴀᴛ 𝐆ᴜʟᴀᴍ 𝐓ᴇʀʏ 𝐌ᴀᴀ 𝐊ᴏ 𝐂ʜᴏᴅɴᴇ  मेरी रेलगाड़ी आ रही .-'🚂-'.ᯓᡣ𐭩______ 𓂃☁︎ 𓂃",
        "⋆⭒˚.⋆🔭 𝐒ʜᴜᴛ 𝐔ᴘ 𝐑ᴀɴᴅɪᴋᴇ 𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ɪ 𝐂ʜᴜᴅᴀɪ 𝐄ɴᴊᴏʏ 𝐊ʀ 𝐑ᴀʜᴀ 𝐓ᴇʟᴇ𝐒ᴄᴏᴘᴇ 𝐒ᴇ⋆⭒˚.⋆🔭",
        " ོ༘₊⁺🇮🇳 ₊⁺⋆.˚ 𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ᴇ 𝐒ᴀᴛʜ 𝐒𝐢𝐝 𝐁ᴀᴀᴘ 𝐀ᴜʀ 𝐈ɴᴅɪᴀ 𝐖ᴀʟᴇ 𝐁ʜɪ 𝐂ʜɪʟʟ 𝐊ᴀʀ 𝐑ʜᴇ ོ༘₊⁺🇮🇳 ₊⁺⋆.˚",
        " ོ༘₊⁺🇯🇵 ₊⁺⋆.˚ 𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ᴇ 𝐒ᴀᴛʜ 𝐒𝐢𝐝 𝐁ᴀᴀᴘ 𝐀ᴜʀ 𝐉ᴀᴘᴀɴ 𝐖ᴀʟᴇ 𝐁ʜɪ 𝐂ʜɪʟʟ 𝐊ᴀʀ 𝐑ʜᴇ ོ༘₊⁺🇯🇵 ₊⁺⋆.˚",
        " ₊⁺🇺🇸 ₊⁺⋆.˚ 𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ᴇ 𝐒ᴀᴛʜ 𝐒𝐢𝐝 𝐁ᴀᴀᴘ 𝐀ᴜʀ 𝐔𝐒𝐀 𝐖ᴀʟᴇ 𝐁ʜɪ 𝐂ʜɪʟʟ 𝐊ᴀʀ 𝐑ʜᴇ ོ༘₊⁺🇺🇸 ₊⁺⋆.˚",
        " ོ༘₊⁺🇬🇧 ₊⁺⋆.˚ 𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ᴇ 𝐒ᴀᴛʜ 𝐒𝐢𝐝 𝐁ᴀᴀᴘ 𝐀ᴜʀ 𝐔𝐊 𝐖ᴀʟᴇ 𝐁ʜɪ 𝐂ʜɪʟʟ 𝐊ᴀʀ 𝐑ʜᴇ ོ༘₊⁺🇬🇧 ₊⁺⋆.˚",
        " ོ༘₊⁺🇰🇷 ₊⁺⋆.˚𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ᴇ 𝐒ᴀᴛʜ 𝐒𝐢𝐝 𝐁ᴀᴀᴘ 𝐀ᴜʀ 𝐊ᴏʀᴇᴀ 𝐖ᴀʟᴇ 𝐁ʜɪ 𝐂ʜɪʟʟ 𝐊ᴀʀ 𝐑ʜᴇ ོ༘₊⁺🇰🇷 ₊⁺⋆.˚",
    ]
    GAALI_LIST = [
        "Abbe teri maa ki chut ko kutte se katva dunga randi k pille 😡😠😤",
        "teri behn ki chut mai set top box ghusa dunga mai madarchod 😳",
        "chutmarik teri tatti jesi shakl pe pad dunga bhen k lode chutiye madarchod kitna chutiya aadmi hai Tu😡",
        "jaya bachan bana kai chod dunga teri behn ko😋",
        "maa k lode tere jese randi k baccho ka abortion krva dena chiye 😤",
        "bhosdk teri maa k bhosde mai MDH CHANA MASALA daal k tere baap ko vo spicy bhosda khila dunga 🤢",
        "Tere dalle baap ka lund uth'ta hai nhi tbhi teri maa 150 k bhav se deti hai 😍",
        "madarchod k baache sudhar ja 😡😠😤",
        "teri ma Randi tera baap hizda kaali gaand kay Khade baal jhaatu Randi kay chodu",
        "TERA BAAP JOHNY SINS CIRCUS KAY BHOSDE JOKER KI CHIDAAS 14 LUND KI DHAAR TERI MUMMY KI CHUT MAI 200 INCH KA LUND",
        "maa k lode tere jese randi k baccho ko bachpan mai maar dena chiye",
        "madarchod chutmarke teri tatti jesi shakl pe pad dunga bhen k lode chutiye",
        "Bhenchod baap se panga matt le Warna maa chodh di Jayegi 🤬",
        "chut kay baal nipple ki dhaar teri gaand mai Road roller de dunga 🖕",
        "teri Gaand Mein Kutte Ka Lund 🖕",
        "Teri Jhaatein Kaat Kar Tere Mooh Par Laga Kar Unki French Beard Bana Doonga!",
        "GAND KII DHAAR BHOSDIKE FATEE HUE CONDOM KI NAAJAIS PAIDAISH",
        "chutiye behenchod lauda madarchod gaandu bhosadikey",
        "Gote Kitne Bhi Badey Ho, Lund Ke Niche Hi Rehtein Hai",
        "डालते ही झड़ गए सब, टिका न कोई भी फूल गले में मेरे हार के !\nदर्द उनको हुआ तो निकाल लिया मैंने, काँटा जो चुभा पैरों में सरकार के !",
        "हम उस बेवफा से क्या दिल लगा बैठे,\nखली फाट अपनी सुकून की माँ चुदा बैठे।",
    ]
    reply_texts = [
        "𝐊ʏᴀ 𝐑ᴇ 𝐑ᴀɴᴅɪᴋᴇ 𝐂ᴏᴏʟ 𝐁ᴀɴᴇɢᴀ 𝐓ᴜ 𝐂ʜᴀʟ 𝐀ʙ 𝐂ʜᴜᴅ 𝐀ᴘɴᴇ 𝐁ᴀᴀᴘ 𝐒𝐢𝐝 𝐒ᴇ - 🦢💘",
        "𝐊ɪ 𝐌ᴀᴀ 𝐌ᴀʀʀ 𝐆ᴀʏɪ 𝐘ᴀᴀʀ - 𝐉ᴀɪ 𝐒𝐢𝐝 ! 🌙",
        "acha beta 😂🔥👊🏻 ? coi na me toh HATER codunga 😹💔🔥😆👊🏻💥",
        "chudke bhaga kaise 😂💥🤣🤘🏻",
        "ne toh 𝐒𝐢𝐝 ka lun muh me lelia 😂🙏🏻😂🙏🏻",
        "try maa सूर्य☀ nikalte hi pel du 😹🔥💔",
        "mkl lun te vaj 😂✊🏻💦",
        "𝗧ᴍᴋ𝗕 pe 𝐒𝐢𝐝 ka hamla 😂⚔🔥💥",
        "𝐂ʟʟ 𝐇ᴀʀᴍᴢᴀᴅ𝐈 𝐊ᴇ लड़के 💛🤍🩵",
        "oi 𝐓ᴇʀɪ 𝐌‌ᴀᴀ गुलाम ₰🖤",
        "chl rndyce chud ke dikha 😂💥🤣🔥",
        "𝐊ɪ 𝐌ᴀᴀ 𝐌ᴀʀʀ 𝐆ᴀʏɪ naacho 💃🏻💃🏻🕺🏻🎶😂😆💞🔥 !",
        "tera baap bass 𝐒𝐢𝐝 hai 😂🎀",
        "try maa hagte hue paad mari -#😹🔥🥀",
        "𝐓ᴇʀɪ 𝐌ᴜᴍᴍʏ 𝐂ʜᴏᴅ 𝐃ɪ 𝐒𝐢𝐝 𝐍ᴇ 𝐁ᴡᴀʜᴀʜᴀʜᴀ ⚜",
    ]
    rr_texts = GAALI_LIST.copy()
    fun_texts = [
        "तेरे मां के दूदू के बीच मेरा lund fas gaya oops 🤪（ ͜.🍆 ͜.）",
        "𝐓ᴇʀʏ 𝐁ʜᴇ𝐍 𝐊ᴇ ( ͜. ㅅ ͜. )🥛 ʏᴜᴍᴍʏ ",
        "𓂃☁︎ 𓂃𝐒ɪᴅᴇ 𝐇ᴀᴛ 𝐆ᴜʟᴀᴍ 𝐓ᴇʀʏ 𝐌ᴀᴀ 𝐊ᴏ 𝐂ʜᴏᴅɴᴇ  मेरी रेलगाड़ी आ रही .-'🚂-'.ᯓᡣ𐭩______ 𓂃☁︎ 𓂃",
        "⋆⭒˚.⋆🔭 𝐒ʜᴜᴛ 𝐔ᴘ 𝐑ᴀɴᴅɪᴋᴇ 𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ɪ 𝐂ʜᴜᴅᴀɪ 𝐄ɴᴊᴏʏ 𝐊ʀ 𝐑ᴀʜᴀ 𝐓ᴇʟᴇ𝐒ᴄᴏᴘᴇ 𝐒ᴇ⋆⭒˚.⋆🔭",
    ]
    flag_texts = [
        " ོ༘₊⁺🇮🇳 ₊⁺⋆.˚ 𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ᴇ 𝐒ᴀᴛʜ 𝐒𝐢𝐝 𝐁ᴀᴀᴘ 𝐀ᴜʀ 𝐈ɴᴅɪᴀ 𝐖ᴀʟᴇ 𝐁ʜɪ 𝐂ʜɪʟʟ 𝐊ᴀʀ 𝐑ʜᴇ ོ༘₊⁺🇮🇳 ₊⁺⋆.˚",
        " ོ༘₊⁺🇯🇵 ₊⁺⋆.˚ 𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ᴇ 𝐒ᴀᴛʜ 𝐒𝐢𝐝 𝐁ᴀᴀᴘ 𝐀ᴜʀ 𝐉ᴀᴘᴀɴ 𝐖ᴀʟᴇ 𝐁ʜɪ 𝐂ʜɪʟʟ 𝐊ᴀʀ 𝐑ʜᴇ ོ༘₊⁺🇯🇵 ₊⁺⋆.˚",
        " ₊⁺🇺🇸 ₊⁺⋆.˚ 𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ᴇ 𝐒ᴀᴛʜ 𝐒𝐢𝐝 𝐁ᴀᴀᴘ 𝐀ᴜʀ 𝐔𝐒𝐀 𝐖ᴀʟᴇ 𝐁ʜɪ 𝐂ʜɪʟʟ 𝐊ᴀʀ 𝐑ʜᴇ ོ༘₊⁺🇺🇸 ₊⁺⋆.˚",
        " ོ༘₊⁺🇬🇧 ₊⁺⋆.˚ 𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ᴇ 𝐒ᴀᴛʜ 𝐒𝐢𝐝 𝐁ᴀᴀᴘ 𝐀ᴜʀ 𝐔𝐊 𝐖ᴀʟᴇ 𝐁ʜɪ 𝐂ʜɪʟʟ 𝐊ᴀʀ 𝐑ʜᴇ ོ༘₊⁺🇬🇧 ₊⁺⋆.˚",
        " ོ༘₊⁺🇰🇷 ₊⁺⋆.˚𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ᴇ 𝐒ᴀᴛʜ 𝐒𝐢𝐝 𝐁ᴀᴀᴘ 𝐀ᴜʀ 𝐊ᴏʀᴇᴀ 𝐖ᴀʟᴇ 𝐁ʜɪ 𝐂ʜɪʟʟ 𝐊ᴀʀ 𝐑ʜᴇ ོ༘₊⁺🇰🇷 ₊⁺⋆.˚",
        " ོ༘₊⁺🇩🇪 ₊⁺⋆.˚ 𝐓ᴇʀɪ 𝐌ᴀᴀ 𝐊ᴇ 𝐒ᴀᴛʜ 𝐒𝐢𝐝 𝐁ᴀᴀᴘ 𝐀ᴜʀ 𝐆ᴇʀᴍᴀɴʏ 𝐖ᴀʟᴇ 𝐁ʜɪ 𝐂ʜɪʟʟ 𝐊ᴀʀ 𝐑ʜᴇ ོ༘₊⁺🇩🇪 ₊⁺⋆.˚",
    ]
    heart_replies = [
        "𓂃˖˳·˖ ִֶָ ⋆❤️͙⋆ ִֶָ˖·˳˖𓂃 ִֶָ⁀➴༯ sꪶꪖꪜꫀ ִֶָ. ..𓂃 ࣪ ִֶָ🌈་༘࿐ 𝗟𝗡𝗗 𝗖𝗛𝗢𝗢𝗦 -/- ⋆˚❤️ ݁˖⭑.ᐟ",
        "𓂃˖˳·˖ ִֶָ ⋆🧡͙⋆ ִֶָ˖·˳˖𓂃 ִֶָ⁀➴༯ sꪶꪖꪜꫀ ִֶָ. ..𓂃 ࣪ ִֶָ🌈་༘࿐ 𝗟𝗡𝗗 𝗖𝗛𝗢𝗢𝗦 -/- ⋆˚🧡 ݁˖⭑.ᐟ",
        "𓂃˖˳·˖ ִֶָ ⋆💛͙⋆ ִֶָ˖·˳˖𓂃 ִֶָ⁀➴༯ sꪶꪖꪜꫀ ִֶָ. ..𓂃 ࣪ ִֶָ🌈་༘࿐ 𝗟𝗡𝗗 𝗖𝗛𝗢𝗢𝗦 -/- ⋆˚💛 ݁˖⭑.ᐟ",
        "𓂃˖˳·˖ ִֶָ ⋆💚͙⋆ ִֶָ˖·˳˖𓂃 ִֶָ⁀➴༯ sꪶꪖꪜꫀ ִֶָ. ..𓂃 ࣪ ִֶָ🌈་༘࿐ 𝗟𝗡𝗗 𝗖𝗛𝗢𝗢𝗦 -/- ⋆˚💚 ݁˖⭑.ᐟ",
        "𓂃˖˳·˖ ִֶָ ⋆💙͙⋆ ִֶָ˖·˳˖𓂃 ִֶָ⁀➴༯ sꪶꪖꪜꫀ ִֶָ. ..𓂃 ࣪ ִֶָ🌈་༘࿐ 𝗟𝗡𝗗 𝗖𝗛𝗢𝗢𝗦 -/- ⋆˚💙 ݁˖⭑.ᐟ",
    ]
    attack_list = [
        "⚔️ Teri aukat nahi mujhse ladhne ki randike 😂🔥",
        "💥 Chal bhaag yahan se chutiye warna maar khayega 🤣⚔️",
        "🗡️ Tera baap aaya hai sunta nahi kya 👑😈",
        "⚡ Mere saamne aake dikhao himmat hai toh 😎💪",
        "🔥 Attack mode on — teri khair nahi aaj 😡⚔️",
        "💀 Tujhe itna marunga ke teri maa bhi nahi pehchanegi 😂🔥",
        "⚔️ Randike chal 1v1 kar le dikhata hoon kaun baap hai 👊😤",
        "💥 Beta ye territory meri hai nikal yahan se 🏴‍☠️⚡",
        "🗡️ Aukaat hai toh saamne aa nahi toh chup baith 😈💀",
        "⚡ Tu keyboard warrior hai asli mard nahi 😂👊",
    ]
    roast_list = [
        "🔥 Teri zindagi ek bakwas webseries ki tarah hai — 1 season mein flop 😂📺",
        "🤣 Bhai teri personality ek sada hua pyaz jaisi hai — khole toh aansu aaye 🧅💀",
        "😹 Tu itna bura lagta hai ke teri photo dekh ke mosquito bhi bhaag jata hai 🦟😂",
        "🔥 Teri maa ne bhi socha hoga — yaar galti ho gayi 😹👶",
        "🤣 Tujhe dekh ke pata chalta hai — darr darr ke jeena kya hota hai 😂💀",
    ]

    all_texts = reply_texts + rr_texts + fun_texts + flag_texts + heart_replies + attack_list + roast_list
    COUNTRY_EMOJIS = ["🇮🇳", "🇺🇸", "🇬🇧", "🇨🇦", "🇦🇺", "🇩🇪", "🇫🇷", "🇯🇵", "🇰🇷", "🇨🇳", "🇷🇺", "🇧🇷", "🇮🇹", "🇪🇸", "🇵🇰", "🇧🇩", "🇳🇵", "🇱🇰", "🇦🇪", "🇸🇦"]
    RANDOM_EMOJIS = ["🔥", "⚡", "✨", "🌟", "⭐", "💫", "🌙", "☀️", "❤️", "🧡", "💛", "💚", "💙", "💜", "😀", "😃", "😄", "😁", "👍", "👎"]

    class LocalBotState:
        def __init__(self, saved_cfg: dict | None = None):
            cfg_data = saved_cfg or {}
            self.bot_on = bool(cfg_data.get("bot_on", True))
            self.flow_mode = bool(cfg_data.get("flow_mode", False))
            self.saved_texts = list(cfg_data.get("saved_texts", []))
            self.spray_delay = float(cfg_data.get("spray_delay", 0.5))
            self.delete_delay = float(cfg_data.get("delete_delay", 0.1))
            self.auto_reply_on = bool(cfg_data.get("auto_reply_on", False))
            self.safe_users = {int(x) for x in cfg_data.get("safe_users", [])}
            self.safe_usernames = {
                str(k).lower(): int(v) for k, v in dict(cfg_data.get("safe_usernames", {})).items()
            }
            self.flow_delay = float(cfg_data.get("flow_delay", 0.3))
            self.flow_count = int(cfg_data.get("flow_count", 30))
            self.fast_gc_trigger = cfg_data.get("fast_gc_trigger")
            self.fast_gc_template = cfg_data.get("fast_gc_template")
            self.boost_mode = bool(cfg_data.get("boost_mode", False))
            self.critical_mode = bool(cfg_data.get("critical_mode", False))

            self.warnings = {}
            self.active_tasks = {}
            self.auto_delete_chats = {}
            self.delete_target_users = defaultdict(set)
            self.delete_target_usernames = defaultdict(set)
            self.autoswipe_active = {}
            self.adv_spam_active = {}
            self.namechange_active = {}
            self.raid_active = {}
            self.blitz_active = {}
            self.react_active = {}
            self.locked_titles = {}
            self.swipe_targets = defaultdict(dict)
            self.msg_log = defaultdict(lambda: deque())
            self.offenses = defaultdict(int)
            self.locked_groups = set()
            self.locked_chat = set()
            self.locked_name_change = set()
            self.emergency_active = {}
            self.metrics = {"start": time.monotonic(), "msg": 0, "mutes": 0, "swipes": 0}
            self.namechange_delays = {}

            self.normal_cfg = dict(SPAM=5, WINDOW=6)
            self.boost_cfg = dict(SPAM=3, WINDOW=3)
            self.crit_cfg = dict(SPAM=2, WINDOW=2)
            if self.critical_mode:
                self.cfg = self.crit_cfg.copy()
            elif self.boost_mode:
                self.cfg = self.boost_cfg.copy()
            else:
                self.cfg = self.normal_cfg.copy()
            self.mute_table = (300, 900, 1800, 3600, 21600)

        def persist(self, uid: int, slot_num: int):
            db.set_slot_state(
                uid,
                slot_num,
                {
                    "bot_on": self.bot_on,
                    "flow_mode": self.flow_mode,
                    "saved_texts": self.saved_texts,
                    "spray_delay": self.spray_delay,
                    "delete_delay": self.delete_delay,
                    "auto_reply_on": self.auto_reply_on,
                    "safe_users": sorted(self.safe_users),
                    "safe_usernames": self.safe_usernames,
                    "flow_delay": self.flow_delay,
                    "flow_count": self.flow_count,
                    "fast_gc_trigger": self.fast_gc_trigger,
                    "fast_gc_template": self.fast_gc_template,
                    "boost_mode": self.boost_mode,
                    "critical_mode": self.critical_mode,
                },
            )

        def is_user_safe(self, uid, username=None):
            if uid in self.safe_users or uid == user_id:
                return True
            if username and username.lower() in self.safe_usernames:
                return True
            return False

        def should_delete_user(self, chat_id, uid, username=None):
            if chat_id not in self.delete_target_users:
                return False
            if uid in self.delete_target_users[chat_id]:
                return True
            if username and chat_id in self.delete_target_usernames:
                if username.lower() in self.delete_target_usernames[chat_id]:
                    return True
            return False

        def cancel_all_tasks(self):
            for _, task in list(self.active_tasks.items()):
                if not task.done():
                    task.cancel()
            self.active_tasks.clear()
            self.adv_spam_active.clear()
            self.namechange_active.clear()
            self.blitz_active.clear()
            self.emergency_active.clear()
            self.autoswipe_active.clear()
            self.raid_active.clear()

    state = LocalBotState(db.get_slot_state(user_id, slot))
    client._sid_state = state

    async def is_authorized(event):
        if event.out or event.sender_id == user_id:
            return True
        if not state.bot_on:
            return False
        sender_id = getattr(event, "sender_id", None)
        if not sender_id:
            return False
        username = None
        try:
            sender = await event.get_sender()
            if sender and hasattr(sender, "username"):
                username = sender.username
        except Exception:
            pass
        return state.is_user_safe(sender_id, username)

    def command(cmd):
        def decorator(func):
            @client.on(events.NewMessage(pattern=rf"^[/.]{cmd}(?:\s|$)"))
            async def handler(event):
                if not await is_authorized(event):
                    return
                try:
                    await func(event)
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds + 1)
                    await event.reply(f"⏳ FloodWait hit ({e.seconds}s). Paced automatically.")
                except Exception as e:
                    await event.reply(f"❌ Error: {e}")
            return handler
        return decorator

    def flow_command(cmd):
        def decorator(func):
            @client.on(events.NewMessage(pattern=rf"^[/.]{cmd}(?:\s|$)"))
            async def handler(event):
                if not await is_authorized(event):
                    return
                if not state.flow_mode:
                    return await event.reply("❌ Flow bot is OFF. Use `/switch` or `.switch` to enable.")
                try:
                    await func(event)
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds + 1)
                except Exception as e:
                    await event.reply(f"❌ Error: {e}")
            return handler
        return decorator

    async def get_target(event):
        if event.is_reply:
            reply_msg = await event.get_reply_message()
            if reply_msg and reply_msg.sender_id:
                try:
                    return await client.get_entity(reply_msg.sender_id)
                except Exception:
                    pass
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            await event.reply("⚠️ Reply to a user or pass `@username` / `user_id`.")
            return None
        target_str = args[1].strip().lstrip("@")
        try:
            return await client.get_entity(int(target_str) if target_str.isdigit() else target_str)
        except Exception as e:
            await event.reply(f"❌ Could not find user: {e}")
            return None

    async def get_target_from_str(event, target_str):
        cleaned = target_str.strip().lstrip("@")
        try:
            return await client.get_entity(int(cleaned) if cleaned.isdigit() else cleaned)
        except Exception as e:
            await event.reply(f"❌ Could not find user: {e}")
            return None

    async def get_user_from_arg(event):
        return await get_target(event)

    async def send_paced(chat_id, text, delay=0.0, reply_to=None):
        return await pacer.safe_call(
            chat_id,
            lambda: client.send_message(chat_id, text, reply_to=reply_to),
            delay=delay,
        )

    async def set_chat_title_paced(chat, chat_id, title, delay=0.0):
        is_channel = hasattr(chat, "megagroup") or hasattr(chat, "broadcast")
        return await pacer.safe_call(
            chat_id,
            lambda: (
                client(EditTitleRequest(channel=chat_id, title=title[:128]))
                if is_channel
                else client(EditChatTitleRequest(chat_id=chat_id, title=title[:128]))
            ),
            delay=delay,
        )

    async def smart_mute(chat_id, target_uid):
        if not target_uid or target_uid == user_id or state.is_user_safe(target_uid):
            return
        state.offenses[(chat_id, target_uid)] += 1
        state.metrics["mutes"] += 1
        duration = state.mute_table[min(state.offenses[(chat_id, target_uid)] - 1, 4)]
        try:
            await pacer.safe_call(
                chat_id,
                lambda: client.edit_permissions(
                    chat_id,
                    target_uid,
                    ChatBannedRights(until_date=int(time.time()) + duration, send_messages=True),
                ),
            )
        except Exception:
            pass

    @client.on(events.NewMessage(incoming=True))
    async def auto_delete_handler(event):
        if not state.bot_on or not state.auto_delete_chats.get(event.chat_id, False):
            return
        chat_id = event.chat_id
        if hasattr(event, "action") and event.action is not None:
            try:
                await asyncio.sleep(state.delete_delay)
                await event.delete()
            except Exception:
                pass
            return
        if not event.sender_id:
            return
        uid = event.sender_id
        username = getattr(getattr(event, "sender", None), "username", None)
        if chat_id in state.delete_target_users and state.delete_target_users[chat_id]:
            if state.should_delete_user(chat_id, uid, username):
                try:
                    await asyncio.sleep(state.delete_delay)
                    await event.delete()
                except Exception:
                    pass
            return
        if not state.is_user_safe(uid, username):
            try:
                await asyncio.sleep(state.delete_delay)
                await event.delete()
            except Exception:
                pass

    @client.on(events.NewMessage(incoming=True))
    async def global_react_handler(event):
        if not state.bot_on or not event.text:
            return
        if event.chat_id in state.react_active:
            try:
                emoji = random.choice(RANDOM_EMOJIS[:10])
                await pacer.safe_call(event.chat_id, lambda: event.react(emoji), delay=0.35)
            except Exception:
                pass

    @client.on(events.NewMessage(incoming=True))
    async def message_guard(event):
        if not state.bot_on:
            return
        if event.text and event.text.startswith((".", "/")):
            return
        state.metrics["msg"] += 1
        uid, cid = event.sender_id, event.chat_id
        if not uid or uid == user_id or state.is_user_safe(uid):
            return
        if state.critical_mode:
            await smart_mute(cid, uid)
            return
        now = time.monotonic()
        log = state.msg_log[(cid, uid)]
        log.append(now)
        while log and now - log[0] > state.cfg["WINDOW"]:
            log.popleft()
        if len(log) >= state.cfg["SPAM"]:
            await smart_mute(cid, uid)
            return
        if cid in state.swipe_targets and uid in state.swipe_targets[cid]:
            state.metrics["swipes"] += 1
            asyncio.create_task(send_paced(cid, state.swipe_targets[cid][uid], delay=0.3, reply_to=event.id))

    @client.on(events.NewMessage(incoming=True))
    async def chat_lock_handler(event):
        if not state.bot_on:
            return
        if event.chat_id in state.locked_chat and event.sender_id != user_id and not state.is_user_safe(event.sender_id):
            try:
                await event.delete()
            except Exception:
                pass

    @client.on(events.ChatAction)
    async def title_guard(event):
        if not state.bot_on:
            return
        actor_id = getattr(event, "user_id", None)
        if event.chat_id in state.locked_titles and actor_id != user_id:
            try:
                chat = await event.get_chat()
                await set_chat_title_paced(chat, event.chat_id, state.locked_titles[event.chat_id], delay=0.5)
                if actor_id:
                    await smart_mute(event.chat_id, actor_id)
            except Exception:
                pass

    @client.on(events.ChatAction)
    async def namechange_lock_handler(event):
        if not state.bot_on:
            return
        actor_id = getattr(event, "user_id", None)
        if event.chat_id in state.locked_name_change and actor_id != user_id:
            if event.chat_id in state.locked_titles:
                try:
                    chat = await event.get_chat()
                    await set_chat_title_paced(chat, event.chat_id, state.locked_titles[event.chat_id], delay=0.5)
                except Exception:
                    pass

    @client.on(events.NewMessage(incoming=True))
    async def adv_multireply_handler(event):
        if not state.bot_on or event.out:
            return
        chat_id = event.chat_id
        if chat_id not in state.autoswipe_active:
            return
        swipe_data = state.autoswipe_active[chat_id]
        if isinstance(swipe_data, str) and swipe_data.startswith("MULTI:"):
            parts = swipe_data.split(":", 2)
            if len(parts) == 3:
                try:
                    times = min(int(parts[1]), 15)
                    for _ in range(times):
                        await send_paced(chat_id, parts[2], delay=0.25, reply_to=event.id)
                except Exception:
                    pass
        elif isinstance(swipe_data, str) and not swipe_data.startswith(("MULTI:", "RAID:")):
            try:
                await send_paced(chat_id, swipe_data, delay=0.25, reply_to=event.id)
            except Exception:
                pass

    @client.on(events.NewMessage(incoming=True))
    async def global_raid_handler(event):
        if not state.bot_on or event.out:
            return
        chat_id = event.chat_id
        uid = event.sender_id
        if not uid:
            return
        if chat_id in state.raid_active and uid in state.raid_active[chat_id]:
            raid_data = state.raid_active[chat_id][uid]
            text = random.choice(raid_data["texts"])
            try:
                await send_paced(chat_id, text, delay=0.3, reply_to=event.id)
            except Exception:
                pass

    @command("alive")
    async def cmd_alive(event):
        up = int(time.time() - state.metrics["start"])
        h, r = divmod(up, 3600)
        m, s = divmod(r, 60)
        await event.reply(
            f"⚡ **SID USERBOT IS ALIVE**\n"
            f"• Owner ID: `{user_id}` | Slot: `#{slot + 1}`\n"
            f"• Dedicated API ID: `{api_id}` _(Flood-Free Isolation)_\n"
            f"• Uptime: `{h}h {m}m {s}s`\n"
            f"• Flow Mode: `{'ON' if state.flow_mode else 'OFF'}`\n"
            f"• Saved Texts: `{len(state.saved_texts)}` | Safe Users: `{len(state.safe_users)}`\n"
            f"• Flood Pacer: `ACTIVE (min {pacer.min_gap}s | calls {pacer.total_calls})`"
        )

    @command("ratelimit")
    async def cmd_ratelimit(event):
        now = time.monotonic()
        backoff_rem = max(0.0, pacer._flood_until - now)
        await event.reply(
            f"🛡️ **SID FLOOD PACER & API STATUS**\n"
            f"• Dedicated API ID: `{api_id}`\n"
            f"• Min Chat Gap: `{pacer.min_gap}s`\n"
            f"• Total Paced Calls: `{pacer.total_calls}`\n"
            f"• FloodWait Recoveries: `{pacer.flood_events}`\n"
            f"• Active Backoff: `{backoff_rem:.1f}s`"
        )

    @command("on")
    async def cmd_on(event):
        state.bot_on = True
        state.persist(user_id, slot)
        await event.reply("✅ SID is now **ON** (saved).")

    @command("off")
    async def cmd_off(event):
        state.bot_on = False
        state.persist(user_id, slot)
        await event.reply("🔴 SID is now **OFF** (saved).")

    @command("ping")
    async def cmd_ping(event):
        start = time.perf_counter()
        msg = await event.reply("🏓 Pinging...")
        end = time.perf_counter()
        await msg.edit(f"🏓 Pong! 🌀 Latency: `{(end - start) * 1000:.2f} ms`")

    @command("echo")
    async def cmd_echo(event):
        args = event.raw_text.split(maxsplit=1)
        await event.reply(args[1] if len(args) > 1 else "ℹ️ Usage: `.echo <text>`")

    @command("stats")
    async def cmd_stats(event):
        up = int(time.time() - state.metrics["start"])
        d, r = divmod(up, 86400)
        h, r = divmod(r, 3600)
        m, s = divmod(r, 60)
        await event.reply(
            f"📊 **SID Stats (Slot #{slot + 1})**\n"
            f"• Dedicated API ID: `{api_id}`\n"
            f"• Uptime: `{d}d {h}h {m}m {s}s`\n"
            f"• State: `{'ON' if state.bot_on else 'OFF'}`\n"
            f"• Flow Mode: `{'ON' if state.flow_mode else 'OFF'}`\n"
            f"• Saved Texts: `{len(state.saved_texts)}` | Safe Users: `{len(state.safe_users)}`\n"
            f"• Mutes: `{state.metrics['mutes']}` | Swipes: `{state.metrics['swipes']}`"
        )

    @command("info")
    async def cmd_info(event):
        chat = await event.get_chat()
        sender = await event.get_sender()
        await event.reply(
            f"ℹ️ **Chat Info**\n• ID: `{event.chat_id}`\n• Title: `{getattr(chat, 'title', 'N/A')}`\n\n"
            f"👤 **Sender**\n• ID: `{sender.id}`\n• Name: `{utils.get_display_name(sender)}`"
        )

    @command("restart")
    async def cmd_restart(event):
        state.persist(user_id, slot)
        await event.reply("🔄 State saved. Run `/restart` in the hoster bot to restart this slot.")

    @command("switch")
    async def cmd_switch(event):
        state.flow_mode = not state.flow_mode
        state.persist(user_id, slot)
        await event.reply(f"🔄 Flow mode is now **{'ON' if state.flow_mode else 'OFF'}** (saved).\nUse `.flowmenu` for flow commands.")

    @command("react")
    async def cmd_react(event):
        state.react_active[event.chat_id] = True
        msg = await event.respond("🔄 **INITIALIZING REACT ENGINE...**")
        await asyncio.sleep(0.2)
        await msg.edit("✅ **REACT MODE ON**\nReacting to incoming messages in this chat.")

    @command("sreact")
    async def cmd_sreact(event):
        if state.react_active.pop(event.chat_id, None) is not None:
            await event.respond("✅ **REACT MODE OFF**")
        else:
            await event.respond("ℹ️ React mode is not active here.")

    @command("attack")
    async def cmd_attack(event):
        user = await get_target(event)
        line = random.choice(attack_list)
        if user:
            mention = f"@{user.username}" if getattr(user, "username", None) else utils.get_display_name(user)
            await send_paced(event.chat_id, f"{mention} {line}")
        else:
            await send_paced(event.chat_id, line)

    @command("roast")
    async def cmd_roast(event):
        user = await get_target(event)
        line = random.choice(roast_list)
        if user:
            mention = f"@{user.username}" if getattr(user, "username", None) else utils.get_display_name(user)
            await send_paced(event.chat_id, f"{mention} {line}")
        else:
            await send_paced(event.chat_id, line)

    async def start_raid(event, text_list, raid_type):
        user = await get_target(event)
        if not user:
            return
        chat_id = event.chat_id
        state.raid_active.setdefault(chat_id, {})[user.id] = {"texts": text_list, "type": raid_type}
        if raid_type == "rr":
            await event.reply(f"rr started on {user.id}")
        else:
            await event.reply(f"✅ {raid_type.capitalize()} raid started on {utils.get_display_name(user)}.")

    async def stop_raid(event, raid_type):
        chat_id = event.chat_id
        stopped = False
        if chat_id in state.raid_active:
            to_remove = [uid for uid, data in state.raid_active[chat_id].items() if data["type"] == raid_type]
            for uid in to_remove:
                del state.raid_active[chat_id][uid]
                stopped = True
            if not state.raid_active[chat_id]:
                del state.raid_active[chat_id]
        await event.reply(f"✅ {raid_type.capitalize()} raid stopped." if stopped else f"ℹ️ No active {raid_type} raid in this chat.")

    @command("reply")
    async def cmd_reply(event):
        await start_raid(event, reply_texts, "reply")

    @command("sreply")
    async def cmd_sreply(event):
        await stop_raid(event, "reply")

    @command("rr")
    async def cmd_rr(event):
        await start_raid(event, rr_texts, "rr")

    @command("srr")
    async def cmd_srr(event):
        await stop_raid(event, "rr")

    @command("flag")
    async def cmd_flag(event):
        await start_raid(event, flag_texts, "flag")

    @command("sflag")
    async def cmd_sflag(event):
        await stop_raid(event, "flag")

    @command("hrr")
    async def cmd_hrr(event):
        await start_raid(event, heart_replies, "hrr")

    @command("shrr")
    async def cmd_shrr(event):
        await stop_raid(event, "hrr")

    @command("replygod")
    async def cmd_replygod(event):
        await start_raid(event, attack_list + roast_list, "replygod")

    @command("sgod")
    async def cmd_sgod(event):
        await stop_raid(event, "replygod")

    @command("replyraid")
    async def reply_raid_cmd(event):
        await start_raid(event, GAALI_LIST, "replyraid")

    @command("stopreplyraid")
    async def stop_reply_raid_cmd(event):
        await stop_raid(event, "replyraid")

    @command("superraid")
    async def cmd_superraid(event):
        user = await get_target(event)
        if not user:
            return
        all_texts_super = reply_texts + rr_texts + flag_texts + heart_replies + attack_list + roast_list
        state.raid_active.setdefault(event.chat_id, {})[user.id] = {"texts": all_texts_super, "type": "superraid"}
        await event.reply(f"💥 Super raid started on {utils.get_display_name(user)}.")

    @command("stopsuper")
    async def cmd_stopsuper(event):
        await stop_raid(event, "superraid")

    async def limited_raid_loop(chat_id, user, text, count):
        try:
            for _ in range(count):
                mention = f"@{user.username}" if getattr(user, "username", None) else user.first_name
                await send_paced(chat_id, f"{text} {mention}", delay=0.35)
        except asyncio.CancelledError:
            pass
        finally:
            state.active_tasks.pop("limited", None)

    @command("replysid")
    async def cmd_replysid(event):
        args = event.raw_text.split(maxsplit=3)
        if len(args) < 4:
            return await event.reply("⚠️ Usage: `.replysid @user <text> <count>`")
        try:
            count = max(1, min(int(args[3]), 200))
        except ValueError:
            return await event.reply("⚠️ Count must be a number.")
        user = await get_target_from_str(event, args[1])
        if not user:
            return
        if "limited" in state.active_tasks:
            state.active_tasks["limited"].cancel()
        state.active_tasks["limited"] = asyncio.create_task(limited_raid_loop(event.chat_id, user, args[2], count))
        await event.reply(f"✅ Limited raid started on {utils.get_display_name(user)} for {count} messages.")

    @command("sstop")
    async def cmd_sstop(event):
        task = state.active_tasks.pop("limited", None)
        if task:
            task.cancel()
            await event.reply("✅ Limited raid stopped.")
        else:
            await event.reply("ℹ️ No limited raid running.")

    @command("raid")
    async def cmd_raid(event):
        args = event.text.strip().split()
        if len(args) < 2:
            return await event.reply("**Usage:** `.raid <count>`")
        try:
            count = max(1, min(int(args[1]), 200))
        except ValueError:
            return await event.respond("❌ **Count must be a valid number!**")
        chat_id = event.chat_id
        if "sid_raid" in state.active_tasks:
            return await event.reply("⚠️ A SID raid is already running. Use `.stopraid` first.")

        async def sid_raid_loop():
            try:
                for _ in range(count):
                    if "sid_raid" not in state.active_tasks:
                        break
                    await send_paced(chat_id, random.choice(RAID_TEXTS), delay=0.3)
                if "sid_raid" in state.active_tasks:
                    await send_paced(chat_id, "✅ **SID RAID COMPLETED!**", delay=0.3)
            except asyncio.CancelledError:
                pass
            finally:
                state.active_tasks.pop("sid_raid", None)

        state.active_tasks["sid_raid"] = asyncio.create_task(sid_raid_loop())
        await event.respond(f"🔥 **SID RAID INITIATED: {count} MESSAGES (FLOOD-PACED)**")

    @command("stopraid")
    async def cmd_stopraid(event):
        task = state.active_tasks.pop("sid_raid", None)
        if task:
            task.cancel()
            await event.reply("🛑 **SID RAID STOPPED!**")
        else:
            await event.reply("ℹ️ No active SID raid.")

    async def spray_task(chat_id, text, count, delay):
        try:
            for _ in range(count):
                await send_paced(chat_id, text, delay=max(delay, 0.25))
        except asyncio.CancelledError:
            pass
        finally:
            state.active_tasks.pop("spray", None)

    async def rspray_task(chat_id, text_list, count, delay):
        try:
            for _ in range(count):
                await send_paced(chat_id, random.choice(text_list), delay=max(delay, 0.25))
        except asyncio.CancelledError:
            pass
        finally:
            state.active_tasks.pop("spray", None)

    async def multispray_task(chat_id, lines, delay):
        try:
            while "spray" in state.active_tasks:
                for line in lines:
                    if "spray" not in state.active_tasks:
                        break
                    await send_paced(chat_id, line, delay=max(delay, 0.25))
        except asyncio.CancelledError:
            pass
        finally:
            state.active_tasks.pop("spray", None)

    @command("spray")
    async def cmd_spray(event):
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            return await event.reply("⚠️ Usage: `.spray <text>`")
        if "spray" in state.active_tasks:
            return await event.reply("⚠️ A spray is already running.")
        state.active_tasks["spray"] = asyncio.create_task(spray_task(event.chat_id, args[1], 10, state.spray_delay))
        await event.reply(f"✅ Spray started for 10 messages (min gap {max(state.spray_delay, 0.25)}s).")

    @command("dspray")
    async def cmd_dspray(event):
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            return await event.reply("⚠️ Usage: `.dspray <text>`")
        try:
            async for msg in client.iter_messages(event.chat_id, limit=10):
                await msg.delete()
                await asyncio.sleep(0.15)
        except Exception:
            pass
        if "spray" in state.active_tasks:
            state.active_tasks["spray"].cancel()
        state.active_tasks["spray"] = asyncio.create_task(spray_task(event.chat_id, args[1], 10, state.spray_delay))
        await event.reply("✅ Deleted recent messages and started spray.")

    @command("tspray")
    async def cmd_tspray(event):
        args = event.raw_text.split(maxsplit=3)
        if len(args) < 4:
            return await event.reply("⚠️ Usage: `.tspray <count> <delay_sec> <text>`")
        try:
            count, delay, text = max(1, min(int(args[1]), 500)), max(float(args[2]), 0.25), args[3]
        except ValueError:
            return await event.reply("⚠️ Count/delay must be numbers.")
        if "spray" in state.active_tasks:
            state.active_tasks["spray"].cancel()
        state.active_tasks["spray"] = asyncio.create_task(spray_task(event.chat_id, text, count, delay))
        await event.reply(f"✅ Timed spray started: {count} messages at {delay}s gap.")

    @command("rspray")
    async def cmd_rspray(event):
        if "spray" in state.active_tasks:
            state.active_tasks["spray"].cancel()
        text_list = state.saved_texts if state.saved_texts else all_texts
        state.active_tasks["spray"] = asyncio.create_task(rspray_task(event.chat_id, text_list, 20, state.spray_delay))
        await event.reply("✅ Random spray started (20 msgs).")

    @command("multispray")
    async def cmd_multispray(event):
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            return await event.reply("⚠️ Usage: `.multispray <t1|t2|...>`")
        lines = [line.strip() for line in args[1].split("|") if line.strip()]
        if not lines:
            return await event.reply("⚠️ No valid lines.")
        if "spray" in state.active_tasks:
            state.active_tasks["spray"].cancel()
        state.active_tasks["spray"] = asyncio.create_task(multispray_task(event.chat_id, lines, state.spray_delay))
        await event.reply(f"✅ Multi-spray started with {len(lines)} lines.")

    @command("countspray")
    async def cmd_countspray(event):
        args = event.raw_text.split(maxsplit=2)
        if len(args) < 3:
            return await event.reply("⚠️ Usage: `.countspray <count> <text>`")
        try:
            count, text = max(1, min(int(args[1]), 500)), args[2]
        except ValueError:
            return await event.reply("⚠️ Count must be a number.")
        if "spray" in state.active_tasks:
            state.active_tasks["spray"].cancel()
        state.active_tasks["spray"] = asyncio.create_task(spray_task(event.chat_id, text, count, state.spray_delay))
        await event.reply(f"✅ Count spray started: {count} messages.")

    @command("spraydelay")
    async def cmd_spraydelay(event):
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            return await event.reply(f"ℹ️ Current spray delay: {state.spray_delay}s")
        try:
            val = float(args[1])
            if val < 0.25:
                return await event.reply("⚠️ Min flood-safe delay is 0.25s")
            state.spray_delay = val
            state.persist(user_id, slot)
            await event.reply(f"✅ Spray delay set to {state.spray_delay}s (saved)")
        except ValueError:
            await event.reply("⚠️ Invalid number.")

    @command("stopspray")
    async def cmd_stopspray(event):
        task = state.active_tasks.pop("spray", None)
        if task:
            task.cancel()
            await event.reply("✅ Spray stopped.")
        else:
            await event.reply("ℹ️ No active spray.")

    @command("advspam")
    async def advspam_cmd(event):
        args = event.text.strip().split(None, 2)
        if len(args) < 3:
            return await event.respond("**Usage:** `.advspam <mode> <text>`\n**Modes:** fast, medium, slow, burst, random, tsunami, nightmare")
        mode, text = args[1].lower(), args[2]
        chat_id = event.chat_id
        if mode not in ["fast", "medium", "slow", "burst", "random", "tsunami", "nightmare"]:
            return await event.respond("❌ **Invalid mode!**")

        task_key = f"advspam_{chat_id}"
        if task_key in state.active_tasks:
            state.active_tasks[task_key].cancel()

        state.adv_spam_active[chat_id] = f"{mode}:{text}"
        await event.respond(f"📢 **SPAM ON:** `{mode.upper()}` (Flood-Safe Paced)")

        async def spam_task():
            try:
                while chat_id in state.adv_spam_active:
                    spam_data = state.adv_spam_active.get(chat_id, "")
                    if ":" not in spam_data:
                        break
                    current_mode, spam_text = spam_data.split(":", 1)
                    if current_mode == "fast":
                        await send_paced(chat_id, spam_text, delay=0.3)
                    elif current_mode == "medium":
                        await send_paced(chat_id, spam_text, delay=0.75)
                    elif current_mode == "slow":
                        await send_paced(chat_id, spam_text, delay=2.0)
                    elif current_mode == "burst":
                        for _ in range(5):
                            if chat_id not in state.adv_spam_active:
                                break
                            await send_paced(chat_id, spam_text, delay=0.3)
                        await asyncio.sleep(3.5)
                    elif current_mode == "random":
                        await send_paced(chat_id, spam_text, delay=random.uniform(0.35, 2.5))
                    elif current_mode == "tsunami":
                        for _ in range(12):
                            if chat_id not in state.adv_spam_active:
                                break
                            await send_paced(chat_id, spam_text, delay=0.3)
                        await asyncio.sleep(6.0)
                    elif current_mode == "nightmare":
                        for _ in range(4):
                            if chat_id not in state.adv_spam_active:
                                break
                            await send_paced(chat_id, spam_text, delay=0.3)
                        await asyncio.sleep(1.5)
            except asyncio.CancelledError:
                pass
            finally:
                state.adv_spam_active.pop(chat_id, None)
                state.active_tasks.pop(task_key, None)

        state.active_tasks[task_key] = asyncio.create_task(spam_task())

    @command("stopadvspam")
    async def stopadvspam_cmd(event):
        chat_id = event.chat_id
        state.adv_spam_active.pop(chat_id, None)
        task = state.active_tasks.pop(f"advspam_{chat_id}", None)
        if task:
            task.cancel()
        await event.respond("✅ **ADV SPAM OFF**")

    @command("spam")
    async def spam_alias(event):
        await advspam_cmd(event)

    @command("addtext")
    async def cmd_addtext(event):
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            return await event.reply("⚠️ Usage: `.addtext <text>`")
        state.saved_texts.append(args[1])
        state.persist(user_id, slot)
        await event.reply(f"✅ Text added and saved. Total: {len(state.saved_texts)}")

    @command("listtexts")
    async def cmd_listtexts(event):
        if not state.saved_texts:
            return await event.reply("ℹ️ No saved texts.")
        text_list = "\n".join(
            [f"{i+1}. {t[:50]}..." if len(t) > 50 else f"{i+1}. {t}" for i, t in enumerate(state.saved_texts)]
        )
        await event.reply(f"📝 **Saved Texts ({len(state.saved_texts)})**\n{text_list}")

    @command("edittext")
    async def cmd_edittext(event):
        args = event.raw_text.split(maxsplit=2)
        if len(args) < 3:
            return await event.reply("⚠️ Usage: `.edittext <index> <new_text>`")
        try:
            idx = int(args[1]) - 1
            if idx < 0 or idx >= len(state.saved_texts):
                return await event.reply("⚠️ Invalid index.")
            state.saved_texts[idx] = args[2]
            state.persist(user_id, slot)
            await event.reply(f"✅ Text {idx+1} updated and saved.")
        except ValueError:
            await event.reply("⚠️ Index must be a number.")

    @command("deltext")
    async def cmd_deltext(event):
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            return await event.reply("⚠️ Usage: `.deltext <index>`")
        try:
            idx = int(args[1]) - 1
            if idx < 0 or idx >= len(state.saved_texts):
                return await event.reply("⚠️ Invalid index.")
            removed = state.saved_texts.pop(idx)
            state.persist(user_id, slot)
            await event.reply(f"✅ Removed & saved: `{removed[:30]}...`")
        except ValueError:
            await event.reply("⚠️ Index must be a number.")

    @command("cleartext")
    async def cmd_cleartext(event):
        state.saved_texts.clear()
        state.persist(user_id, slot)
        await event.reply("✅ All saved texts cleared from slot storage.")

    @command("fastgc")
    async def cmd_fastgc(event):
        raw = event.raw_text.strip()
        if raw.lower().endswith("stop"):
            state.fast_gc_trigger, state.fast_gc_template = None, None
            state.persist(user_id, slot)
            return await event.reply("✅ Fast GC stopped (saved).")
        args = raw.split(maxsplit=3)
        if len(args) < 4 or args[1].lower() != "set":
            return await event.reply("⚠️ Usage: `.fastgc set <emoji> <template>` or `.fastgc stop`")
        state.fast_gc_trigger, state.fast_gc_template = args[2], args[3]
        state.persist(user_id, slot)
        await event.reply(f"✅ Fast GC saved: trigger '{state.fast_gc_trigger}' → template '{state.fast_gc_template}'")

    @command("mute")
    async def cmd_mute(event):
        user = await get_user_from_arg(event)
        if not user:
            return
        if event.is_group:
            try:
                await client.edit_permissions(
                    event.chat_id,
                    user,
                    ChatBannedRights(
                        until_date=None, send_messages=True, send_media=True,
                        send_stickers=True, send_gifs=True, send_games=True,
                        send_inline=True, send_polls=True
                    ),
                )
                await event.reply(f"🔇 Muted {utils.get_display_name(user)}.")
            except Exception as e:
                await event.reply(f"❌ Failed: {e}")
        else:
            state.delete_target_users[event.chat_id].add(user.id)
            state.auto_delete_chats[event.chat_id] = True
            await event.reply(f"🔇 Muted {utils.get_display_name(user)} in DM (Auto-deleting messages).")

    @command("unmute")
    async def cmd_unmute(event):
        user = await get_user_from_arg(event)
        if not user:
            return
        if event.is_group:
            try:
                await client.edit_permissions(
                    event.chat_id,
                    user,
                    ChatBannedRights(
                        until_date=None, send_messages=False, send_media=False,
                        send_stickers=False, send_gifs=False, send_games=False,
                        send_inline=False, send_polls=False
                    ),
                )
                await event.reply(f"🔊 Unmuted {utils.get_display_name(user)}.")
            except Exception as e:
                await event.reply(f"❌ Failed: {e}")
        else:
            if event.chat_id in state.delete_target_users:
                state.delete_target_users[event.chat_id].discard(user.id)
            await event.reply(f"🔊 Unmuted {utils.get_display_name(user)} in DM.")

    @command("demote")
    async def cmd_demote(event):
        if not event.is_group:
            return await event.reply("⚠️ Groups only.")
        user = await get_user_from_arg(event)
        if not user:
            return
        try:
            await client.edit_admin(
                event.chat_id,
                user,
                ChatAdminRights(
                    post_messages=False, add_admins=False, invite_users=False,
                    change_info=False, ban_users=False, pin_messages=False,
                    manage_call=False, anonymous=False, manage_chat=False,
                    delete_messages=False, restrict_users=False
                ),
            )
            await event.reply(f"⬇️ Demoted {utils.get_display_name(user)}.")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")

    @command("promote")
    async def cmd_promote(event):
        if not event.is_group:
            return await event.reply("⚠️ Groups only.")
        user = await get_user_from_arg(event)
        if not user:
            return
        try:
            await client.edit_admin(
                event.chat_id,
                user,
                ChatAdminRights(
                    post_messages=True, add_admins=False, invite_users=True,
                    change_info=True, ban_users=True, pin_messages=True,
                    manage_call=True, anonymous=False, manage_chat=True,
                    delete_messages=True, restrict_users=True
                ),
            )
            await event.reply(f"⬆️ Promoted {utils.get_display_name(user)}.")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")

    @command("kick")
    async def cmd_kick(event):
        if not event.is_group:
            return await event.reply("⚠️ Groups only.")
        user = await get_user_from_arg(event)
        if not user:
            return
        try:
            await client.kick_participant(event.chat_id, user)
            await event.reply(f"👢 Kicked {utils.get_display_name(user)}.")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")

    @command("ban")
    async def cmd_ban(event):
        if not event.is_group:
            return await event.reply("⚠️ Groups only.")
        user = await get_user_from_arg(event)
        if not user:
            return
        try:
            await client.edit_permissions(
                event.chat_id,
                user,
                ChatBannedRights(
                    until_date=None, view_messages=True, send_messages=True,
                    send_media=True, send_stickers=True, send_gifs=True,
                    send_games=True, send_inline=True, send_polls=True,
                    change_info=True, invite_users=True, pin_messages=True
                ),
            )
            await event.reply(f"🚫 Banned {utils.get_display_name(user)}.")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")

    @command("pin")
    async def cmd_pin(event):
        if not event.is_reply:
            return await event.reply("⚠️ Reply to a message with `.pin`.")
        reply_msg = await event.get_reply_message()
        silent = "loud" not in event.raw_text.lower()
        try:
            await client(UpdatePinnedMessageRequest(peer=event.chat_id, id=reply_msg.id, silent=silent))
            await event.reply("📌 Pinned message.")
        except Exception as e:
            await event.reply(f"❌ Pin failed: {e}")

    @command("unpin")
    async def cmd_unpin(event):
        msg_id = None
        if event.is_reply:
            r = await event.get_reply_message()
            msg_id = r.id
        try:
            await client(UpdatePinnedMessageRequest(peer=event.chat_id, id=msg_id, unpin=True))
            await event.reply("📍 Unpinned message.")
        except Exception as e:
            await event.reply(f"❌ Unpin failed: {e}")

    @command("purge")
    async def cmd_purge(event):
        args = event.raw_text.split(maxsplit=1)
        limit = 20
        if len(args) > 1:
            try:
                limit = max(1, min(int(args[1]), 100))
            except ValueError:
                return await event.reply("⚠️ Usage: `.purge <count>`")
        try:
            ids = [m.id async for m in client.iter_messages(event.chat_id, limit=limit + 1)]
            await client.delete_messages(event.chat_id, ids)
            status = await client.send_message(event.chat_id, f"🧹 Purged `{len(ids)}` messages.")
            await asyncio.sleep(2)
            await status.delete()
        except Exception as e:
            await event.reply(f"❌ Purge failed: {e}")

    @command("menu")
    async def cmd_menu(event):
        menu = """
✦⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆✦
   ★彡  𝐒𝐈𝐃 𝐔𝐋𝐓𝐈𝐌𝐀𝐓𝐄 𝐌𝐄𝐍𝐔  彡★
✦⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆✦

  ★ `.alive`     ✦ Check bot, API ID & flood pacer
  ★ `.ratelimit` ✦ Inspect per-chat pacing & backoff
  ★ `.menu`      ✦ This Menu
  ★ `.flowmenu`  ✦ Flow Bot Menu
  ★ `.advmenu`   ✦ Advanced Security Menu
  ★ `.about`     ✦ About SID
  ★ `.banner`    ✦ Show ASCII Art

✧･ﾟ: *✧･ﾟ:* ⚔️ 𝐑𝐀𝐈𝐃 & 𝐀𝐓𝐓𝐀𝐂𝐊 *:･ﾟ✧*:･ﾟ✧
  ✦ `.attack @user` | `.roast @user`
  ✦ `.reply @user` | `.sreply` | `.rr @user` | `.srr`
  ✦ `.flag @user`  | `.sflag`  | `.hrr @user` | `.shrr`
  ✦ `.replygod @user` | `.sgod` | `.superraid @user` | `.stopsuper`
  ✦ `.replysid @user <text> <count>` | `.sstop`
  ✦ `.raid <count>` | `.stopraid`

✧･ﾟ: *✧･ﾟ:* 💣 𝐒𝐏𝐀𝐌 & 𝐒𝐏𝐑𝐀𝐘 *:･ﾟ✧*:･ﾟ✧
  ✦ `.spam <mode> <text>` | `.spray <text>` | `.dspray <text>`
  ✦ `.tspray <n> <del> <t>` | `.rspray` | `.multispray <t1|t2...>`
  ✦ `.countspray <n> <text>` | `.spraydelay <sec>` | `.stopspray`

✧･ﾟ: *✧･ﾟ:* 📝 𝐓𝐄𝐗𝐓 & 𝐆𝐂 *:･ﾟ✧*:･ﾟ✧
  ✦ `.addtext`, `.listtexts`, `.edittext`, `.deltext`, `.cleartext`
  ✦ `.fastgc set <emoji> <template>` | `.fastgc stop`

✧･ﾟ: *✧･ﾟ:* 👑 𝐀𝐃𝐌𝐈𝐍 & 𝐔𝐓𝐈𝐋𝐈𝐓𝐈𝐄𝐒 *:･ﾟ✧*:･ﾟ✧
  ✦ `.mute`, `.unmute`, `.promote`, `.demote`, `.kick`, `.ban`
  ✦ `.pin`, `.unpin`, `.purge <n>`, `.slowmode <sec>`
  ✦ `.setgrouptitle <title>`, `.setgrouppic`, `.adminlist`, `.banlist`
  ✦ `.react`, `.sreact`, `.id @user`, `.tagall`, `.warn @user`
  ✦ `.kickme`, `.join <link>`, `.setpfp`, `.setname`, `.setbio`
  ✦ `.autoreply on/off`, `.motivate`, `.truth`, `.dare`, `.shayari`, `.joke`, `.quote`

✦⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆✦
   ★彡  𝐒𝐈𝐃 — 𝐀𝐥𝐥 𝐑𝐢𝐠𝐡𝐭𝐬 𝐑𝐞𝐬𝐞𝐫𝐯𝐞𝐝  彡★
✦⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆✦
        """
        await event.reply(menu)

    @command("advmenu")
    async def cmd_advmenu(event):
        menu = """
✦⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆✦
   ★彡  𝐒𝐈𝐃 𝐀𝐃𝐕𝐀𝐍𝐂𝐄𝐃 𝐒𝐄𝐂𝐔𝐑𝐈𝐓𝐘  彡★
✦⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆✦
  ★ `.sabchup` / `.speakall` | `.chup` / `.bol` | `.safe @user` / `.unsafe @user`
  ★ `.advspam <mode> <text>` | `.stopadvspam`
  ★ `.replyraid @user` | `.stopreplyraid`
  ★ `.autoswipe <text>` | `.stopautoswipe`
  ★ `.advmultireply <n> <text>` | `.stopadvmultireply`
  ★ `.namechange [mode] [ms]` | `.namedelay <ms>` | `.stopnamechange`
  ★ `.blitz` | `.stopblitz`
  ★ `.lockname` | `.lockgroup` | `.unlockgroup` | `.lockchat` | `.unlockchat`
  ★ `.locknamechange` | `.unlocknamechange`
  ★ `.boost on/off` | `.assist on/off` | `.perf`
  ★ `.terminate` | `.killname` | `.dominate` | `.stopdominate`
  ★ `.emergency` | `.stopemergency` | `.makegc <name>` | `.lockswipe @user <text>`
  ★ `.hindivoice <text>`
✦⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆✦
        """
        await event.reply(menu)

    @command("flowmenu")
    async def cmd_flowmenu(event):
        menu = """
✦⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆✦
   ★彡  𝐒𝐈𝐃 𝐅𝐋𝐎𝐖 𝐁𝐎𝐓 𝐌𝐄𝐍𝐔  彡★
✦⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆✦
  ★ `.swipe <text>` / `.swipe` | `.stopswipe`
  ★ `.flowdelay <sec>` | `.flowcount <n>`
✦⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆⋅⋆✦
        """
        await event.reply(menu)

    @command("help")
    async def cmd_help(event):
        await cmd_menu(event)

    async def swipe_loop(chat_id, text):
        try:
            for _ in range(state.flow_count):
                if not state.flow_mode or "swipe" not in state.active_tasks:
                    break
                await send_paced(chat_id, text, delay=max(state.flow_delay, 0.25))
        except asyncio.CancelledError:
            pass
        finally:
            state.active_tasks.pop("swipe", None)

    @flow_command("swipe")
    async def cmd_swipe(event):
        args = event.raw_text.split(maxsplit=1)
        text = args[1] if len(args) > 1 else (random.choice(state.saved_texts) if state.saved_texts else random.choice(all_texts))
        if "swipe" in state.active_tasks:
            state.active_tasks["swipe"].cancel()
        state.active_tasks["swipe"] = asyncio.create_task(swipe_loop(event.chat_id, text))
        await event.reply(f"✅ Swipe started! {state.flow_count} messages (min gap {max(state.flow_delay, 0.25)}s).")

    @flow_command("stopswipe")
    async def cmd_stopswipe(event):
        task = state.active_tasks.pop("swipe", None)
        if task:
            task.cancel()
            await event.reply("✅ Swipe stopped.")
        else:
            await event.reply("ℹ️ No active swipe.")

    @flow_command("flowdelay")
    async def cmd_flowdelay(event):
        try:
            val = float(event.raw_text.split(maxsplit=1)[1])
            if val < 0.25:
                return await event.reply("⚠️ Min flood-safe flow delay is 0.25s")
            state.flow_delay = val
            state.persist(user_id, slot)
            await event.reply(f"✅ Flow delay set to {state.flow_delay}s (saved)")
        except Exception:
            await event.reply("⚠️ Invalid delay.")

    @flow_command("flowcount")
    async def cmd_flowcount(event):
        try:
            val = int(event.raw_text.split(maxsplit=1)[1])
            if not (1 <= val <= 500):
                return await event.reply("⚠️ Count must be between 1 and 500")
            state.flow_count = val
            state.persist(user_id, slot)
            await event.reply(f"✅ Flow count set to {state.flow_count} (saved)")
        except Exception:
            await event.reply("⚠️ Invalid count.")

    BANNER = r"""
  ╔═╗╦ ╔╦╗
  ╚═╗║ ║║║
  ╚═╝╩ ╩╩
          ★彡 𝐒𝐈𝐃 彡★
"""

    @command("start")
    async def cmd_start_ub(event):
        await cmd_menu(event)

    @command("welcome")
    async def cmd_welcome(event):
        await event.reply(f"✨ **WELCOME TO SID** ✨\n\n`{BANNER}`")

    @command("about")
    async def cmd_about(event):
        await event.reply(
            "★ **ABOUT SID FINAL (DEDICATED API + PERSISTENT JSON EDITION)**\n"
            "• Runs on your own personal API ID & Hash (zero shared API load)\n"
            "• Per-slot persistent saved texts, safe users, and settings"
        )

    @command("banner")
    async def cmd_banner(event):
        await event.reply(f"`{BANNER}`")

    @command("sabchup")
    async def sabchup_cmd(event):
        state.auto_delete_chats[event.chat_id] = True
        await event.respond("🤐 **SABCHUP MODE ON**")

    @command("speakall")
    async def speakall_cmd(event):
        state.auto_delete_chats.pop(event.chat_id, None)
        state.delete_target_users.pop(event.chat_id, None)
        state.delete_target_usernames.pop(event.chat_id, None)
        await event.respond("🗣️ **SPEAKALL - Auto-delete OFF**")

    @command("chup")
    async def chup_cmd(event):
        if event.is_reply:
            reply_msg = await event.get_reply_message()
            uid = reply_msg.sender_id
            username = getattr(getattr(reply_msg, "sender", None), "username", None)
            state.delete_target_users[event.chat_id].add(uid)
            if username:
                state.delete_target_usernames[event.chat_id].add(username.lower())
            state.auto_delete_chats[event.chat_id] = True
            await event.respond("🤐 **CHUP!** (Target messages auto-deleted)")
        else:
            await event.respond("Reply to a message with `.chup`")

    @command("bol")
    async def bol_cmd(event):
        if event.is_reply:
            reply_msg = await event.get_reply_message()
            uid = reply_msg.sender_id
            username = getattr(getattr(reply_msg, "sender", None), "username", None)
            if event.chat_id in state.delete_target_users:
                state.delete_target_users[event.chat_id].discard(uid)
            if username and event.chat_id in state.delete_target_usernames:
                state.delete_target_usernames[event.chat_id].discard(username.lower())
            await event.respond("🗣️ **BOL!** (Target released)")
        else:
            await event.respond("Reply to a message with `.bol`")

    @command("safe")
    async def safe_cmd(event):
        args = event.text.strip().split()[1:]
        if not args and not event.is_reply:
            return await event.respond(f"🛡️ **Safe users (saved):** {len(state.safe_users)}")
        if event.is_reply:
            reply_msg = await event.get_reply_message()
            uid = reply_msg.sender_id
            username = getattr(getattr(reply_msg, "sender", None), "username", None)
            state.safe_users.add(uid)
            if username:
                state.safe_usernames[username.lower()] = uid
            state.persist(user_id, slot)
            return await event.respond("✅ **Protected & saved user**")
        added = 0
        for arg in args:
            username = arg.lstrip("@")
            try:
                ent = await client.get_entity(int(username) if username.isdigit() else username)
                state.safe_users.add(ent.id)
                if getattr(ent, "username", None):
                    state.safe_usernames[ent.username.lower()] = ent.id
                added += 1
            except Exception:
                pass
        state.persist(user_id, slot)
        await event.respond(f"✅ **Protected & saved {added} users**")

    @command("unsafe")
    async def unsafe_cmd(event):
        args = event.text.strip().split()[1:]
        if not args and not event.is_reply:
            return await event.respond("⚠️ Usage: `.unsafe @user` or reply to a user.")
        if event.is_reply:
            reply_msg = await event.get_reply_message()
            uid = reply_msg.sender_id
            username = getattr(getattr(reply_msg, "sender", None), "username", None)
            state.safe_users.discard(uid)
            if username:
                state.safe_usernames.pop(username.lower(), None)
            state.persist(user_id, slot)
            return await event.respond("🗑️ **Removed user from safe list (saved)**")
        removed = 0
        for arg in args:
            username = arg.lstrip("@").lower()
            if username in state.safe_usernames:
                uid = state.safe_usernames.pop(username)
                state.safe_users.discard(uid)
                removed += 1
            elif username.isdigit() and int(username) in state.safe_users:
                uid = int(username)
                state.safe_users.discard(uid)
                state.safe_usernames = {k: v for k, v in state.safe_usernames.items() if v != uid}
                removed += 1
        state.persist(user_id, slot)
        await event.respond(f"🗑️ **Removed {removed} users from safe list (saved)**")

    @client.on(events.NewMessage(pattern=r"^\.boost (on|off)$"))
    async def boost_cmd(event):
        if not await is_authorized(event):
            return
        state.boost_mode = event.pattern_match.group(1) == "on"
        state.cfg = state.boost_cfg.copy() if state.boost_mode else state.normal_cfg.copy()
        state.persist(user_id, slot)
        await event.respond(f"⚡ **BOOST MODE:** {'ON' if state.boost_mode else 'OFF'} (saved)")

    @client.on(events.NewMessage(pattern=r"^\.assist (on|off)$"))
    async def assist_cmd(event):
        if not await is_authorized(event):
            return
        state.critical_mode = event.pattern_match.group(1) == "on"
        state.cfg = state.crit_cfg.copy() if state.critical_mode else state.normal_cfg.copy()
        state.persist(user_id, slot)
        await event.respond(f"🛡️ **CRITICAL MODE:** {'ON' if state.critical_mode else 'OFF'} (saved)")

    @command("perf")
    async def perf_cmd(event):
        up = int(time.monotonic() - state.metrics["start"])
        rate = state.metrics["msg"] / max(1, up)
        await event.respond(
            f"⟦ LIVE PERFORMANCE ⟧\nUptime: {up}s\nMsg/s: {rate:.2f}\n"
            f"Mutes: {state.metrics['mutes']}\nBoost: {state.boost_mode}\nCritical: {state.critical_mode}"
        )

    @command("autoswipe")
    async def autoswipe_cmd(event):
        args = event.text.strip().split(None, 1)
        if len(args) < 2:
            return await event.respond("**Usage:** `.autoswipe <text>`")
        state.autoswipe_active[event.chat_id] = args[1]
        await event.respond(f"🔄 **AUTO-SWIPE ON:** {args[1]}")

    @command("stopautoswipe")
    async def stopautoswipe_cmd(event):
        state.autoswipe_active.pop(event.chat_id, None)
        await event.respond("✅ **AUTO-SWIPE OFF**")

    @command("advmultireply")
    async def advmultireply_cmd(event):
        args = event.text.strip().split(None, 2)
        if len(args) < 3:
            return await event.respond("**Usage:** `.advmultireply <times> <text>`")
        try:
            times = int(args[1])
            if not (1 <= times <= 15):
                return await event.respond("⚠️ **Times 1-15 (flood-safe cap)**")
            state.autoswipe_active[event.chat_id] = f"MULTI:{times}:{args[2]}"
            await event.respond(f"🔁 **MULTI-REPLY ON** ({times}x per message)")
        except ValueError:
            await event.respond("❌ **Invalid number!**")

    @command("stopadvmultireply")
    async def stopadvmultireply_cmd(event):
        if event.chat_id in state.autoswipe_active and str(state.autoswipe_active[event.chat_id]).startswith("MULTI:"):
            del state.autoswipe_active[event.chat_id]
            return await event.respond("✅ **MULTI-REPLY OFF**")
        await event.respond("❌ **Multi-reply is not active**")

    @command("namechange")
    async def namechange_cmd(event):
        args = event.text.strip().split()
        delay, mode = 1.2, "normal"
        if len(args) > 1:
            if args[1].lower() in ["time", "emoji", "owns", "enters", "dad"]:
                mode = args[1].lower()
                if len(args) > 2:
                    try:
                        delay = max(float(args[2]) / 1000.0, 0.8)
                    except ValueError:
                        pass
            else:
                try:
                    delay = max(float(args[1]) / 1000.0, 0.8)
                except ValueError:
                    pass

        chat_id = event.chat_id
        try:
            chat = await event.get_chat()
            if not hasattr(chat, "title"):
                return await event.respond("❌ **Groups only!**")
        except Exception:
            return await event.respond("❌ **Cannot access chat**")

        task_key = f"nm_{chat_id}"
        if task_key in state.active_tasks:
            state.active_tasks[task_key].cancel()

        state.namechange_active[chat_id] = True
        state.namechange_delays[chat_id] = delay
        await event.respond(f"🔄 **NAME CHANGE ON** | Mode: `{mode}` | Interval: `{delay*1000:.0f}ms`")

        async def namechange_task():
            original_title = chat.title
            counter = 0
            try:
                while state.namechange_active.get(chat_id):
                    curr_delay = max(state.namechange_delays.get(chat_id, delay), 0.8)
                    if mode == "time":
                        new_name = f"⏰ {datetime.now().strftime('%H:%M:%S')} {random.choice(RANDOM_EMOJIS)} {original_title}"
                    elif mode == "emoji":
                        new_name = f"{''.join(random.choice(RANDOM_EMOJIS) for _ in range(4))} {original_title}"
                    elif mode == "owns":
                        new_name = f"👑 SID OWNS {random.choice(RANDOM_EMOJIS)} {original_title}"
                    elif mode == "enters":
                        new_name = f"🚪 SID ENTERS {random.choice(RANDOM_EMOJIS)} {original_title}"
                    elif mode == "dad":
                        new_name = f"👨 SID {random.choice(RANDOM_EMOJIS)} {original_title}"
                    else:
                        new_name = f"{random.choice(RANDOM_EMOJIS)} {original_title} #{counter}"
                    await set_chat_title_paced(chat, chat_id, new_name, delay=curr_delay)
                    counter += 1
            except asyncio.CancelledError:
                pass
            finally:
                state.namechange_active.pop(chat_id, None)
                state.active_tasks.pop(task_key, None)

        state.active_tasks[task_key] = asyncio.create_task(namechange_task())

    @command("namedelay")
    async def namedelay_cmd(event):
        args = event.text.strip().split()
        if event.chat_id not in state.namechange_active:
            return await event.respond("❌ **Namechange is not active!**")
        if len(args) < 2:
            return await event.respond("⚙️ **Usage:** `.namedelay <ms>`")
        try:
            ms = max(float(args[1]), 800.0)
            state.namechange_delays[event.chat_id] = ms / 1000.0
            await event.respond(f"⚙️ **Interval set to: {ms:.0f}ms (flood-safe)**")
        except ValueError:
            await event.respond("❌ **Invalid delay amount!**")

    @command("stopnamechange")
    async def stopnamechange_cmd(event):
        state.namechange_active.pop(event.chat_id, None)
        task = state.active_tasks.pop(f"nm_{event.chat_id}", None)
        if task:
            task.cancel()
        await event.respond("✅ **NAME CHANGE STOPPED**")

    @command("blitz")
    async def blitz_cmd(event):
        chat_id = event.chat_id
        try:
            chat = await event.get_chat()
            if not hasattr(chat, "title"):
                return
        except Exception:
            return

        task_key = f"blitz_{chat_id}"
        if task_key in state.active_tasks:
            state.active_tasks[task_key].cancel()

        original_title = chat.title
        state.blitz_active[chat_id] = True
        status_msg = await event.respond("⚡ **SID BLITZ MODE ACTIVE (FLOOD-PACED)**")

        async def blitz_task():
            counter = 0
            start_t = time.monotonic()
            try:
                while counter < 5000 and state.blitz_active.get(chat_id):
                    new_name = f"{random.choice(RANDOM_EMOJIS)} {original_title} {random.choice(COUNTRY_EMOJIS)} #{counter}"
                    await set_chat_title_paced(chat, chat_id, new_name, delay=1.0)
                    counter += 1
                    if counter % 25 == 0:
                        try:
                            rate = counter / max(1.0, time.monotonic() - start_t)
                            await status_msg.edit(f"⚡ **SID BLITZ** | `{counter}` edits | `{rate:.2f}/s`")
                        except Exception:
                            pass
            except asyncio.CancelledError:
                pass
            finally:
                state.blitz_active.pop(chat_id, None)
                state.active_tasks.pop(task_key, None)

        state.active_tasks[task_key] = asyncio.create_task(blitz_task())

    @command("stopblitz")
    async def stopblitz_cmd(event):
        state.blitz_active.pop(event.chat_id, None)
        task = state.active_tasks.pop(f"blitz_{event.chat_id}", None)
        if task:
            task.cancel()
        await event.respond("✅ **BLITZ STOPPED**")

    @command("lockname")
    async def lockname_cmd(event):
        chat = await event.get_chat()
        state.locked_titles[event.chat_id] = getattr(chat, "title", "Locked Chat")
        await event.respond(f"🔒 **NAME LOCKED:** {state.locked_titles[event.chat_id]}")

    @command("lockgroup")
    async def lockgroup_cmd(event):
        state.locked_groups.add(event.chat_id)
        await event.respond("🔐 **GROUP LOCKED**")

    @command("unlockgroup")
    async def unlockgroup_cmd(event):
        state.locked_groups.discard(event.chat_id)
        await event.respond("🔓 **GROUP UNLOCKED**")

    @command("lockchat")
    async def lockchat_cmd(event):
        state.locked_chat.add(event.chat_id)
        await event.respond("💬 **CHAT LOCKED**")

    @command("unlockchat")
    async def unlockchat_cmd(event):
        state.locked_chat.discard(event.chat_id)
        await event.respond("💬 **CHAT UNLOCKED**")

    @command("locknamechange")
    async def locknamechange_cmd(event):
        chat = await event.get_chat()
        state.locked_name_change.add(event.chat_id)
        state.locked_titles[event.chat_id] = getattr(chat, "title", "Locked Chat")
        await event.respond("🔒 **NAME CHANGE LOCKED**")

    @command("unlocknamechange")
    async def unlocknamechange_cmd(event):
        state.locked_name_change.discard(event.chat_id)
        await event.respond("🔓 **NAME CHANGE UNLOCKED**")

    @command("terminate")
    async def terminate_cmd(event):
        state.cancel_all_tasks()
        await event.respond("🛑 **ALL LOCAL TASKS & SPAM/RAID/NAME LOOPS TERMINATED.**")

    @command("killname")
    async def killname_cmd(event):
        state.namechange_active.pop(event.chat_id, None)
        state.blitz_active.pop(event.chat_id, None)
        for key in [f"nm_{event.chat_id}", f"blitz_{event.chat_id}"]:
            t = state.active_tasks.pop(key, None)
            if t:
                t.cancel()
        args = event.text.strip().split(None, 1)
        chat = await event.get_chat()
        target_name = args[1] if len(args) > 1 else getattr(chat, "title", "Group").split()[0]
        await set_chat_title_paced(chat, event.chat_id, target_name, delay=0.5)
        await event.respond(f"✅ **NAME LOOPS KILLED & TITLE SET TO:** `{target_name}`")

    @command("dominate")
    async def dominate_cmd(event):
        chat_id = event.chat_id
        task_key = f"dominate_{chat_id}"
        if task_key in state.active_tasks:
            return await event.respond("⚠️ **Dominate already active!**")
        all_stop_commands = [".stop", ".stopall", ".stopadvspam", ".stopspray", ".stopraid", ".stopnamechange", ".stopswipe"]
        state.adv_spam_active[chat_id] = "DOMINATE_MODE_ACTIVE"
        await event.respond("👑 **SID DOMINATION ON (FLOOD-PACED)**")

        async def dominate_task():
            try:
                while state.adv_spam_active.get(chat_id) == "DOMINATE_MODE_ACTIVE":
                    m = await send_paced(chat_id, random.choice(all_stop_commands), delay=0.6)
                    await asyncio.sleep(0.2)
                    try:
                        await m.delete()
                    except Exception:
                        pass
            except asyncio.CancelledError:
                pass
            finally:
                state.adv_spam_active.pop(chat_id, None)
                state.active_tasks.pop(task_key, None)

        state.active_tasks[task_key] = asyncio.create_task(dominate_task())

    @command("stopdominate")
    async def stopdominate_cmd(event):
        state.adv_spam_active.pop(event.chat_id, None)
        task = state.active_tasks.pop(f"dominate_{event.chat_id}", None)
        if task:
            task.cancel()
        await event.respond("✅ **SID DOMINATION STOPPED**")

    @command("emergency")
    async def emergency_cmd(event):
        chat_id = event.chat_id
        if state.emergency_active.get(chat_id):
            return await event.respond("⚠️ **Emergency already active!**")
        state.emergency_active[chat_id] = True
        await event.respond("🚨 **SID EMERGENCY MODE ON (FLOOD-SAFE OVERDRIVE)**")

        async def emergency_namechange():
            try:
                chat = await event.get_chat()
                if not hasattr(chat, "title"):
                    return
                original_title = chat.title
                counter = 0
                while state.emergency_active.get(chat_id):
                    new_name = f"{random.choice(RANDOM_EMOJIS)} SID {original_title} #{counter}"
                    await set_chat_title_paced(chat, chat_id, new_name, delay=1.2)
                    counter += 1
            except asyncio.CancelledError:
                pass

        async def emergency_spam():
            try:
                while state.emergency_active.get(chat_id):
                    await send_paced(chat_id, "🚨 SID EMERGENCY 🚨", delay=0.4)
            except asyncio.CancelledError:
                pass

        state.autoswipe_active[chat_id] = "MULTI:5:🚨 SID EMERGENCY 🚨"
        state.active_tasks[f"em_nm_{chat_id}"] = asyncio.create_task(emergency_namechange())
        state.active_tasks[f"em_sp_{chat_id}"] = asyncio.create_task(emergency_spam())

    @command("stopemergency")
    async def stopemergency_cmd(event):
        chat_id = event.chat_id
        state.emergency_active[chat_id] = False
        state.autoswipe_active.pop(chat_id, None)
        for key in [f"em_nm_{chat_id}", f"em_sp_{chat_id}"]:
            task = state.active_tasks.pop(key, None)
            if task:
                task.cancel()
        await event.respond("✅ **SID EMERGENCY STOPPED**")

    @command("makegc")
    async def makegc_cmd(event):
        args = event.text.strip().split(maxsplit=1)
        if len(args) < 2:
            return await event.respond("Usage: `.makegc <name>`")
        try:
            me = await client.get_me()
            await client(CreateChatRequest(users=[me.id], title=args[1]))
            await event.respond(f"✅ **Created Chat:** {args[1]}")
        except Exception as e:
            await event.respond(f"❌ {str(e)[:80]}")

    @command("lockswipe")
    async def lockswipe_cmd(event):
        parts = event.text.strip().split(maxsplit=2)
        if len(parts) < 3:
            return await event.respond("Usage: `.lockswipe @username <text>`")
        username, text = parts[1].lstrip("@"), parts[2]
        try:
            ent = await client.get_entity(int(username) if username.isdigit() else username)
            state.swipe_targets[event.chat_id][ent.id] = text
            await event.respond(f"🔒 **LOCKED SWIPE ON:** `{utils.get_display_name(ent)}`")
        except Exception:
            await event.respond("❌ **Failed to resolve user**")

    if GTTS_AVAILABLE:
        @command("hindivoice")
        async def hindivoice_cmd(event):
            args = event.text.strip().split(maxsplit=1)
            if len(args) < 2:
                return await event.respond("Usage: `.hindivoice <text>`")
            file_name = f"hindi_{user_id}_{int(time.time())}.ogg"
            try:
                gTTS(text=args[1], lang="hi").save(file_name)
                await pacer.safe_call(
                    event.chat_id,
                    lambda: client.send_file(event.chat_id, file_name, voice_note=True),
                )
            except Exception as e:
                await event.respond(f"❌ {str(e)[:80]}")
            finally:
                if os.path.exists(file_name):
                    os.remove(file_name)

    @command("id")
    async def cmd_id(event):
        args = event.raw_text.split(maxsplit=1)
        if len(args) > 1:
            target = args[1].strip().lstrip("@")
            try:
                entity = await client.get_entity(int(target) if target.isdigit() else target)
                await event.reply(f"🆔 **ID** of `{utils.get_display_name(entity)}` : `{entity.id}`")
            except Exception as e:
                await event.reply(f"❌ Could not fetch ID: {e}")
        else:
            chat = await event.get_chat()
            sender = await event.get_sender()
            await event.reply(
                f"📌 **Current Chat ID** : `{event.chat_id}`\n"
                f"👤 **Your ID** : `{sender.id}`\n"
                f"📛 **Chat Title** : `{getattr(chat, 'title', 'N/A')}`"
            )

    @command("tagall")
    async def cmd_tagall(event):
        if not event.is_group:
            return await event.reply("⚠️ Groups only.")
        args = event.raw_text.split(maxsplit=1)
        custom_text = args[1] if len(args) > 1 else "Attention!"
        try:
            participants = await client.get_participants(event.chat)
            mentions = [
                f"@{u.username}" if u.username else f"[{u.first_name}](tg://user?id={u.id})"
                for u in participants if not (u.bot or u.deleted)
            ]
            if not mentions:
                return await event.reply("No active members found.")
            for i in range(0, len(mentions), 25):
                batch = f"{custom_text}\n" + " ".join(mentions[i:i+25])
                await send_paced(event.chat_id, batch, delay=1.2)
            await event.reply(f"✅ Tagged {len(mentions)} members.")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")

    @command("warn")
    async def cmd_warn(event):
        user = await get_user_from_arg(event)
        if not user:
            return
        state.warnings[user.id] = state.warnings.get(user.id, 0) + 1
        count = state.warnings[user.id]
        msg = f"⚠️ **{utils.get_display_name(user)}** has been warned ({count}/3)."
        if count >= 3:
            msg += "\n🔨 Auto-kick activated!"
            await event.reply(msg)
            try:
                await client.kick_participant(event.chat_id, user)
            except Exception as e:
                await event.reply(f"❌ Could not kick: {e}")
            state.warnings.pop(user.id, None)
        else:
            await event.reply(msg)

    @command("kickme")
    async def cmd_kickme(event):
        await event.reply("👋 Leaving this group...")
        await client.leave_chat(event.chat)

    @command("join")
    async def cmd_join(event):
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            return await event.reply("⚠️ Usage: `.join <invite_link_or_username>`")
        try:
            await client.join_channel(args[1].strip())
            await event.reply(f"✅ Joined: {args[1].strip()}")
        except Exception as e:
            await event.reply(f"❌ Failed to join: {e}")

    @command("setpfp")
    async def cmd_setpfp(event):
        if not event.is_reply:
            return await event.reply("⚠️ Reply to a photo with `.setpfp`.")
        msg = await event.get_reply_message()
        if not msg or not msg.photo:
            return await event.reply("⚠️ Reply to a photo message.")
        path = f"temp_pfp_{user_id}_{int(time.time())}.jpg"
        try:
            await client.download_media(msg.photo, path)
            uploaded = await client.upload_file(path)
            from telethon.tl.functions.photos import UploadProfilePhotoRequest
            await client(UploadProfilePhotoRequest(file=uploaded))
            await event.reply("✅ Profile picture updated.")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")
        finally:
            if os.path.exists(path):
                os.remove(path)

    @command("setname")
    async def cmd_setname(event):
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            return await event.reply("⚠️ Usage: `.setname <name>`")
        try:
            from telethon.tl.functions.account import UpdateProfileRequest
            await client(UpdateProfileRequest(first_name=args[1]))
            await event.reply(f"✅ Name changed to: **{args[1]}**")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")

    @command("setbio")
    async def cmd_setbio(event):
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            return await event.reply("⚠️ Usage: `.setbio <bio>`")
        try:
            from telethon.tl.functions.account import UpdateProfileRequest
            await client(UpdateProfileRequest(about=args[1][:70]))
            await event.reply("✅ Bio updated.")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")

    @command("adminlist")
    async def cmd_adminlist(event):
        if not event.is_group:
            return await event.reply("⚠️ Groups only.")
        try:
            from telethon.tl.types import ChannelParticipantsAdmins
            admins = [f"• {utils.get_display_name(p)}" async for p in client.iter_participants(event.chat, filter=ChannelParticipantsAdmins)]
            await event.reply("👑 **Admins**:\n" + "\n".join(admins) if admins else "No admins found.")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")

    @command("banlist")
    async def cmd_banlist(event):
        if not event.is_group:
            return await event.reply("⚠️ Groups only.")
        try:
            from telethon.tl.types import ChannelParticipantsBanned
            banned = [f"• {utils.get_display_name(p)}" async for p in client.iter_participants(event.chat, filter=ChannelParticipantsBanned)]
            await event.reply("🚫 **Banned Users**:\n" + "\n".join(banned) if banned else "No banned users.")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")

    @command("slowmode")
    async def cmd_slowmode(event):
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            return await event.reply("⚠️ Usage: `.slowmode <seconds>` (0 to disable)")
        try:
            seconds = max(0, int(args[1]))
            chat = await event.get_chat()
            if hasattr(chat, "megagroup") or hasattr(chat, "broadcast"):
                await client(ToggleSlowModeRequest(channel=event.chat_id, seconds=seconds))
            else:
                rights = ChatBannedRights(until_date=None, send_messages=(seconds > 0))
                await client(EditChatDefaultBannedRightsRequest(peer=event.chat_id, banned_rights=rights))
            await event.reply(f"✅ Slow mode set to {seconds}s.")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")

    @command("setgrouptitle")
    async def cmd_setgrouptitle(event):
        if not event.is_group:
            return await event.reply("⚠️ Groups only.")
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            return await event.reply("⚠️ Usage: `.setgrouptitle <title>`")
        try:
            chat = await event.get_chat()
            await set_chat_title_paced(chat, event.chat_id, args[1])
            await event.reply(f"✅ Group title changed to: **{args[1]}**")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")

    @command("setgrouppic")
    async def cmd_setgrouppic(event):
        if not event.is_group:
            return await event.reply("⚠️ Groups only.")
        if not event.is_reply:
            return await event.reply("⚠️ Reply to a photo with `.setgrouppic`.")
        msg = await event.get_reply_message()
        if not msg or not msg.photo:
            return await event.reply("⚠️ Reply to a photo.")
        path = f"temp_gp_{user_id}_{int(time.time())}.jpg"
        try:
            await client.download_media(msg.photo, path)
            uploaded = InputChatUploadedPhoto(await client.upload_file(path))
            chat = await event.get_chat()
            if hasattr(chat, "megagroup") or hasattr(chat, "broadcast"):
                await client(EditPhotoRequest(channel=event.chat_id, photo=uploaded))
            else:
                await client(EditChatPhotoRequest(chat_id=event.chat_id, photo=uploaded))
            await event.reply("✅ Group photo updated.")
        except Exception as e:
            await event.reply(f"❌ Failed: {e}")
        finally:
            if os.path.exists(path):
                os.remove(path)

    @command("autoreply")
    async def cmd_autoreply(event):
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            return await event.reply(f"ℹ️ Auto-reply is currently **{'ON' if state.auto_reply_on else 'OFF'}**.")
        mode = args[1].lower()
        if mode == "on":
            state.auto_reply_on = True
            state.persist(user_id, slot)
            await event.reply("✅ Auto-reply enabled (saved).")
        elif mode == "off":
            state.auto_reply_on = False
            state.persist(user_id, slot)
            await event.reply("✅ Auto-reply disabled (saved).")
        else:
            await event.reply("⚠️ Usage: `.autoreply on/off`")

    @client.on(events.NewMessage(incoming=True))
    async def auto_reply_handler(event):
        if not state.auto_reply_on or not state.bot_on or event.sender_id == user_id:
            return
        if event.text and event.text.startswith((".", "/")):
            return
        if event.is_group or event.is_private:
            reply = random.choice(state.saved_texts) if state.saved_texts else random.choice(all_texts)
            try:
                await send_paced(event.chat_id, reply, delay=0.5, reply_to=event.id)
            except Exception as e:
                logger.warning(f"Auto-reply failed: {e}")

    motivation_quotes = [
        "Believe you can and you're halfway there. – Theodore Roosevelt",
        "The only way to do great work is to love what you do. – Steve Jobs",
        "Success is not final, failure is not fatal: it is the courage to continue that counts. – Winston Churchill",
    ]
    truths = ["What is the biggest lie you've ever told?", "Who is your secret crush?"]
    dares = ["Do 20 push-ups right now.", "Send a random emoji to your last chat."]
    shayaris = ["तुम्हें देखा तो ये ख़याल आया,\nज़िन्दगी धूप, तुम घना साया।", "तेरी यादों में बीती है रात,\nसुबह हुई तो फिर से तेरी बात।"]
    jokes = ["Why don't scientists trust atoms? Because they make up everything!", "What do you call fake spaghetti? An impasta!"]
    quotes = ["In the middle of difficulty lies opportunity. – Einstein", "Be the change you wish to see in the world. – Gandhi"]

    @command("motivate")
    async def cmd_motivate(event):
        await event.reply(f"💪 **Motivation** : {random.choice(motivation_quotes)}")

    @command("truth")
    async def cmd_truth(event):
        await event.reply(f"🔮 **Truth** : {random.choice(truths)}")

    @command("dare")
    async def cmd_dare(event):
        await event.reply(f"⚡ **Dare** : {random.choice(dares)}")

    @command("shayari")
    async def cmd_shayari(event):
        await event.reply(f"💕 **Shayari** :\n{random.choice(shayaris)}")

    @command("joke")
    async def cmd_joke(event):
        await event.reply(f"😂 **Joke** : {random.choice(jokes)}")

    @command("quote")
    async def cmd_quote(event):
        await event.reply(f"📖 **Quote** : {random.choice(quotes)}")


# ════════════════════════════════════════════════════════════════════════════════
#   RUNNER MANAGER + PROCESS_MANAGER.JSON SYNC
# ════════════════════════════════════════════════════════════════════════════════
def sync_process_json():
    with _runtime_lock:
        processes = {}
        for (uid_s, slot_s), rt in active_runtimes.items():
            client = rt.get("client")
            pacer = getattr(client, "_sid_pacer", None)
            state = getattr(client, "_sid_state", None)
            uptime_sec = int(time.time() - rt["start_time"])
            processes[f"{uid_s}:{slot_s}"] = {
                "user_id": int(uid_s) if uid_s.isdigit() else uid_s,
                "slot": int(slot_s),
                "thread_name": rt.get("thread_name"),
                "api_id": rt.get("api_id"),
                "status": "RUNNING",
                "started_at": rt.get("start_time"),
                "uptime_seconds": uptime_sec,
                "flood_pacer": {
                    "min_gap_sec": getattr(pacer, "min_gap", 0.25),
                    "total_paced_calls": getattr(pacer, "total_calls", 0),
                    "flood_wait_recoveries": getattr(pacer, "flood_events", 0),
                },
                "runtime_metrics": getattr(state, "metrics", {}),
            }
        payload = {
            "updated_at": datetime.now().isoformat(),
            "active_process_count": len(processes),
            "processes": processes,
        }
        db._atomic_write(PROCESS_JSON_FILE, payload)
        db.sync_sessions_json()


def _run_telethon_client(uid, slot, api_id, api_hash, session_string, ready_event: threading.Event, result_holder: dict):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    key = (str(uid), str(slot))
    client = TelegramClient(StringSession(session_string), int(api_id), api_hash, loop=loop)
    register_userbot_engine(client, int(uid), slot=int(slot), api_id=int(api_id))

    try:
        loop.run_until_complete(client.connect())
        if not loop.run_until_complete(client.is_user_authorized()):
            result_holder["ok"] = False
            result_holder["error"] = "Session not authorized"
            ready_event.set()
            return

        with _runtime_lock:
            active_runtimes[key] = {
                "client": client,
                "loop": loop,
                "api_id": int(api_id),
                "thread_name": threading.current_thread().name,
                "start_time": time.time(),
            }
        sync_process_json()
        result_holder["ok"] = True
        ready_event.set()
        loop.run_until_complete(client.run_until_disconnected())
    except Exception as e:
        logger.error(f"Userbot thread error ({key}): {e}")
        result_holder["ok"] = False
        result_holder["error"] = str(e)
        ready_event.set()
    finally:
        with _runtime_lock:
            active_runtimes.pop(key, None)
        sync_process_json()
        try:
            if client.is_connected():
                loop.run_until_complete(client.disconnect())
        except Exception:
            pass
        loop.close()


class RunnerManager:
    def is_running(self, uid, slot):
        with _runtime_lock:
            return (str(uid), str(slot)) in active_runtimes

    def get_uptime(self, uid, slot):
        with _runtime_lock:
            rt = active_runtimes.get((str(uid), str(slot)))
            if rt:
                e = int(time.time() - rt["start_time"])
                h, r = divmod(e, 3600)
                m, s = divmod(r, 60)
                return f"{h}h {m}m {s}s"
            return "N/A"

    def running_count(self):
        with _runtime_lock:
            return len(active_runtimes)

    def start_userbot(self, uid, slot, api_id, api_hash, session_string, uid_str):
        if self.is_running(uid, slot):
            return True
        ready = threading.Event()
        holder: dict = {"ok": False}
        t = threading.Thread(
            target=_run_telethon_client,
            args=(uid, slot, api_id, api_hash, session_string, ready, holder),
            daemon=True,
            name=f"ub-{uid}-{slot}",
        )
        t.start()
        ready.wait(timeout=15)
        sync_process_json()
        return bool(holder.get("ok"))

    def stop_userbot(self, uid, slot):
        key = (str(uid), str(slot))
        with _runtime_lock:
            rt = active_runtimes.get(key)
        if rt:
            try:
                client = rt["client"]
                loop = rt["loop"]
                if hasattr(client, "_sid_state"):
                    loop.call_soon_threadsafe(client._sid_state.persist, int(uid), int(slot))
                    loop.call_soon_threadsafe(client._sid_state.cancel_all_tasks)
                fut = asyncio.run_coroutine_threadsafe(client.disconnect(), loop)
                fut.result(timeout=5)
            except Exception:
                pass
        with _runtime_lock:
            active_runtimes.pop(key, None)
        sync_process_json()
        return True

    def restart_userbot(self, uid, slot, api_id, api_hash, session_string, uid_str):
        self.stop_userbot(uid, slot)
        time.sleep(0.5)
        return self.start_userbot(uid, slot, api_id, api_hash, session_string, uid_str)

    def stop_all_for_user(self, uid):
        with _runtime_lock:
            slots = [s for (u, s) in active_runtimes.keys() if u == str(uid)]
        for slot in slots:
            self.stop_userbot(uid, slot)


runner = RunnerManager()
sync_process_json()


# ════════════════════════════════════════════════════════════════════════════════
#   FONT STYLES & HELPERS
# ════════════════════════════════════════════════════════════════════════════════
def bold_serif(t: str) -> str:
    res = ""
    for c in t:
        if "A" <= c <= "Z":
            res += chr(ord(c) - ord("A") + 0x1D400)
        elif "a" <= c <= "z":
            res += chr(ord(c) - ord("a") + 0x1D41A)
        elif "0" <= c <= "9":
            res += chr(ord(c) - ord("0") + 0x1D7CE)
        else:
            res += c
    return res


def italic_serif(t: str) -> str:
    special = {"h": "𝒽", "e": "𝑒", "i": "𝑖", "j": "𝑗"}
    res = ""
    for c in t:
        if c in special:
            res += special[c]
        elif "A" <= c <= "Z":
            res += chr(ord(c) - ord("A") + 0x1D434)
        elif "a" <= c <= "z":
            res += chr(ord(c) - ord("a") + 0x1D44E)
        else:
            res += c
    return res


def script(t: str) -> str:
    res = ""
    for c in t:
        if "A" <= c <= "Z":
            res += chr(ord(c) - ord("A") + 0x1D4D0)
        elif "a" <= c <= "z":
            res += chr(ord(c) - ord("a") + 0x1D4EA)
        else:
            res += c
    return res


def double_struck(t: str) -> str:
    special_map = {"C": "ℂ", "H": "ℍ", "N": "ℕ", "P": "ℙ", "Q": "ℚ", "R": "ℝ", "Z": "ℤ"}
    res = ""
    for c in t:
        if c in special_map:
            res += special_map[c]
        elif "A" <= c <= "Z":
            res += chr(ord(c) - ord("A") + 0x1D538)
        elif "a" <= c <= "z":
            res += chr(ord(c) - ord("a") + 0x1D552)
        elif "0" <= c <= "9":
            res += chr(ord(c) - ord("0") + 0x1D7D8)
        else:
            res += c
    return res


def sans_bold(t: str) -> str:
    res = ""
    for c in t:
        if "A" <= c <= "Z":
            res += chr(ord(c) - ord("A") + 0x1D5D4)
        elif "a" <= c <= "z":
            res += chr(ord(c) - ord("a") + 0x1D5EE)
        elif "0" <= c <= "9":
            res += chr(ord(c) - ord("0") + 0x1D7EC)
        else:
            res += c
    return res


def mono(t: str) -> str:
    res = ""
    for c in t:
        if "A" <= c <= "Z":
            res += chr(ord(c) - ord("A") + 0x1D670)
        elif "a" <= c <= "z":
            res += chr(ord(c) - ord("a") + 0x1D68A)
        elif "0" <= c <= "9":
            res += chr(ord(c) - ord("0") + 0x1D7F6)
        else:
            res += c
    return res


def fraktur(t: str) -> str:
    special = {"C": "ℭ", "H": "ℌ", "I": "ℑ", "R": "ℜ", "Z": "ℨ"}
    res = ""
    for c in t:
        if c in special:
            res += special[c]
        elif "A" <= c <= "Z":
            res += chr(ord(c) - ord("A") + 0x1D504)
        elif "a" <= c <= "z":
            res += chr(ord(c) - ord("a") + 0x1D51E)
        else:
            res += c
    return res


DIV = "━━━━━━━━━━━━━━━━━━━━━━━━━━"
DIV3 = "⋯⋯⋯⋯⋯⋯⋯⋯⋯⋯⋯⋯⋯"
TOP = "╔══════════════════════════╗"
BOT = "╚══════════════════════════╝"


def is_owner(uid):
    return uid == OWNER_ID


def is_premium(uid):
    return is_owner(uid) or db.is_sudo(uid, OWNER_ID)


def uptime_str():
    e = int(time.time() - START_TIME)
    h, r = divmod(e, 3600)
    m, s = divmod(r, 60)
    return f"{h}h {m}m {s}s"


def _phone_label(acct: dict) -> str:
    phone = acct.get("phone", "")
    return phone if phone else f"Account #{acct.get('slot', 0) + 1}"


def _resolve_acct_api(uid, acct: dict) -> tuple[int, str]:
    if acct.get("api_id") and acct.get("api_hash"):
        return int(acct["api_id"]), str(acct["api_hash"])
    u_api = db.get_user_api(uid)
    if u_api:
        return int(u_api["api_id"]), str(u_api["api_hash"])
    return DEFAULT_API_ID, DEFAULT_API_HASH


async def owner_only(update: Update) -> bool:
    if not is_owner(update.effective_user.id):
        await update.message.reply_text(
            f"{TOP}\n║  🔒  {bold_serif('Access Denied')}  🔒  ║\n{BOT}\n\n"
            f"{script('This command is restricted to')}\n👑 {sans_bold('Owners Only')}",
            parse_mode=ParseMode.HTML,
        )
        return False
    return True


async def premium_only(update: Update) -> bool:
    if not is_premium(update.effective_user.id):
        await update.message.reply_text(
            f"🌟 {bold_serif('Premium Required')}\n\n"
            f"📩 {mono('Contact:')} {esc(SUPPORT_USERNAME)}",
            parse_mode=ParseMode.HTML,
        )
        return False
    return True


async def check_blocked(update: Update) -> bool:
    if db.is_blocked(update.effective_user.id):
        msg = update.effective_message
        if msg:
            await msg.reply_text(f"🚫 {bold_serif('You have been Blocked')}", parse_mode=ParseMode.HTML)
        return False
    return True


async def cleanup_pending(uid: int):
    data = pending_logins.pop(uid, None)
    if data and data.get("client"):
        try:
            await data["client"].disconnect()
        except Exception:
            pass


# ════════════════════════════════════════════════════════════════════════════════
#   START MENU WITH COLORED & ANIMATED INLINE BUTTONS
# ════════════════════════════════════════════════════════════════════════════════
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_blocked(update):
        return
    uid = update.effective_user.id
    name = update.effective_user.first_name or "User"
    if not db.user_exists(uid):
        db.save_user_meta(uid, {"first_name": name, "joined_at": int(time.time())})

    accounts = db.get_accounts(uid)
    hosted = [a for a in accounts if a.get("hosted")]
    running = [a for a in hosted if runner.is_running(uid, a["slot"])]
    u_api = db.get_user_api(uid)

    status_line = (
        f"\n📱 {fraktur('Accounts')} : {mono(str(len(hosted)))} hosted  | {mono(str(len(running)))} running"
        if hosted
        else f"\n⚪ {fraktur('Userbot')}: {italic_serif('Not hosted yet')}"
    )
    api_line = (
        f"\n🔑 {fraktur('Personal API')} : <code>{u_api['api_id']}</code> (Dedicated)"
        if u_api
        else f"\n🔑 {fraktur('Personal API')} : <i>Not set (asked on /host)</i>"
    )

    welcome_video = db.get_welcome_video()
    if welcome_video and welcome_video.get("file_id"):
        try:
            if welcome_video.get("is_video_note"):
                await context.bot.send_video_note(chat_id=update.effective_chat.id, video_note=welcome_video["file_id"])
            else:
                await context.bot.send_video(chat_id=update.effective_chat.id, video=welcome_video["file_id"])
        except Exception as e:
            logger.warning(f"Failed to send welcome video: {e}")

    # Colorful Bot API 9.4 Inline Buttons with Animated Custom Emoji Logos
    keyboard = [
        [styled_btn("𝗛𝗼𝘀𝘁 𝗠𝘆 𝗨𝘀𝗲𝗿𝗯𝗼𝘁", "host", style="success", icon_key="host")],
        [
            styled_btn("𝗠𝗮𝘀𝘁𝗲𝗿 𝗖𝗼𝗺𝗺𝗮𝗻𝗱𝘀", "commands", style="primary", icon_key="commands"),
            styled_btn("𝗙𝗹𝗼𝘄 𝗠𝗲𝗻𝘂", "flow_menu", style="primary", icon_key="flow"),
        ],
        [
            styled_btn("𝗦𝘁𝗮𝘁𝘂𝘀", "status", style="success", icon_key="status"),
            styled_btn("𝗟𝗼𝗴𝗼𝘂𝘁", "menu_logout", style="danger", icon_key="logout"),
        ],
        [
            styled_btn("𝗦𝘂𝗽𝗽𝗼𝗿𝘁", "support", style="primary", icon_key="support"),
            styled_btn("𝗛𝗲𝗹𝗽 & 𝗚𝘂𝗶𝗱𝗲", "help", icon_key="help"),
        ],
    ]
    if is_owner(uid):
        keyboard.append([
            styled_btn("𝗔𝗹𝗹 𝗔𝗰𝗰𝗼𝘂𝗻𝘁𝘀", "owner_all_accounts", style="primary", icon_key="accounts"),
            styled_btn("𝗦𝗲𝘀𝘀𝗶𝗼𝗻𝘀 𝗝𝗦𝗢𝗡", "owner_sessions_json", style="success", icon_key="json"),
        ])
        keyboard.append([
            styled_btn("𝗕𝗿𝗼𝗮𝗱𝗰𝗮𝘀𝘁", "broadcast_menu", style="danger", icon_key="broadcast"),
            styled_btn("𝗦𝗲𝘁𝘁𝗶𝗻𝗴𝘀", "settings_menu", icon_key="settings"),
        ])

    text = (
        f"👑 <b>SID PREMIUM USERBOT ARCHITECTURE</b> 👑\n"
        f"{DIV}\n"
        f"✨ Welcome back, {bold_serif(esc(name))}!\n\n"
        f"» <b>Engine:</b> <code>v7.0-SID-FINAL</code>\n"
        f"» <b>Status:</b> <code>ONLINE & FLOOD-FREE</code>\n\n"
        f"🪪 {fraktur('Your ID')} : <code>{uid}</code>"
        f"{api_line}"
        f"{status_line}\n\n"
        f"{italic_serif('Select an option below')} 👇"
    )
    await send_anime_card(
        context.bot,
        update.effective_chat.id,
        text,
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def cmd_setbtnicon(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Owner command: Reply to a message with an animated custom emoji to bind it to a button."""
    if not await owner_only(update):
        return
    valid_keys = ", ".join(sorted(DEFAULT_BTN_ICONS.keys()))
    if not context.args:
        return await update.message.reply_text(
            f"🎨 <b>Usage:</b> Reply to an animated custom emoji with <code>/setbtnicon <key></code>\n\n"
            f"<b>Available keys:</b> <code>{esc(valid_keys)}</code>\n"
            f"Use <code>/setbtnicon <key> off</code> to remove an icon.",
            parse_mode=ParseMode.HTML,
        )

    key = context.args[0].lower()
    if key not in DEFAULT_BTN_ICONS:
        return await update.message.reply_text(
            f"❌ Unknown key <code>{esc(key)}</code>.\nValid keys: <code>{esc(valid_keys)}</code>",
            parse_mode=ParseMode.HTML,
        )

    if len(context.args) > 1 and context.args[1].lower() == "off":
        db.set_btn_icon(key, None)
        return await update.message.reply_text(f"🗑️ Removed animated button icon for <code>{esc(key)}</code>.", parse_mode=ParseMode.HTML)

    reply = update.message.reply_to_message
    custom_id = None
    if reply and reply.entities:
        for ent in reply.entities:
            if getattr(ent, "custom_emoji_id", None):
                custom_id = ent.custom_emoji_id
                break
    if not custom_id and len(context.args) > 1 and context.args[1].isdigit():
        custom_id = context.args[1]

    if not custom_id:
        return await update.message.reply_text(
            "⚠️ Reply to a message containing an <b>animated custom emoji</b> or pass its numeric ID.",
            parse_mode=ParseMode.HTML,
        )

    db.set_btn_icon(key, custom_id)
    demo_kb = InlineKeyboardMarkup([[styled_btn(f"Preview: {key.upper()}", "noop", style="primary", icon_key=key)]])
    await update.message.reply_text(
        f"✅ Updated animated button icon for <code>{esc(key)}</code> → <code>{custom_id}</code>",
        parse_mode=ParseMode.HTML,
        reply_markup=demo_kb,
    )


async def cmd_setanimepfp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    reply = update.message.reply_to_message
    if not reply or not reply.photo:
        return await update.message.reply_text(
            "🖼️ Reply to an anime photo with <code>/setanimepfp</code> to set it as the deployment header PFP.",
            parse_mode=ParseMode.HTML,
        )
    db.set_anime_pfp(reply.photo[-1].file_id)
    await send_anime_card(
        context.bot,
        update.effective_chat.id,
        "✅ <b>Custom Anime Header PFP Updated!</b>\nAll deployment steps and status cards will now display this anime PFP on top.",
    )


async def cmd_removeanimepfp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    db.remove_anime_pfp()
    await send_anime_card(
        context.bot,
        update.effective_chat.id,
        "🗑️ Custom Anime Header PFP removed. Reverted to built-in anime PFPs.",
    )


async def cmd_setwelcomevideo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    reply = update.message.reply_to_message
    if not reply:
        return await update.message.reply_text("📽️ Reply to a video or video note with <code>/setwelcomevideo</code>", parse_mode=ParseMode.HTML)
    if reply.video:
        db.set_welcome_video({"file_id": reply.video.file_id, "is_video_note": False})
    elif reply.video_note:
        db.set_welcome_video({"file_id": reply.video_note.file_id, "is_video_note": True})
    else:
        return await update.message.reply_text("❌ Reply must be a video or video note.")
    await update.message.reply_text("✅ Welcome video set successfully!")


async def cmd_removewelcomevideo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    if db.get_welcome_video() is None:
        return await update.message.reply_text("⚠️ No welcome video is currently set.")
    db.remove_welcome_video()
    await update.message.reply_text("🗑️ Welcome video removed.")


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_blocked(update):
        return
    text = (
        f"❓ {double_struck('Help')} & {double_struck('Commands')}\n{DIV}\n\n"
        f"🔹 <code>/start</code> — {script('Grand Welcome Screen')}\n"
        f"🔹 <code>/host</code> — {script('Add & Deploy Account')}\n"
        f"🔹 <code>/setapi</code> — {script('Update Personal API ID & Hash')}\n"
        f"🔹 <code>/myaccounts</code> — {script('Manage All Accounts')}\n"
        f"🔹 <code>/status</code> — {script('Check All Userbots')}\n"
        f"🔹 <code>/restart</code> — {script('Restart Userbot')}\n"
        f"🔹 <code>/logout</code> — {script('Logout an Account')}\n"
        f"🔹 <code>/support</code> — {script('Contact Admin')}\n\n"
        f"👑 <b>Owner:</b> <code>/allaccounts</code>, <code>/sessionsjson</code>, <code>/setbtnicon</code>, <code>/setanimepfp</code>, <code>/removeanimepfp</code>, <code>/restartall</code>, <code>/refresh</code>, <code>/sudolist</code>, <code>/setdp</code>, <code>/block</code>, <code>/unblock</code>, <code>/blockeduser</code>, <code>/stats</code>, <code>/secretfunction</code>, <code>/setwelcomevideo</code>, <code>/removewelcomevideo</code>, <code>/broadcast</code>, <code>/setbot</code>"
    )
    await send_anime_card(context.bot, update.effective_chat.id, text)


async def cmd_commands(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_blocked(update):
        return
    await send_anime_card(
        context.bot,
        update.effective_chat.id,
        "★ <b>SID MASTER MENU</b> — Send <code>.alive</code> or <code>.menu</code> in any chat where your userbot is hosted.",
    )


async def cmd_flowmenu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_blocked(update):
        return
    await send_anime_card(
        context.bot,
        update.effective_chat.id,
        "✦ <b>SID FLOW MENU</b> — Enable with <code>/switch</code> or <code>.switch</code>, then use <code>.swipe</code>, <code>.flowdelay</code>, <code>.flowcount</code>.",
    )


# ════════════════════════════════════════════════════════════════════════════════
#   /host & /setapi — FIXED HTML FORMATTING (NO UNDERSCORE ENTITY CRASH)
# ════════════════════════════════════════════════════════════════════════════════
async def cmd_setapi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_blocked(update):
        return ConversationHandler.END
    uid = update.effective_user.id
    await cleanup_pending(uid)
    pending_logins[uid] = {"only_api": True}
    await send_anime_card(
        context.bot,
        update.effective_chat.id,
        f"{TOP}\n║  🔑  {bold_serif('Set Personal Telegram API')}  🔑  ║\n{BOT}\n\n"
        f"🌐 Get yours at <code>https://my.telegram.org</code> → <b>API Development Tools</b>\n"
        f"⚡ Using your own API ID & Hash isolates your rate limits so your accounts run <b>flood-free</b>.\n\n"
        f"📌 <b>Step 1:</b> Enter your numeric <code>API_ID</code>:\n"
        f"🔴 Send /cancel to abort.",
    )
    return ASK_API_ID


async def cmd_host_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.callback_query:
        await update.callback_query.answer()
    chat_id = update.effective_chat.id

    if not await check_blocked(update):
        return ConversationHandler.END
    uid = update.effective_user.id

    accounts = db.get_accounts(uid)
    hosted = [a for a in accounts if a.get("hosted")]
    if len(hosted) >= MAX_ACCOUNTS_PER_USER:
        await send_anime_card(
            context.bot,
            chat_id,
            f"📱 Account limit reached ({MAX_ACCOUNTS_PER_USER}). Use <code>/logout</code> first.",
        )
        return ConversationHandler.END

    total = db.hosted_count()
    if total >= MAX_USERBOTS and not is_premium(uid):
        await send_anime_card(
            context.bot,
            chat_id,
            f"😔 Slots full ({total}/{MAX_USERBOTS}). Contact {esc(SUPPORT_USERNAME)}.",
        )
        return ConversationHandler.END

    await cleanup_pending(uid)
    existing_api = db.get_user_api(uid)

    if not existing_api:
        pending_logins[uid] = {"only_api": False}
        await send_anime_card(
            context.bot,
            chat_id,
            f"{TOP}\n║  🚀  {bold_serif('Deploy SID Userbot')}  🚀  ║\n{BOT}\n\n"
            f"🔑 {sans_bold('Step 1 of 5 — Your Personal API ID')}\n{DIV3}\n"
            f"First-time setup requires your own <code>API_ID</code> & <code>API_HASH</code> from <code>https://my.telegram.org</code>.\n"
            f"🛡️ Your account runs on <b>your own API</b> (zero shared load, flood-free).\n\n"
            f"👉 Enter your numeric <b>API_ID</b> now:\n"
            f"🔴 Send /cancel to abort.",
        )
        return ASK_API_ID

    pending_logins[uid] = {
        "api_id": existing_api["api_id"],
        "api_hash": existing_api["api_hash"],
    }
    await send_anime_card(
        context.bot,
        chat_id,
        f"{TOP}\n║  🚀  {bold_serif('Deploy SID Userbot')}  🚀  ║\n{BOT}\n\n"
        f"🔑 <b>Dedicated API ID:</b> <code>{existing_api['api_id']}</code> <i>(use /setapi to change)</i>\n\n"
        f"📱 {sans_bold('Step 1 of 3 — Phone Number')}\n{DIV3}\n"
        f"Enter phone number in format <code>+91XXXXXXXXXX</code>.\n"
        f"🔴 Send /cancel to abort.",
    )
    return ASK_PHONE


async def host_got_api_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    raw = update.message.text.strip()
    if not raw.isdigit() or len(raw) < 4:
        await send_anime_card(
            context.bot,
            update.effective_chat.id,
            "❌ Invalid <code>API_ID</code>. It must be a numeric ID from <code>my.telegram.org</code>. Try again:",
        )
        return ASK_API_ID

    pending_logins.setdefault(uid, {})["api_id"] = int(raw)
    only_api = pending_logins[uid].get("only_api", False)
    step_label = "Step 2 — Your Personal API Hash" if only_api else "Step 2 of 5 — Your Personal API Hash"

    await send_anime_card(
        context.bot,
        update.effective_chat.id,
        f"{TOP}\n║  🔐  {bold_serif('Personal API Hash')}  🔐  ║\n{BOT}\n\n"
        f"✅ <b>API_ID:</b> <code>{esc(raw)}</code>\n\n"
        f"🗝️ {sans_bold(step_label)}\n{DIV3}\n"
        f"Enter your 32-character <b>API_HASH</b> from <code>my.telegram.org</code>:\n"
        f"🔴 Send /cancel to abort.",
    )
    return ASK_API_HASH


async def host_got_api_hash(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    api_hash = update.message.text.strip()
    if len(api_hash) < 16 or " " in api_hash:
        await send_anime_card(
            context.bot,
            update.effective_chat.id,
            "❌ Invalid <code>API_HASH</code>. Paste the exact 32-character hash from <code>my.telegram.org</code>:",
        )
        return ASK_API_HASH

    pending = pending_logins.setdefault(uid, {})
    api_id = pending.get("api_id")
    if not api_id:
        await send_anime_card(context.bot, update.effective_chat.id, "❌ Missing API ID. Run <code>/host</code> again.")
        return ConversationHandler.END

    db.set_user_api(uid, int(api_id), api_hash)
    pending["api_hash"] = api_hash

    if pending.get("only_api"):
        pending_logins.pop(uid, None)
        await send_anime_card(
            context.bot,
            update.effective_chat.id,
            f"✅ <b>Personal API Saved!</b>\n\n"
            f"• <b>API_ID:</b> <code>{api_id}</code>\n"
            f"• <b>API_HASH:</b> <code>{esc(api_hash[:6])}...{esc(api_hash[-4:])}</code>\n\n"
            f"🚀 Run <code>/host</code> to deploy an account on your dedicated API.",
        )
        return ConversationHandler.END

    await send_anime_card(
        context.bot,
        update.effective_chat.id,
        f"{TOP}\n║  ✅  {bold_serif('Personal API Saved')}  ✅  ║\n{BOT}\n\n"
        f"🔑 <b>Dedicated API ID:</b> <code>{api_id}</code>\n\n"
        f"📱 {sans_bold('Step 3 of 5 — Phone Number')}\n{DIV3}\n"
        f"Enter your Telegram phone number in format <code>+91XXXXXXXXXX</code>.\n"
        f"🔴 Send /cancel to abort.",
    )
    return ASK_PHONE


async def host_got_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    phone = update.message.text.strip()
    digits = phone.replace("+", "").replace(" ", "").replace("-", "")
    if not digits.isdigit() or len(digits) < 7:
        await send_anime_card(
            context.bot,
            update.effective_chat.id,
            "❌ Invalid number. Use format <code>+91XXXXXXXXXX</code>.",
        )
        return ASK_PHONE

    pending = pending_logins.get(uid) or {}
    u_api = db.get_user_api(uid) or {}
    api_id = pending.get("api_id") or u_api.get("api_id")
    api_hash = pending.get("api_hash") or u_api.get("api_hash")
    if not api_id or not api_hash:
        await send_anime_card(context.bot, update.effective_chat.id, "❌ Please set your API ID & Hash first via <code>/host</code>.")
        return ConversationHandler.END

    msg = await send_anime_card(
        context.bot,
        update.effective_chat.id,
        f"⏳ <b>Connecting via Your Dedicated API (<code>{api_id}</code>)</b>...\n📨 Sending OTP to <code>{esc(phone)}</code>...",
    )
    try:
        client = TelegramClient(StringSession(), int(api_id), str(api_hash))
        await client.connect()
        result = await client.send_code_request(phone)
        pending_logins[uid] = {
            "client": client,
            "phone": phone,
            "phone_code_hash": result.phone_code_hash,
            "api_id": int(api_id),
            "api_hash": str(api_hash),
        }
        await edit_anime_card(
            msg,
            f"{TOP}\n║  📨  {bold_serif('OTP Sent Successfully')}  📨  ║\n{BOT}\n\n"
            f"📱 <b>Phone:</b> <code>{esc(phone)}</code> | 🔑 <b>API:</b> <code>{api_id}</code>\n\n"
            f"📩 <b>Next Step — Enter Login Code</b>\n"
            f"Send with spaces so Telegram doesn't block it (e.g. <code>1 2 3 4 5</code>):",
        )
        return ASK_CODE
    except FloodWaitError as e:
        await cleanup_pending(uid)
        await edit_anime_card(msg, f"⏳ Flood Wait! Retry after <code>{e.seconds}s</code>.")
        return ConversationHandler.END
    except Exception as e:
        await cleanup_pending(uid)
        await edit_anime_card(msg, f"❌ API / Connection Error: <code>{esc(str(e)[:120])}</code>\nCheck your <code>/setapi</code> credentials and try <code>/host</code> again.")
        return ConversationHandler.END


async def host_got_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    code = update.message.text.strip().replace(" ", "")
    pending = pending_logins.get(uid)
    if not pending:
        await send_anime_card(context.bot, update.effective_chat.id, "❌ Session expired. Try <code>/host</code> again.")
        return ConversationHandler.END

    client: TelegramClient = pending["client"]
    phone: str = pending["phone"]
    hash_: str = pending["phone_code_hash"]
    api_id: int = pending["api_id"]
    api_hash: str = pending["api_hash"]

    msg = await send_anime_card(context.bot, update.effective_chat.id, "🔐 <b>Verifying OTP Code...</b>")
    try:
        await client.sign_in(phone, code, phone_code_hash=hash_)
        session_string = client.session.save()
        await client.disconnect()
        pending_logins.pop(uid, None)
        await _deploy_userbot(update, context, uid, session_string, phone, api_id, api_hash, msg)
        return ConversationHandler.END
    except SessionPasswordNeededError:
        await edit_anime_card(
            msg,
            f"{TOP}\n║  🔒  {bold_serif('2FA Verification')}  🔒  ║\n{BOT}\n\n"
            f"🛡️ Two-Step Verification is enabled.\n"
            f"🔑 Enter your <b>2FA Password</b> now:",
        )
        return ASK_2FA
    except PhoneCodeInvalidError:
        await edit_anime_card(msg, "❌ Wrong code. Enter again (e.g. <code>1 2 3 4 5</code>):")
        return ASK_CODE
    except PhoneCodeExpiredError:
        await cleanup_pending(uid)
        await edit_anime_card(msg, "⏳ Code expired. Run <code>/host</code> again.")
        return ConversationHandler.END
    except Exception as e:
        await cleanup_pending(uid)
        await edit_anime_card(msg, f"❌ Error: <code>{esc(str(e)[:120])}</code>")
        return ConversationHandler.END


async def host_got_2fa(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    password = update.message.text.strip()
    pending = pending_logins.get(uid)
    if not pending:
        await send_anime_card(context.bot, update.effective_chat.id, "❌ Session expired. Run <code>/host</code> again.")
        return ConversationHandler.END

    client: TelegramClient = pending["client"]
    phone: str = pending.get("phone", "")
    api_id: int = pending["api_id"]
    api_hash: str = pending["api_hash"]

    msg = await send_anime_card(context.bot, update.effective_chat.id, "🔐 <b>Verifying 2FA Password...</b>")
    try:
        await client.sign_in(password=password)
        session_string = client.session.save()
        await client.disconnect()
        pending_logins.pop(uid, None)
        await _deploy_userbot(update, context, uid, session_string, phone, api_id, api_hash, msg)
        return ConversationHandler.END
    except Exception as e:
        await cleanup_pending(uid)
        await edit_anime_card(msg, f"❌ Wrong 2FA password: <code>{esc(str(e)[:120])}</code>")
        return ConversationHandler.END


async def _deploy_userbot(update, context, uid, session_string, phone, api_id: int, api_hash: str, msg):
    name = update.effective_user.first_name or "User"
    accounts = db.get_accounts(uid)
    existing = {a.get("slot") for a in accounts}
    slot = 0
    while slot in existing:
        slot += 1
    acc_num = slot + 1

    frames = [
        f"🌸 <b>SID ANIME DEPLOYMENT ENGINE</b>\n<code>[▰▱▱▱▱▱▱▱▱▱] 10%</code> — Binding Dedicated API <code>{api_id}</code>...",
        f"⚡ <b>SID ANIME DEPLOYMENT ENGINE</b>\n<code>[▰▰▰▱▱▱▱▱▱▱] 30%</code> — Injecting Flood-Free Pacer...",
        f"🔮 <b>SID ANIME DEPLOYMENT ENGINE</b>\n<code>[▰▰▰▰▰▰▱▱▱▱] 60%</code> — Syncing <code>sessions_registry.json</code>...",
        f"🔥 <b>SID ANIME DEPLOYMENT ENGINE</b>\n<code>[▰▰▰▰▰▰▰▰▱▱] 85%</code> — Booting Slot <code>#{acc_num}</code> Process...",
        f"✨ <b>SID ANIME DEPLOYMENT ENGINE</b>\n<code>[▰▰▰▰▰▰▰▰▰▰] 100%</code> — Link Established!",
    ]
    for frame in frames:
        await edit_anime_card(msg, frame)
        await asyncio.sleep(0.45)

    ok = runner.start_userbot(uid, slot, str(api_id), api_hash, session_string, str(uid))

    if ok:
        db.save_user_meta(uid, {"first_name": name})
        db.add_account(uid, {
            "slot": slot,
            "session_string": session_string,
            "hosted": True,
            "hosted_at": int(time.time()),
            "phone": phone,
            "api_id": int(api_id),
            "api_hash": str(api_hash),
        })
        sync_process_json()

        deploy_caption = (
            f"{TOP}\n║  🎉  {bold_serif('Deploy Successful')}  🎉  ║\n{BOT}\n\n"
            f"✅ <b>Account Slot:</b> <code>#{acc_num}</code> (<code>{esc(phone)}</code>)\n"
            f"🔑 <b>Dedicated API ID:</b> <code>{api_id}</code> <i>(Zero Shared Load)</i>\n"
            f"🛡️ <b>Flood Protection:</b> <code>ACTIVE (Per-API + Pacer)</code>\n"
            f"⚡ <b>Engine:</b> <code>v7.0-SID-FINAL</code>\n\n"
            f"{DIV}\n"
            f"🔹 Send <code>.alive</code> in any chat to verify\n"
            f"🔹 Send <code>.menu</code> for star-styled commands\n"
            f"🔹 Manage anytime via <code>/myaccounts</code>"
        )
        await edit_anime_card(msg, deploy_caption)
    else:
        await edit_anime_card(msg, f"❌ Deploy failed. Contact {esc(SUPPORT_USERNAME)}.")


async def host_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cleanup_pending(update.effective_user.id)
    await send_anime_card(context.bot, update.effective_chat.id, "🚫 Login cancelled.")
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════════════════════
#   OWNER FULL ACCOUNT & SESSION JSON MANAGEMENT
# ════════════════════════════════════════════════════════════════════════════════
async def cmd_allaccounts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    await _render_all_accounts(update.effective_chat.id, context.bot)


async def _render_all_accounts(chat_id: int, bot):
    all_uids = db.get_all_users()
    lines = []
    kb = []
    total_hosted = 0

    for uid_s in all_uids:
        uid = int(uid_s)
        meta = db.data.get("users", {}).get(uid_s, {})
        uname = esc(meta.get("first_name", "User"))
        accts = [a for a in db.get_accounts(uid) if a.get("hosted")]
        if not accts:
            continue
        for acct in accts:
            total_hosted += 1
            slot = acct["slot"]
            alive = runner.is_running(uid, slot)
            up = runner.get_uptime(uid, slot) if alive else "stopped"
            api_id, _ = _resolve_acct_api(uid, acct)
            icon = "🟢" if alive else "🔴"
            lines.append(
                f"{icon} <b>{uname}</b> (<code>{uid}</code>) | Slot <code>#{slot+1}</code>\n"
                f"   📱 <code>{esc(_phone_label(acct))}</code> | 🔑 API: <code>{api_id}</code> | ⏱️ <code>{up}</code>"
            )
            toggle_btn = (
                styled_btn(f"Stop {uid_s}:#{slot+1}", f"own_stop_{uid}_{slot}", style="danger", icon_key="logout")
                if alive
                else styled_btn(f"Start {uid_s}:#{slot+1}", f"own_start_{uid}_{slot}", style="success", icon_key="host")
            )
            kb.append([
                toggle_btn,
                styled_btn("Restart", f"own_restart_{uid}_{slot}", style="primary", icon_key="restart"),
                styled_btn("Kick/Del", f"own_del_{uid}_{slot}", style="danger", icon_key="logout"),
            ])

    if not lines:
        return await send_anime_card(bot, chat_id, "📭 No users have hosted accounts yet.")

    kb.append([styled_btn("Download Sessions & Process JSON", "owner_sessions_json", style="success", icon_key="json")])
    header = (
        f"{TOP}\n║  👑  {bold_serif('Owner Global Account Control')}  👑  ║\n{BOT}\n\n"
        f"📦 <b>Total Hosted:</b> <code>{total_hosted}</code> | 🟢 <b>Running:</b> <code>{runner.running_count()}</code>\n{DIV}\n\n"
    )
    body = "\n\n".join(lines[:15])
    if len(lines) > 15:
        body += f"\n\n<i>...and {len(lines) - 15} more in sessions_registry.json</i>"

    await send_anime_card(bot, chat_id, header + body, reply_markup=InlineKeyboardMarkup(kb))


async def cmd_sessionsjson(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    await _send_owner_json_files(update.effective_chat.id, context.bot)


async def _send_owner_json_files(chat_id: int, bot):
    db.sync_sessions_json()
    sync_process_json()
    for filepath, caption in [
        (SESSIONS_JSON_FILE, "📂 <b>sessions_registry.json</b> — All users, API IDs/Hashes, session strings & slot states"),
        (PROCESS_JSON_FILE, "⚙️ <b>process_manager.json</b> — Active threads, uptimes & flood-free pacer stats"),
    ]:
        if os.path.exists(filepath):
            with open(filepath, "rb") as f:
                await bot.send_document(
                    chat_id=chat_id,
                    document=f,
                    filename=filepath,
                    caption=caption,
                    parse_mode=ParseMode.HTML,
                )


# ════════════════════════════════════════════════════════════════════════════════
#   BROADCAST, USER ACCOUNT MANAGEMENT & OWNER COMMANDS
# ════════════════════════════════════════════════════════════════════════════════
async def cmd_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    reply = update.message.reply_to_message
    text_arg = " ".join(context.args).strip()
    if not reply and not text_arg:
        return await update.message.reply_text("Reply to a message or pass text to <code>/broadcast <text></code>.", parse_mode=ParseMode.HTML)

    users = [
        int(u) for u in db.get_all_users()
        if u.isdigit() and int(u) != OWNER_ID and not db.is_blocked(int(u))
    ]
    if not users:
        return await update.message.reply_text("⚠️ No eligible users found.")

    progress = await send_anime_card(context.bot, update.effective_chat.id, f"📢 Broadcasting to <code>0/{len(users)}</code>...")
    sent = failed = 0
    for idx, target_uid in enumerate(users, 1):
        try:
            if reply:
                await context.bot.copy_message(chat_id=target_uid, from_chat_id=update.effective_chat.id, message_id=reply.message_id)
            else:
                await send_anime_card(context.bot, target_uid, esc(text_arg))
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
        if idx % 15 == 0 or idx == len(users):
            await edit_anime_card(progress, f"📢 Broadcasting <code>{idx}/{len(users)}</code> (✅ <code>{sent}</code> | ❌ <code>{failed}</code>)")

    await edit_anime_card(progress, f"✅ <b>Broadcast Complete</b>\nSent: <code>{sent}</code> | Failed: <code>{failed}</code> | Total: <code>{len(users)}</code>")


async def cmd_myaccounts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_blocked(update):
        return
    uid = update.effective_user.id
    hosted = [a for a in db.get_accounts(uid) if a.get("hosted")]
    if not hosted:
        kb = [[styled_btn("Host My First Userbot", "host", style="success", icon_key="host")]]
        return await send_anime_card(
            context.bot,
            update.effective_chat.id,
            "📱 No accounts hosted yet. Use <code>/host</code>.",
            reply_markup=InlineKeyboardMarkup(kb),
        )

    lines = []
    kb = []
    for acct in hosted:
        slot = acct.get("slot", 0)
        alive = runner.is_running(uid, slot)
        up = runner.get_uptime(uid, slot) if alive else "stopped"
        api_id, _ = _resolve_acct_api(uid, acct)
        lines.append(f"{'🟢' if alive else '🔴'} <b>Acc #{slot+1}</b> — <code>{esc(_phone_label(acct))}</code> | API <code>{api_id}</code> (<code>{up}</code>)")
        action_btn = (
            styled_btn(f"Restart #{slot+1}", f"restart_acc_{slot}", style="primary", icon_key="restart")
            if alive
            else styled_btn(f"Start #{slot+1}", f"start_acc_{slot}", style="success", icon_key="host")
        )
        kb.append([action_btn, styled_btn(f"Logout #{slot+1}", f"logout_acc_{slot}", style="danger", icon_key="logout")])

    if len(hosted) < MAX_ACCOUNTS_PER_USER:
        kb.append([styled_btn("Add Another Account", "host", style="success", icon_key="host")])

    await send_anime_card(
        context.bot,
        update.effective_chat.id,
        f"{TOP}\n║  📱  {double_struck('My Accounts')} ({len(hosted)}/{MAX_ACCOUNTS_PER_USER})  📱  ║\n{BOT}\n\n" + "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(kb),
    )


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_blocked(update):
        return
    uid = update.effective_user.id
    hosted = [a for a in db.get_accounts(uid) if a.get("hosted")]
    if not hosted:
        return await send_anime_card(context.bot, update.effective_chat.id, "❌ No userbot found. Deploy using <code>/host</code>.")

    lines = []
    for acct in hosted:
        slot = acct.get("slot", 0)
        alive = runner.is_running(uid, slot)
        up = runner.get_uptime(uid, slot) if alive else "—"
        since = datetime.fromtimestamp(acct.get("hosted_at", 0)).strftime("%d %b %Y %H:%M") if acct.get("hosted_at") else "—"
        saved_cnt = len(db.get_slot_state(uid, slot).get("saved_texts", []))
        api_id, _ = _resolve_acct_api(uid, acct)
        lines.append(
            f"{'🟢' if alive else '🔴'} <b>Account #{slot+1}</b> (<code>{esc(_phone_label(acct))}</code>)\n"
            f"   🔑 API ID: <code>{api_id}</code> | ⏱️ Uptime: <code>{up}</code>\n"
            f"   📝 Saved Texts: <code>{saved_cnt}</code> | 📅 Since: <code>{since}</code>"
        )

    await send_anime_card(context.bot, update.effective_chat.id, "📊 <b>Userbot Status</b>\n\n" + "\n\n".join(lines))


async def _do_restart(update_or_query, uid, slot, acct):
    chat_id = update_or_query.effective_chat.id
    bot = update_or_query.get_bot()
    api_id, api_hash = _resolve_acct_api(uid, acct)
    msg = await send_anime_card(bot, chat_id, f"🔄 Restarting Account <code>#{slot+1}</code> on Dedicated API <code>{api_id}</code>...")
    ok = runner.restart_userbot(uid, slot, str(api_id), api_hash, acct.get("session_string", ""), str(uid))
    if ok:
        await edit_anime_card(msg, f"✅ Account <code>#{slot+1}</code> restarted with saved slot settings & dedicated API <code>{api_id}</code>!")
    else:
        await edit_anime_card(msg, f"❌ Restart failed. Contact {esc(SUPPORT_USERNAME)}.")


async def cmd_restart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_blocked(update):
        return
    uid = update.effective_user.id
    hosted = [a for a in db.get_accounts(uid) if a.get("hosted")]
    if not hosted:
        return await send_anime_card(context.bot, update.effective_chat.id, "❌ No userbot found. Use <code>/host</code> first.")
    if len(hosted) == 1:
        return await _do_restart(update, uid, hosted[0]["slot"], hosted[0])

    kb = [[styled_btn(f"{'🟢' if runner.is_running(uid, a['slot']) else '🔴'} Restart #{a['slot']+1} — {_phone_label(a)}", f"restart_acc_{a['slot']}", style="primary", icon_key="restart")] for a in hosted]
    kb.append([styled_btn("Cancel", "cancel_action", style="danger", icon_key="cancel")])
    await send_anime_card(context.bot, update.effective_chat.id, "🔄 Select account to restart:", reply_markup=InlineKeyboardMarkup(kb))


async def _do_logout(uid, slot):
    runner.stop_userbot(uid, slot)
    db.remove_account(uid, slot)
    db.clear_slot_state(uid, slot)
    shutil.rmtree(f"data/sessions/{uid}/{slot}", ignore_errors=True)


async def cmd_logout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_blocked(update):
        return
    uid = update.effective_user.id
    hosted = [a for a in db.get_accounts(uid) if a.get("hosted")]
    if not hosted:
        return await send_anime_card(context.bot, update.effective_chat.id, "❌ No active userbot to logout.")
    if len(hosted) == 1:
        slot = hosted[0]["slot"]
        kb = [[
            styled_btn("Confirm Logout", f"confirm_logout_{slot}", style="danger", icon_key="confirm"),
            styled_btn("Cancel", "cancel_action", style="primary", icon_key="cancel"),
        ]]
        return await send_anime_card(context.bot, update.effective_chat.id, f"⚠️ Logout <code>{esc(_phone_label(hosted[0]))}</code>?", reply_markup=InlineKeyboardMarkup(kb))

    kb = [[styled_btn(f"Logout #{a['slot']+1} — {_phone_label(a)}", f"logout_acc_{a['slot']}", style="danger", icon_key="logout")] for a in hosted]
    kb.append([styled_btn("Cancel", "cancel_action", style="primary", icon_key="cancel")])
    await send_anime_card(context.bot, update.effective_chat.id, "🗑️ Select account to logout:", reply_markup=InlineKeyboardMarkup(kb))


async def cmd_support(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_blocked(update):
        return
    await send_anime_card(
        context.bot,
        update.effective_chat.id,
        f"📞 <b>Support:</b> {esc(SUPPORT_USERNAME)}\nUse <code>/myaccounts</code>, <code>/status</code>, <code>/restart</code>, <code>/setapi</code>, or <code>/logout</code>.",
    )


async def cmd_supportraid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_blocked(update) or not await premium_only(update):
        return
    if not context.args:
        return await update.message.reply_text("Usage: <code>/supportraid @username</code>", parse_mode=ParseMode.HTML)
    await send_anime_card(context.bot, update.effective_chat.id, f"⚔️ Target registered: <code>{esc(' '.join(context.args))}</code>")


async def cmd_restartall(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    msg = await send_anime_card(context.bot, update.effective_chat.id, "🔄 Restarting all userbots on their dedicated APIs...")
    count = 0
    for uid_str in db.get_all_users():
        uid = int(uid_str)
        if db.is_blocked(uid):
            continue
        for acct in db.get_accounts(uid):
            if acct.get("hosted") and acct.get("session_string"):
                api_id, api_hash = _resolve_acct_api(uid, acct)
                if runner.restart_userbot(uid, acct["slot"], str(api_id), api_hash, acct["session_string"], uid_str):
                    count += 1
    await edit_anime_card(msg, f"✅ Restarted <code>{count}</code> userbots.")


async def cmd_refresh(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    db.sync_sessions_json()
    sync_process_json()
    await send_anime_card(
        context.bot,
        update.effective_chat.id,
        f"🔁 Running: <code>{runner.running_count()}</code> | Hosted: <code>{db.hosted_count()}</code> | Uptime: <code>{uptime_str()}</code>\n✅ <code>sessions_registry.json</code> & <code>process_manager.json</code> synced.",
    )


async def cmd_sudolist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    args = context.args
    if args and args[0] == "add" and len(args) > 1:
        db.add_sudo(int(args[1]))
        return await update.message.reply_text(f"✅ Added <code>{esc(args[1])}</code> to sudo.", parse_mode=ParseMode.HTML)
    if args and args[0] == "del" and len(args) > 1:
        db.remove_sudo(int(args[1]))
        return await update.message.reply_text(f"✅ Removed <code>{esc(args[1])}</code> from sudo.", parse_mode=ParseMode.HTML)
    sudos = db.get_sudo_users()
    await update.message.reply_text("👑 <b>Sudo Users:</b>\n" + ("\n".join(f"• <code>{u}</code>" for u in sudos) if sudos else "None"), parse_mode=ParseMode.HTML)


async def cmd_setdp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    if not update.message.reply_to_message or not update.message.reply_to_message.photo:
        return await update.message.reply_text("📸 Reply to a photo with <code>/setdp</code>.", parse_mode=ParseMode.HTML)
    photo = update.message.reply_to_message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    data = await file.download_as_bytearray()
    await context.bot.set_my_profile_photo(BytesIO(bytes(data)))
    await update.message.reply_text("✅ Bot display photo updated.")


async def cmd_block(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update) or not context.args:
        return
    target = int(context.args[0])
    if target == OWNER_ID:
        return await update.message.reply_text("❌ Cannot block owner.")
    db.block_user(target)
    runner.stop_all_for_user(target)
    await update.message.reply_text(f"🚫 Blocked <code>{target}</code> and stopped all their userbots.", parse_mode=ParseMode.HTML)


async def cmd_unblock(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update) or not context.args:
        return
    db.unblock_user(int(context.args[0]))
    await update.message.reply_text(f"✅ Unblocked <code>{esc(context.args[0])}</code>.", parse_mode=ParseMode.HTML)


async def cmd_blockeduser(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    blocked = db.get_blocked()
    await update.message.reply_text("🚫 <b>Blocked Users:</b>\n" + ("\n".join(f"• <code>{u}</code>" for u in blocked) if blocked else "None"), parse_mode=ParseMode.HTML)


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    await send_anime_card(
        context.bot,
        update.effective_chat.id,
        f"📊 <b>Bot Stats</b>\n• Users: <code>{db.user_count()}</code>\n• Hosted: <code>{db.hosted_count()}</code>\n"
        f"• Running: <code>{runner.running_count()}</code>\n• Blocked: <code>{len(db.get_blocked())}</code>\n• Uptime: <code>{uptime_str()}</code>",
    )


async def cmd_secretfunction(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    await update.message.reply_text(
        "🔐 <b>Owner commands:</b> <code>/allaccounts</code>, <code>/sessionsjson</code>, <code>/setbtnicon</code>, <code>/setanimepfp</code>, <code>/removeanimepfp</code>, <code>/sudolist</code>, <code>/block</code>, <code>/unblock</code>, <code>/blockeduser</code>, <code>/restartall</code>, <code>/refresh</code>, <code>/stats</code>, <code>/setdp</code>, <code>/setwelcomevideo</code>, <code>/removewelcomevideo</code>, <code>/broadcast</code>, <code>/setbot</code>.",
        parse_mode=ParseMode.HTML,
    )


async def cmd_setbot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_only(update):
        return
    if not context.args or context.args[0].lower() not in ["on", "off"]:
        return await update.message.reply_text(f"Bot is currently <code>{'ON' if db.is_bot_on() else 'OFF'}</code>. Usage: <code>/setbot on|off</code>", parse_mode=ParseMode.HTML)
    new_state = context.args[0].lower() == "on"
    db.set_bot_settings({"is_on": new_state})
    await update.message.reply_text(f"✅ Bot set to <code>{'ON' if new_state else 'OFF'}</code>.", parse_mode=ParseMode.HTML)


async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not db.is_bot_on():
        await query.answer("⚠️ Bot is currently OFF", show_alert=True)
        return
    await query.answer()
    uid = update.effective_user.id
    chat_id = update.effective_chat.id
    data = query.data

    if data == "noop":
        return
    elif data == "cancel_action":
        await edit_anime_card(query.message, "🚫 Cancelled.")
    elif data == "commands":
        await send_anime_card(context.bot, chat_id, "★ Send <code>.alive</code> or <code>.menu</code> in your chat to open the userbot menu.")
    elif data == "flow_menu":
        await send_anime_card(context.bot, chat_id, "✦ Enable flow with <code>/switch</code> or <code>.switch</code>, then use <code>.swipe</code>.")
    elif data == "status":
        await cmd_status(update, context)
    elif data == "menu_logout":
        await cmd_logout(update, context)
    elif data == "support":
        await cmd_support(update, context)
    elif data == "help":
        await cmd_help(update, context)
    elif data == "owner_all_accounts" and is_owner(uid):
        await _render_all_accounts(chat_id, context.bot)
    elif data == "owner_sessions_json" and is_owner(uid):
        await _send_owner_json_files(chat_id, context.bot)
    elif data.startswith("own_") and is_owner(uid):
        parts = data.split("_")
        if len(parts) == 4:
            action, target_uid, slot = parts[1], int(parts[2]), int(parts[3])
            acct = db.get_account(target_uid, slot)
            if not acct:
                return await send_anime_card(context.bot, chat_id, f"❌ Account <code>{target_uid}:#{slot+1}</code> not found.")
            api_id, api_hash = _resolve_acct_api(target_uid, acct)
            if action == "start":
                ok = runner.start_userbot(target_uid, slot, str(api_id), api_hash, acct["session_string"], str(target_uid))
                await send_anime_card(context.bot, chat_id, f"{'✅ Started' if ok else '❌ Failed'} user <code>{target_uid}</code> slot <code>#{slot+1}</code>.")
            elif action == "stop":
                runner.stop_userbot(target_uid, slot)
                await send_anime_card(context.bot, chat_id, f"⏹ Stopped user <code>{target_uid}</code> slot <code>#{slot+1}</code>.")
            elif action == "restart":
                ok = runner.restart_userbot(target_uid, slot, str(api_id), api_hash, acct["session_string"], str(target_uid))
                await send_anime_card(context.bot, chat_id, f"{'🔄 Restarted' if ok else '❌ Failed'} user <code>{target_uid}</code> slot <code>#{slot+1}</code>.")
            elif action == "del":
                await _do_logout(target_uid, slot)
                await send_anime_card(context.bot, chat_id, f"🗑️ Deleted & logged out user <code>{target_uid}</code> slot <code>#{slot+1}</code>.")
    elif data == "broadcast_menu" and is_owner(uid):
        await send_anime_card(context.bot, chat_id, "📢 Reply to a message with <code>/broadcast</code> or use <code>/broadcast <text></code>.")
    elif data == "settings_menu" and is_owner(uid):
        status = "ON 🟢" if db.is_bot_on() else "OFF 🔴"
        kb = [[styled_btn(f"Toggle Bot ({status})", "toggle_bot", style="primary", icon_key="settings")]]
        await send_anime_card(context.bot, chat_id, f"⚙️ Bot status: <code>{status}</code>", reply_markup=InlineKeyboardMarkup(kb))
    elif data == "toggle_bot" and is_owner(uid):
        new_val = not db.is_bot_on()
        db.set_bot_settings({"is_on": new_val})
        await edit_anime_card(query.message, f"✅ Bot status updated to <code>{'ON 🟢' if new_val else 'OFF 🔴'}</code>")
    elif data.startswith("restart_acc_"):
        slot = int(data.split("_")[-1])
        acct = db.get_account(uid, slot)
        if acct:
            await _do_restart(update, uid, slot, acct)
    elif data.startswith("start_acc_"):
        slot = int(data.split("_")[-1])
        acct = db.get_account(uid, slot)
        if acct:
            api_id, api_hash = _resolve_acct_api(uid, acct)
            ok = runner.start_userbot(uid, slot, str(api_id), api_hash, acct.get("session_string", ""), str(uid))
            await send_anime_card(context.bot, chat_id, "✅ Started!" if ok else "❌ Start failed.")
    elif data.startswith("logout_acc_"):
        slot = int(data.split("_")[-1])
        kb = [[
            styled_btn("Confirm Logout", f"confirm_logout_{slot}", style="danger", icon_key="confirm"),
            styled_btn("Cancel", "cancel_action", style="primary", icon_key="cancel"),
        ]]
        await send_anime_card(context.bot, chat_id, f"⚠️ Logout slot <code>#{slot+1}</code>?", reply_markup=InlineKeyboardMarkup(kb))
    elif data.startswith("confirm_logout_"):
        slot = int(data.split("_")[-1])
        await _do_logout(uid, slot)
        await edit_anime_card(query.message, f"👋 Logged out slot <code>#{slot+1}</code> and cleared saved slot state.")


async def auto_health_check(context: ContextTypes.DEFAULT_TYPE):
    if not db.is_bot_on():
        return
    for uid_str in db.get_all_users():
        uid = int(uid_str)
        if db.is_blocked(uid):
            continue
        for acct in db.get_accounts(uid):
            if acct.get("hosted") and acct.get("session_string") and not runner.is_running(uid, acct["slot"]):
                api_id, api_hash = _resolve_acct_api(uid, acct)
                runner.start_userbot(uid, acct["slot"], str(api_id), api_hash, acct["session_string"], uid_str)
    sync_process_json()


async def post_init(application: Application):
    await application.bot.set_my_commands([
        BotCommand("start", "Grand Welcome"),
        BotCommand("help", "All Commands"),
        BotCommand("host", "Add & Deploy Account"),
        BotCommand("setapi", "Set Personal API ID & Hash"),
        BotCommand("myaccounts", "Manage All Accounts"),
        BotCommand("status", "Check Userbot Status"),
        BotCommand("restart", "Restart Userbot"),
        BotCommand("logout", "Logout an Account"),
        BotCommand("support", "Get Support"),
        BotCommand("allaccounts", "Manage All Users (Owner)"),
        BotCommand("sessionsjson", "Export Sessions & Process JSON (Owner)"),
        BotCommand("setbtnicon", "Set Animated Button Icon (Owner)"),
        BotCommand("setanimepfp", "Set Deployment Anime PFP (Owner)"),
        BotCommand("removeanimepfp", "Reset Deployment Anime PFP (Owner)"),
    ])
    if db.is_bot_on():
        count = 0
        for uid_str in db.get_all_users():
            uid = int(uid_str)
            if db.is_blocked(uid):
                continue
            for acct in db.get_accounts(uid):
                if acct.get("hosted") and acct.get("session_string"):
                    api_id, api_hash = _resolve_acct_api(uid, acct)
                    if runner.start_userbot(uid, acct["slot"], str(api_id), api_hash, acct["session_string"], uid_str):
                        count += 1
        logger.info(f"[STARTUP] Auto-started {count} userbots on dedicated APIs.")
    sync_process_json()


def main():
    if not BOT_TOKEN or not OWNER_ID:
        raise ValueError("BOT_TOKEN and OWNER_ID must be set!")

    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    host_conv = ConversationHandler(
        entry_points=[
            CommandHandler("host", cmd_host_start),
            CommandHandler("setapi", cmd_setapi),
            CallbackQueryHandler(cmd_host_start, pattern="^host$"),
        ],
        states={
            ASK_API_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, host_got_api_id)],
            ASK_API_HASH: [MessageHandler(filters.TEXT & ~filters.COMMAND, host_got_api_hash)],
            ASK_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, host_got_phone)],
            ASK_CODE: [MessageHandler(filters.TEXT & ~filters.COMMAND, host_got_code)],
            ASK_2FA: [MessageHandler(filters.TEXT & ~filters.COMMAND, host_got_2fa)],
        },
        fallbacks=[CommandHandler("cancel", host_cancel)],
        allow_reentry=True,
    )

    for cmd, fn in [
        ("start", cmd_start), ("help", cmd_help), ("commands", cmd_commands),
        ("flowmenu", cmd_flowmenu), ("myaccounts", cmd_myaccounts), ("status", cmd_status),
        ("restart", cmd_restart), ("logout", cmd_logout), ("support", cmd_support),
        ("supportraid", cmd_supportraid), ("restartall", cmd_restartall), ("refresh", cmd_refresh),
        ("sudolist", cmd_sudolist), ("setdp", cmd_setdp), ("block", cmd_block),
        ("unblock", cmd_unblock), ("blockeduser", cmd_blockeduser), ("stats", cmd_stats),
        ("secretfunction", cmd_secretfunction), ("setwelcomevideo", cmd_setwelcomevideo),
        ("removewelcomevideo", cmd_removewelcomevideo), ("broadcast", cmd_broadcast),
        ("setbot", cmd_setbot), ("allaccounts", cmd_allaccounts), ("sessionsjson", cmd_sessionsjson),
        ("setanimepfp", cmd_setanimepfp), ("removeanimepfp", cmd_removeanimepfp),
        ("setbtnicon", cmd_setbtnicon),
    ]:
        app.add_handler(CommandHandler(cmd, fn))

    app.add_handler(host_conv)
    app.add_handler(CallbackQueryHandler(callback_handler))

    if app.job_queue:
        app.job_queue.run_repeating(auto_health_check, interval=300, first=60)

    logger.info("🤖 SID Premium Hoster Bot STARTED (HTML Safe + Colored Animated Buttons)!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
