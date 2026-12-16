"""策略与分流的内置规则集目录和默认方案模板。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Sequence

from .nodes import REGION_METADATA


DEFAULT_HEALTH_URL = "https://www.gstatic.com/generate_204"
META_RULE_BASE = (
    "https://github.com/MetaCubeX/meta-rules-dat/raw/refs/heads/meta/geo"
)
REGION_GROUP_STANDARD = ["香港", "台湾", "日本", "韩国", "新加坡", "美国"]
REGION_GROUP_FEATURED = ["香港", "台湾", "日本", "韩国", "新加坡", "美国"]
REGION_OTHER_GROUP_KEY = "region_other"
STANDARD_SERVICE_KEYS = [
    "ai",
    "youtube",
    "google",
    "microsoft",
    "apple",
    "github",
    "telegram",
]


def _rule_set(
    key: str,
    name: str,
    behavior: str,
    slug: str,
    category: str,
    description: str = "",
) -> Dict[str, Any]:
    folder = "geosite" if behavior == "domain" else "geoip"
    return {
        "key": key,
        "name": name,
        "description": description,
        "category": category,
        "behavior": behavior,
        "format": "mrs",
        "url": f"{META_RULE_BASE}/{folder}/{slug}.mrs",
        "interval": 86400,
        "source": "builtin",
    }


CORE_RULE_SETS = [
    _rule_set("ads", "广告域名", "domain", "category-ads-all", "系统"),
    _rule_set("private_domain", "私有网络域名", "domain", "private", "系统"),
    _rule_set("private_ip", "私有网络 IP", "ipcidr", "private", "系统"),
    _rule_set("cn_domain", "国内域名", "domain", "geolocation-cn", "系统"),
    _rule_set("cn_ip", "国内 IP", "ipcidr", "cn", "系统"),
    _rule_set("non_cn_domain", "非中国域名", "domain", "geolocation-!cn", "系统"),
]


SERVICE_MODULES: List[Dict[str, Any]] = [
    {
        "key": "ai",
        "name": "🤖 AI 服务",
        "category": "AI",
        "rules": [
            ("openai", "OpenAI", "domain", "openai"),
            ("anthropic", "Anthropic (Claude)", "domain", "anthropic"),
            (
                "category-ai-chat-!cn",
                "AI 聊天服务合集",
                "domain",
                "category-ai-chat-!cn",
            ),
        ],
    },
    {
        "key": "gemini",
        "name": "✨ Gemini",
        "category": "AI",
        "rules": [("google_gemini", "Google Gemini", "domain", "google-gemini")],
    },
    {
        "key": "youtube",
        "name": "📹 油管视频",
        "category": "视频",
        "rules": [("youtube", "YouTube", "domain", "youtube")],
    },
    {
        "key": "google",
        "name": "🔍 谷歌服务",
        "category": "搜索",
        "rules": [
            ("google_domain", "Google", "domain", "google"),
            ("google_ip", "Google IP", "ipcidr", "google"),
        ],
    },
    {
        "key": "microsoft",
        "name": "Ⓜ️ 微软服务",
        "category": "微软服务",
        "rules": [
            ("microsoft", "Microsoft", "domain", "microsoft"),
            ("onedrive", "OneDrive", "domain", "onedrive"),
        ],
    },
    {
        "key": "apple",
        "name": "🍏 苹果服务",
        "category": "苹果服务",
        "rules": [
            ("apple", "Apple", "domain", "apple"),
            ("icloud", "iCloud", "domain", "icloud"),
        ],
    },
    {
        "key": "telegram",
        "name": "📲 电报消息",
        "category": "社交",
        "rules": [
            ("telegram_domain", "Telegram", "domain", "telegram"),
            ("telegram_ip", "Telegram IP", "ipcidr", "telegram"),
        ],
    },
    {
        "key": "twitter",
        "name": "🐦 推特/X",
        "category": "社交",
        "rules": [
            ("twitter_domain", "Twitter/X", "domain", "twitter"),
            ("twitter_ip", "Twitter/X IP", "ipcidr", "twitter"),
        ],
    },
    {
        "key": "meta",
        "name": "📘 Meta 系",
        "category": "社交",
        "rules": [
            ("facebook", "Facebook", "domain", "facebook"),
            ("instagram", "Instagram", "domain", "instagram"),
            ("whatsapp", "WhatsApp", "domain", "whatsapp"),
            ("facebook_ip", "Facebook IP", "ipcidr", "facebook"),
        ],
    },
    {
        "key": "discord",
        "name": "🎙️ Discord",
        "category": "社交",
        "rules": [("discord", "Discord", "domain", "discord")],
    },
    {
        "key": "social_other",
        "name": "💬 其他社交",
        "category": "社交",
        "rules": [
            ("tiktok", "TikTok", "domain", "tiktok"),
            ("line", "LINE", "domain", "line"),
            ("reddit", "Reddit", "domain", "reddit"),
            ("linkedin", "LinkedIn", "domain", "linkedin"),
            ("snap", "Snapchat", "domain", "snap"),
            ("pinterest", "Pinterest", "domain", "pinterest"),
            ("tumblr", "Tumblr", "domain", "tumblr"),
        ],
    },
    {
        "key": "netflix",
        "name": "🎬 奈飞",
        "category": "流媒体",
        "rules": [
            ("netflix_domain", "Netflix", "domain", "netflix"),
            ("netflix_ip", "Netflix IP", "ipcidr", "netflix"),
        ],
    },
    {
        "key": "disney",
        "name": "🏰 迪士尼+",
        "category": "流媒体",
        "rules": [("disney", "Disney+", "domain", "disney")],
    },
    {
        "key": "streaming_west",
        "name": "📺 欧美流媒体",
        "category": "流媒体",
        "rules": [
            ("hbo", "HBO", "domain", "hbo"),
            ("hulu", "Hulu", "domain", "hulu"),
            ("primevideo", "Prime Video", "domain", "primevideo"),
            ("apple_tvplus", "Apple TV+", "domain", "apple-tvplus"),
            ("spotify", "Spotify", "domain", "spotify"),
            ("twitch", "Twitch", "domain", "twitch"),
            ("dazn", "DAZN", "domain", "dazn"),
        ],
    },
    {
        "key": "streaming_asia",
        "name": "🎌 亚洲流媒体",
        "category": "流媒体",
        "rules": [
            ("bahamut", "巴哈姆特", "domain", "bahamut"),
            ("biliintl", "哔哩哔哩国际版", "domain", "biliintl"),
            ("niconico", "niconico", "domain", "niconico"),
            ("abema", "ABEMA", "domain", "abema"),
            ("viu", "Viu", "domain", "viu"),
            ("kktv", "KKTV", "domain", "kktv"),
        ],
    },
    {
        "key": "steam",
        "name": "🎮 Steam",
        "category": "游戏",
        "rules": [("steam", "Steam", "domain", "steam")],
    },
    {
        "key": "gaming_pc",
        "name": "🖥️ PC 游戏",
        "category": "游戏",
        "rules": [
            ("epicgames", "Epic Games", "domain", "epicgames"),
            ("ea", "EA", "domain", "ea"),
            ("ubisoft", "Ubisoft", "domain", "ubisoft"),
            ("blizzard", "Blizzard", "domain", "blizzard"),
            ("gog", "GOG", "domain", "gog"),
            ("riot", "Riot Games", "domain", "riot"),
        ],
    },
    {
        "key": "gaming_console",
        "name": "🎯 主机游戏",
        "category": "游戏",
        "rules": [
            ("playstation", "PlayStation", "domain", "playstation"),
            ("xbox", "Xbox", "domain", "xbox"),
            ("nintendo", "Nintendo", "domain", "nintendo"),
        ],
    },
    {
        "key": "github",
        "name": "🐱 代码托管",
        "category": "开发",
        "rules": [
            ("github", "GitHub", "domain", "github"),
            ("gitlab", "GitLab", "domain", "gitlab"),
            ("atlassian", "Atlassian", "domain", "atlassian"),
        ],
    },
    {
        "key": "cloud",
        "name": "☁️ 云服务",
        "category": "技术",
        "rules": [
            ("aws", "AWS", "domain", "aws"),
            ("azure", "Azure", "domain", "azure"),
            ("cloudflare_domain", "Cloudflare", "domain", "cloudflare"),
            ("digitalocean", "DigitalOcean", "domain", "digitalocean"),
            ("vercel", "Vercel", "domain", "vercel"),
            ("netlify", "Netlify", "domain", "netlify"),
            ("cloudflare_ip", "Cloudflare IP", "ipcidr", "cloudflare"),
        ],
    },
    {
        "key": "devtools",
        "name": "🛠️ 开发工具",
        "category": "开发",
        "rules": [
            ("docker", "Docker", "domain", "docker"),
            ("npmjs", "npm", "domain", "npmjs"),
            ("jetbrains", "JetBrains", "domain", "jetbrains"),
            ("stackexchange", "Stack Exchange", "domain", "stackexchange"),
        ],
    },
    {
        "key": "storage",
        "name": "💾 网盘存储",
        "category": "技术",
        "rules": [
            ("dropbox", "Dropbox", "domain", "dropbox"),
            ("notion", "Notion", "domain", "notion"),
        ],
    },
    {
        "key": "payment",
        "name": "💳 支付平台",
        "category": "金融",
        "rules": [
            ("paypal", "PayPal", "domain", "paypal"),
            ("stripe", "Stripe", "domain", "stripe"),
            ("wise", "Wise", "domain", "wise"),
        ],
    },
    {
        "key": "crypto",
        "name": "₿ 加密货币",
        "category": "金融",
        "rules": [("binance", "Binance", "domain", "binance")],
    },
    {
        "key": "google_scholar",
        "name": "🎓 谷歌学术",
        "category": "学术",
        "rules": [
            ("google_scholar", "Google Scholar", "domain", "google-scholar"),
        ],
    },
    {
        "key": "education",
        "name": "📚 教育学术",
        "category": "学术",
        "rules": [
            (
                "category_scholar",
                "海外学术合集",
                "domain",
                "category-scholar-!cn",
            ),
            ("coursera", "Coursera", "domain", "coursera"),
            ("udemy", "Udemy", "domain", "udemy"),
            ("edx", "edX", "domain", "edx"),
            ("khanacademy", "Khan Academy", "domain", "khanacademy"),
            ("wikimedia", "Wikimedia", "domain", "wikimedia"),
        ],
    },
    {
        "key": "news",
        "name": "📰 新闻资讯",
        "category": "资讯",
        "rules": [
            ("bbc", "BBC", "domain", "bbc"),
            ("cnn", "CNN", "domain", "cnn"),
            ("nytimes", "New York Times", "domain", "nytimes"),
            ("wsj", "Wall Street Journal", "domain", "wsj"),
            ("bloomberg", "Bloomberg", "domain", "bloomberg"),
        ],
    },
    {
        "key": "shopping",
        "name": "🛒 海淘购物",
        "category": "购物",
        "rules": [
            ("amazon", "Amazon", "domain", "amazon"),
            ("ebay", "eBay", "domain", "ebay"),
        ],
    },
]


def rule_set_provider_key(behavior: str, slug: str) -> str:
    """规则集 key 使用仓库内的相对路径，避免 geosite/geoip 同名冲突。"""

    folder = {"domain": "geosite", "ipcidr": "geoip"}.get(behavior)
    if folder is None:
        raise ValueError(f"无法从 behavior 生成规则集 key：{behavior}")
    return f"{folder}/{slug}"


def build_meta_rule_sets(files: Sequence[str]) -> List[Dict[str, Any]]:
    """把 MetaCubeX 仓库文件路径转换成 Subloom 的规则集条目。"""

    entries: List[Dict[str, Any]] = []
    for path in files:
        if not path.startswith("geo/") or not path.endswith(".mrs"):
            continue
        relative = path[len("geo/") :]
        parts = relative.split("/")
        if len(parts) != 2 or parts[0] not in ("geosite", "geoip"):
            continue
        folder, filename = parts
        slug = filename[:-4]
        behavior = "domain" if folder == "geosite" else "ipcidr"
        key = rule_set_provider_key(behavior, slug)
        entries.append(
            {
                "key": key,
                "name": key,
                "description": "",
                "category": "",
                "behavior": behavior,
                "format": "mrs",
                "url": f"{META_RULE_BASE}/{relative}",
                "interval": 86400,
                "source": "builtin",
            }
        )
    return entries


def _load_meta_rule_sets() -> List[Dict[str, Any]]:
    """加载 MetaCubeX meta 分支 geo/geosite 与 geo/geoip 的全量 MRS 规则集。"""

    index_path = Path(__file__).with_name("meta_rules_index.json")
    raw = json.loads(index_path.read_text(encoding="utf-8"))
    entries = build_meta_rule_sets(raw.get("files", []))
    if len(entries) != 2300:
        raise ValueError(f"MetaCubeX 规则集索引不完整：{len(entries)}")
    return entries


RULE_SET_LIBRARY = _load_meta_rule_sets()
RULE_SET_BY_KEY = {item["key"]: item for item in RULE_SET_LIBRARY}
SERVICE_MODULE_BY_KEY = {module["key"]: module for module in SERVICE_MODULES}
FULL_SERVICE_KEYS = [module["key"] for module in SERVICE_MODULES]

for _module in SERVICE_MODULES:
    for _key, _name, _behavior, _slug in _module["rules"]:
        if rule_set_provider_key(_behavior, _slug) not in RULE_SET_BY_KEY:
            raise ValueError(f"模板引用的规则集不在全量索引中：{_behavior}/{_slug}")


TEMPLATE_INFO: List[Dict[str, str]] = [
    {
        "key": "minimal",
        "name": "精简版",
        "description": "核心代理组与基础分流：节点选择、自动选择、手动选择、广告拦截、私有网络、国内直连与非中国域名。",
    },
    {
        "key": "standard",
        "name": "标准版",
        "description": "核心分流 + AI、YouTube、Google、Microsoft、Apple、代码托管、Telegram 服务组，以及按当前节点库生成的常用地区组和其他地区汇总组。",
    },
    {
        "key": "full",
        "name": "完整版",
        "description": "标准版 + 全部常用服务组（Gemini、社交、流媒体、游戏、云服务、支付等），并按当前节点库生成全部地区组和其他地区汇总组。",
    },
]
TEMPLATE_INFO_BY_KEY = {item["key"]: item for item in TEMPLATE_INFO}


def region_group_key(region: str) -> str:
    info = REGION_METADATA.get(region)
    code = (info or {}).get("code", "OT")
    return f"region_{code.lower()}"


def region_filter(region: str) -> str:
    """生成按地区筛选节点名的 Mihomo filter（支持内联忽略大小写）。"""

    info = REGION_METADATA.get(region, REGION_METADATA["其他"])
    chinese = re.escape(region if region in REGION_METADATA else "其他")
    if region == "印度":
        chinese = "印度(?!尼西亚)"
    english = re.escape(info["en"]).replace(r"\ ", r"\s+")
    code = re.escape(info["code"])
    # 缩写只匹配独立词，避免 US 命中 Russia、UK 命中 Ukraine。
    code_token = rf"(?<![A-Za-z]){code}(?![A-Za-z])"
    tokens = [re.escape(info["flag"]), chinese, english, code_token]
    return "(?i)" + "|".join(tokens)


def other_region_exclude_filter() -> str:
    """匹配六个常用地区节点名的排除正则（Mihomo 的 exclude-filter）。"""

    return "(?i)" + "|".join(
        region_filter(region)[4:] for region in REGION_GROUP_FEATURED
    )


def _group(
    key: str,
    name: str,
    type_: str,
    *,
    members: Sequence[Dict[str, str]] = (),
    include_all: bool = False,
    filter_: str = "",
    exclude_filter: str = "",
    url: str = "",
    interval: int = 0,
    tolerance: int = 0,
    strategy: str = "",
) -> Dict[str, Any]:
    return {
        "key": key,
        "name": name,
        "type": type_,
        "include_all": include_all,
        "filter": filter_,
        "exclude_filter": exclude_filter,
        "exclude_type": "",
        "members": list(members),
        "url": url,
        "interval": interval,
        "tolerance": tolerance,
        "strategy": strategy,
    }


def _group_ref(key: str) -> Dict[str, str]:
    return {"kind": "group", "key": key}


def _builtin_ref(name: str) -> Dict[str, str]:
    return {"kind": "builtin", "name": name}


def _region_groups(regions: Sequence[str]) -> List[Dict[str, Any]]:
    groups = []
    for region in regions:
        info = REGION_METADATA.get(region)
        if not info or region == "其他":
            continue
        groups.append(
            _group(
                region_group_key(region),
                f"{info['flag']} {region}节点",
                "url-test",
                include_all=True,
                filter_=region_filter(region),
                url=DEFAULT_HEALTH_URL,
                interval=300,
                tolerance=20,
            )
        )
    return groups


def _other_region_group() -> Dict[str, Any]:
    return _group(
        REGION_OTHER_GROUP_KEY,
        "🏳️ 其他地区节点",
        "url-test",
        include_all=True,
        exclude_filter=other_region_exclude_filter(),
        url=DEFAULT_HEALTH_URL,
        interval=300,
        tolerance=20,
    )


def _service_rule_rows(modules: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rules: List[Dict[str, Any]] = []
    for module in modules:
        for _key, _name, behavior, slug in module["rules"]:
            rules.append(
                {
                    "rule_set_key": rule_set_provider_key(behavior, slug),
                    "target": _group_ref(module["key"]),
                    "no_resolve": behavior == "ipcidr",
                    "enabled": True,
                }
            )
    return rules


def build_template_config(
    template_key: str, available_regions: Sequence[str]
) -> Dict[str, Any]:
    """构造模板配置；可行地区只使用当前节点库中实际出现的地区。"""

    if template_key not in TEMPLATE_INFO_BY_KEY:
        raise ValueError(f"未知的策略模板：{template_key}")

    present = set(available_regions)
    if template_key == "minimal":
        region_names: List[str] = []
        modules: List[Dict[str, Any]] = []
    elif template_key == "standard":
        region_names = [
            region for region in REGION_GROUP_STANDARD if region in present
        ]
        modules = [
            SERVICE_MODULE_BY_KEY[key] for key in STANDARD_SERVICE_KEYS
        ]
    else:
        region_names = [
            region
            for region in REGION_METADATA
            if region in present and region != "其他"
        ]
        modules = list(SERVICE_MODULES)

    region_keys = [region_group_key(region) for region in region_names]
    include_other_region = template_key in ("standard", "full") and any(
        region not in REGION_GROUP_FEATURED for region in present
    )
    if include_other_region:
        region_keys.append(REGION_OTHER_GROUP_KEY)
    featured_keys = [
        region_group_key(region)
        for region in REGION_GROUP_FEATURED
        if region in set(region_names)
    ]

    groups: List[Dict[str, Any]] = [
        _group(
            "select",
            "🚀 节点选择",
            "select",
            members=[
                _group_ref("auto"),
                _group_ref("manual"),
                *[_group_ref(key) for key in region_keys],
                _builtin_ref("DIRECT"),
            ],
        ),
        _group(
            "auto",
            "⚡ 自动选择",
            "url-test",
            include_all=True,
            url=DEFAULT_HEALTH_URL,
            interval=300,
            tolerance=20,
        ),
        _group("manual", "✋ 手动选择", "select", include_all=True),
    ]

    service_members = [
        _group_ref("auto"),
        _group_ref("manual"),
        *[_group_ref(key) for key in featured_keys],
    ]
    for module in modules:
        groups.append(
            _group(
                module["key"],
                module["name"],
                "select",
                members=service_members,
            )
        )

    groups.extend(
        [
            _group(
                "ad",
                "🛑 广告拦截",
                "select",
                members=[
                    _builtin_ref("REJECT"),
                    _builtin_ref("DIRECT"),
                    _group_ref("select"),
                ],
            ),
            _group(
                "private",
                "🏠 私有网络",
                "select",
                members=[
                    _builtin_ref("DIRECT"),
                    _builtin_ref("REJECT"),
                    _group_ref("select"),
                ],
            ),
            _group(
                "cn",
                "🔒 国内服务",
                "select",
                members=[
                    _builtin_ref("DIRECT"),
                    _group_ref("select"),
                    _group_ref("auto"),
                ],
            ),
            _group(
                "non_cn",
                "🌍 非中国",
                "select",
                members=[
                    _group_ref("select"),
                    _group_ref("auto"),
                    _group_ref("manual"),
                ],
            ),
            _group(
                "final",
                "🐟 漏网之鱼",
                "select",
                members=[_group_ref("select"), _builtin_ref("DIRECT")],
            ),
        ]
    )
    groups.extend(_region_groups(region_names))
    if include_other_region:
        groups.append(_other_region_group())

    rules: List[Dict[str, Any]] = [
        {
            "rule_set_key": "geosite/private",
            "target": _group_ref("private"),
            "no_resolve": False,
            "enabled": True,
        },
        {
            "rule_set_key": "geoip/private",
            "target": _group_ref("private"),
            "no_resolve": True,
            "enabled": True,
        },
        {
            "rule_set_key": "geosite/category-ads-all",
            "target": _group_ref("ad"),
            "no_resolve": False,
            "enabled": True,
        },
        *_service_rule_rows(modules),
        {
            "rule_set_key": "geosite/geolocation-cn",
            "target": _group_ref("cn"),
            "no_resolve": False,
            "enabled": True,
        },
        {
            "rule_set_key": "geoip/cn",
            "target": _group_ref("cn"),
            "no_resolve": True,
            "enabled": True,
        },
        {
            "rule_set_key": "geosite/geolocation-!cn",
            "target": _group_ref("non_cn"),
            "no_resolve": False,
            "enabled": True,
        },
    ]

    return {
        "groups": groups,
        "rules": rules,
        "match_target": _group_ref("final"),
    }
