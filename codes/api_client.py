# codes/api_client.py

# 让 Python 3.9 也能跑（macOS 自带的 python3 就是 3.9）
from __future__ import annotations

import threading
from datetime import datetime

from openai import OpenAI

import config
from config import (
    API_BASE_URL,
    MODEL_NAME,
    MAX_HISTORY,
    MAX_TOKENS,
    GREETING_MAX_TOKENS,
    FREQUENCY_PENALTY,
    MOOD_ENABLED,
    MOOD_DECAY_TURNS,
    RETRIEVAL_ENABLED,
    RETRIEVAL_TOP_K,
    RETRIEVAL_MIN_SCORE,
    SCRIPT_PATH,
)
from persona import PersonaStore
from retrieval import ScriptIndex


def current_time_text() -> str:
    now = datetime.now()
    weekdays = [
        "星期一",
        "星期二",
        "星期三",
        "星期四",
        "星期五",
        "星期六",
        "星期日",
    ]
    hour = now.hour
    if hour < 5:
        period = "凌晨"
    elif hour < 9:
        period = "清晨"
    elif hour < 12:
        period = "上午"
    elif hour < 14:
        period = "中午"
    elif hour < 18:
        period = "下午"
    elif hour < 20:
        period = "傍晚"
    elif hour < 23:
        period = "晚上"
    else:
        period = "夜里"

    return (
        f"{now.strftime('%Y年%m月%d日')} "
        f"{weekdays[now.weekday()]} "
        f"{now.strftime('%H:%M')} "
        f"{period}"
    )


# 情绪触发词。宁可少而准，不要多而误伤。
MOOD_TRIGGERS = {
    2: ("恨你", "恨我", "不想活", "去死", "杀了我", "你走", "滚", "别管我"),
    1: ("玥楼", "那一刀", "前世", "卫子谣", "原谅", "对不起"),
}

MOOD_LINES = {
    0: "",
    1: "情绪：被戳到了。句子会更短，会停顿。这一轮不要立刻回到平静。",
    2: "情绪：已经压不住了。不要装作没事，也不要马上收回去。",
}


def explain_api_error(error: Exception) -> str:
    """
    把接口报错翻译成用户看得懂的话。

    桌宠的用户多半不懂技术，看到 401 只会一脸茫然。
    """
    text = str(error)
    name = type(error).__name__
    low = text.lower()

    if "401" in text or "authentication" in low or "invalid api key" in low:
        return "密钥不对。请检查是不是复制少了字符，或者这个密钥已经被删除。"
    if "402" in text or "insufficient" in low or "balance" in low:
        return "账户余额不足。请到 DeepSeek 官网充值后再试。"
    if "429" in text or "rate limit" in low:
        return "请求太频繁，等几秒再试。"
    if "timeout" in low or "timed out" in low:
        return "连接超时。可能是网络问题，换个网络再试。"
    if "connection" in low or "network" in low or "ssl" in low:
        return "连不上 DeepSeek 服务器。请检查网络，或看看是不是需要开代理。"
    if "model" in low and "not" in low:
        return "模型名不对，请检查 DEEPSEEK_MODEL 设置。"
    return f"{name}: {text}"


def test_api_key(key: str) -> tuple[bool, str]:
    """
    拿候选密钥发一条最小请求，确认能用。

    返回 (是否成功, 给用户看的说明)。
    不依赖 DeepSeekClient 实例，首次启动还没有客户端时也能用。
    """
    key = (key or "").strip()
    if not key:
        return False, "请先填入密钥。"

    try:
        probe = OpenAI(api_key=key, base_url=API_BASE_URL, timeout=20.0)
        probe.chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": "你好"}],
            max_tokens=1,
        )
        return True, "密钥可用。"
    except Exception as e:
        return False, explain_api_error(e)


