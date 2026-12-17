"""Mihomo YAML 输出的安全序列化。

PyYAML 使用 YAML 1.1 风格的数字解析规则，会把 ``short-id: 4711e3``
当作普通字符串，因此默认不添加引号。但 Mihomo 使用更接近 YAML 1.2
的解析器，会把不带小数点的指数写法（以及不带正负号的指数）解释成
浮点数。十六进制 short-id 偶尔会恰好落入这种形式，例如 ``4711e3``
会被读成 ``4711000``，进而触发 ``invalid REALITY short ID``。

这里只给可能的歧义字符串增加引号，普通字符串、整数和布尔值的输出
保持原样。该规则只在序列化时生效，不改变读取订阅时的解析行为。
"""

from __future__ import annotations

import re
from typing import Any

import yaml


class MihomoSafeDumper(yaml.SafeDumper):
    """在 SafeDumper 的基础上把 YAML 1.2 数字样字符串显式加引号。"""


MihomoSafeDumper.yaml_implicit_resolvers = {
    key: list(value)
    for key, value in yaml.SafeDumper.yaml_implicit_resolvers.items()
}
# PyYAML 已识别常见小数和带符号指数；这里补上 YAML 1.2 / go-yaml 还
# 会解释为浮点数的形式，如 4711e3、1.2e3、1e+3、.5e3、-4E-2。
MihomoSafeDumper.add_implicit_resolver(
    "tag:yaml.org,2002:float",
    re.compile(
        r"^(?:[-+]?(?:[0-9][0-9_]*\.?[0-9_]*|\.[0-9][0-9_]*)[eE][-+]?[0-9_]+)$"
    ),
    list("-+0123456789."),
)
# YAML 1.2 允许前导零的十进制整数（例如 09）与 0o 前缀八进制；
# PyYAML 会把它们当字符串而不加引号，这里补充为数字样式强制引用。
MihomoSafeDumper.add_implicit_resolver(
    "tag:yaml.org,2002:int",
    re.compile(r"^(?:[-+]?(?:[0-9][0-9_]*|0o[0-7_]+))$"),
    list("-+0"),
)


def dump_mihomo_yaml(data: Any) -> str:
    """序列化 Mihomo 配置，避免歧义字符串被下游解析成数字。"""

    return yaml.dump(
        data,
        Dumper=MihomoSafeDumper,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=1000,
    )