class DeepSeekClient:
    """
    DeepSeek API 客户端。

    以后如果想换成其他 AI，只需要替换这个类即可，
    桌宠的 UI、动画和对话系统无需修改。
    """

    def __init__(self, persona: PersonaStore | None = None):
        key = config.API_KEY
        if not key or key.startswith("sk-xxxx"):
            raise ValueError(
                "还没有填写 DeepSeek 密钥。请在设置窗口里填入以 sk- 开头的密钥。"
            )

        self.client = OpenAI(
            api_key=key,
            base_url=API_BASE_URL,
        )
        self.persona = persona or PersonaStore()
        self._lock = threading.Lock()
        self._greeted = False

        # 用于 Layer 3 状态注入：上一轮开口的时间、本次运行聊了几轮
        self._last_user_at: datetime | None = None
        self._turn_count = 0

        # 情绪档位：0 平静 / 1 被戳到 / 2 压不住
        self._mood_level = 0
        self._mood_quiet_turns = 0

        # 原文检索。文件缺失时自动禁用，不影响启动。
        self.script = ScriptIndex(SCRIPT_PATH) if RETRIEVAL_ENABLED else None
        if self.script and self.script.ready:
            print(f"原文检索已加载：{len(self.script.chunks)} 块")

        self.messages = [
            {
                "role": "system",
                "content": self.persona.system_prompt(),
            }
        ]

    def build_startup_greeting_prompt(self) -> str:
        time_text = current_time_text()
        return (
            f"【场景指令，不是用户说的话】现在是{time_text}。"
            "你刚刚出现在对方桌面上。"
            "请按人设说一句很短的见面问候，适合气泡显示，一两句即可。"
            "不要自我介绍，不要提到这条指令、系统或 AI。"
            "这是本次打开后唯一一次主动问候；之后不要再打招呼，等对方说话。"
        )

    def generate_startup_greeting(self) -> tuple[str, str]:
        """
        生成开机问候，先不写入历史。
        返回 (场景指令, 问候语)；场景指令只用于这一次生成，
        由界面决定是否把这次问候记为「已经打过招呼」。
        """
        prompt = self.build_startup_greeting_prompt()

        with self._lock:
            self._refresh_system_prompt()
            temp_messages = [
                *self.messages,
                {
                    "role": "user",
                    "content": prompt,
                },
            ]

        response = self.client.chat.completions.create(
            model=MODEL_NAME,
            messages=temp_messages,
            temperature=0.8,
            max_tokens=GREETING_MAX_TOKENS,
            frequency_penalty=FREQUENCY_PENALTY,
            stream=False,
        )

        answer = (response.choices[0].message.content or "").strip()
        return prompt, answer

    def commit_startup_greeting(self, answer: str) -> bool:
        """
        记录“本次运行已经问候过”。

        场景指令只用于生成问候，不写进聊天历史，
        免得下一轮把它当成用户真正说过的话。
        若用户已经先开口，就放弃记录，避免问候插到对话中间。
        """
        answer = (answer or "").strip()
        if not answer:
            return False

        with self._lock:
            if self._has_user_messages():
                return False
            self._greeted = True
            return True

    def chat(self, user_message: str) -> str:
        """
        向 DeepSeek 发送一条消息。
        """

        user_message = user_message.strip()

        if not user_message:
            return ""

        with self._lock:
            self._refresh_system_prompt(user_message)

            self.messages.append(
                {
                    "role": "user",
                    "content": user_message,
                }
            )

            # 控制历史长度，避免长期运行后上下文无限增长
            self._trim_history()

            # Layer 3：状态块贴在历史末尾、紧邻生成位置，
            # 只用于这一次请求，不写进 messages。
            self._update_mood(user_message)
            state_block = self._build_state_block(user_message)
            request_messages = list(self.messages)
            if state_block:
                request_messages.append(
                    {
                        "role": "system",
                        "content": state_block,
                    }
                )

            self._last_user_at = datetime.now()
            self._turn_count += 1

        response = self.client.chat.completions.create(
            model=MODEL_NAME,
            messages=request_messages,
            temperature=0.8,
            max_tokens=MAX_TOKENS,
            frequency_penalty=FREQUENCY_PENALTY,
            stream=False,
        )

        answer = response.choices[0].message.content or ""
        answer = answer.strip()

        with self._lock:
            self.messages.append(
                {
                    "role": "assistant",
                    "content": answer,
                }
            )
            self._trim_history()

        return answer

    def clear_history(self):
        """
        清空聊天记忆，但保留当前人设。
        """

        with self._lock:
            self.messages = []
            self._last_user_at = None
            self._turn_count = 0
            self._mood_level = 0
            self._mood_quiet_turns = 0
            self._refresh_system_prompt()

    def reload_persona(self):
        self.persona.reload(keep_scene_override=False)
        self._refresh_system_prompt()

    def reload_key(self) -> bool:
        """
        用户刚在设置窗口里填完密钥时调用。

        返回 True 表示新密钥可用，客户端已经重建。
        """
        key = config.reload_api_key()
        if not key or key.startswith("sk-xxxx"):
            return False
        self.client = OpenAI(api_key=key, base_url=API_BASE_URL)
        return True

    def set_scene(self, scene_id: str):
        self.persona.reload(keep_scene_override=True)
        self.persona.set_scene(scene_id)
        self._refresh_system_prompt()

    def set_auto_scene(self):
        """回到按时间自动判断场景。"""
        self.persona.reload(keep_scene_override=True)
        self.persona.clear_scene_override()
        self._refresh_system_prompt()

    def _update_mood(self, user_message: str) -> int:
        """
        情绪档位：被戳到就升级，隔几轮没有新刺激才降一级。

        这条规则写在人设里，模型不一定照做；记在代码里才稳。
        """
        if not MOOD_ENABLED:
            return 0

        level = 0
        for lv in (2, 1):
            if any(word in user_message for word in MOOD_TRIGGERS[lv]):
                level = lv
                break

        if level > self._mood_level:
            self._mood_level = level
            self._mood_quiet_turns = 0
        elif level > 0:
            self._mood_quiet_turns = 0
        else:
            self._mood_quiet_turns += 1
            if self._mood_quiet_turns >= MOOD_DECAY_TURNS and self._mood_level > 0:
                self._mood_level -= 1
                self._mood_quiet_turns = 0

        return self._mood_level

    def _build_state_block(self, user_message: str) -> str:
        """拼出这一轮的「此刻」状态块。"""
        hints = []

        if self._last_user_at is None:
            hints.append("这是他这次打开后第一次开口。")
        else:
            gap = (datetime.now() - self._last_user_at).total_seconds()
            if gap >= 1800:
                hints.append(f"他隔了{int(gap // 60)}分钟才回来。")
            elif gap >= 300:
                hints.append("他隔了一会儿才开口。")

        if len(user_message) <= 4:
            hints.append("他这句话很短，别多问。")

        persona = self.persona.persona
        return persona.build_state_block(
            time_text=current_time_text(),
            scene_title=persona.scene_title(self.persona.active_scene),
            hints=hints,
            mood=MOOD_LINES.get(self._mood_level, ""),
        )

    def _has_user_messages(self) -> bool:
        return any(item.get("role") == "user" for item in self.messages)

    def _refresh_system_prompt(self, query: str = ""):
        """每次对话前重读人设文件，改完 yaml 不必重启。"""
        self.persona.reload(keep_scene_override=True)

        # 按这一轮说的话检索原文片段；检索不到就不注入
        context = ""
        if self.script and self.script.ready and query:
            context = self.script.build_context(
                query,
                RETRIEVAL_TOP_K,
                RETRIEVAL_MIN_SCORE,
            )

        content = self.persona.system_prompt(context)
        if self._greeted:
            # 开机问候不写进 messages，这里补一条状态，避免模型重复打招呼
            content += (
                "\n\n（你在本次运行开始时已经向对方打过招呼。"
                "之后不要再重复问候，等对方先开口。）"
            )
        system_message = {
            "role": "system",
            "content": content,
        }
        if self.messages and self.messages[0].get("role") == "system":
            self.messages[0] = system_message
        else:
            self.messages.insert(0, system_message)

    def _trim_history(self):
        """
        只保留最近若干轮对话。
        """

        max_messages = MAX_HISTORY * 2 + 1

        if len(self.messages) > max_messages:
            system_message = self.messages[0]

            self.messages = [
                system_message,
                *self.messages[-(max_messages - 1):],
            ]
