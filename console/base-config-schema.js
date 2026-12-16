/**
 * 基础配置页的字段元数据与纯数据解析函数。
 *
 * 这里只描述“界面上有哪些模块和字段”；真正的安全校验、默认值合并与
 * Mihomo YAML 生成全部由后端 subloom_console/base_configs.py 负责。
 */

const field = (path, label, yaml, kind, extra = {}) => ({
  path,
  label,
  yaml,
  kind,
  ...extra,
});

const checkbox = (path, label, yaml, help = "") =>
  field(path, label, yaml, "checkbox", help ? { help } : {});

const number = (path, label, yaml, extra = {}) =>
  field(path, label, yaml, "number", { min: 0, max: 65535, ...extra });

const select = (path, label, yaml, options, extra = {}) =>
  field(path, label, yaml, "select", { options, ...extra });

const text = (path, label, yaml, extra = {}) =>
  field(path, label, yaml, "text", extra);

const lines = (path, label, yaml, extra = {}) =>
  field(path, label, yaml, "lines", { rows: 3, wide: true, ...extra });

export const BASE_CONFIG_MODULES = [
  {
    key: "general",
    title: "常规运行",
    description: "端口、模式、日志、IPv6、连接行为与进程匹配。",
    groups: [
      {
        title: "端口与监听",
        fields: [
          number("general.mixed_port", "混合端口", "mixed-port", {
            min: 1,
            max: 65535,
            help: "同一端口同时支持 HTTP 与 SOCKS5，默认 7890。",
          }),
          number("general.port", "HTTP 代理端口", "port", {
            help: "0 或留空表示不启用。",
          }),
          number("general.socks_port", "SOCKS 代理端口", "socks-port", {
            help: "0 或留空表示不启用。",
          }),
          number("general.redir_port", "Redir 透明代理端口", "redir-port", {
            help: "Linux / macOS 的 redirect 透明代理，仅 TCP。",
          }),
          number("general.tproxy_port", "TProxy 透明代理端口", "tproxy-port", {
            help: "Linux 的 TProxy 透明代理，TCP 与 UDP。",
          }),
          checkbox(
            "general.allow_lan",
            "允许局域网连接",
            "allow-lan",
            "开放代理端口给局域网设备；请配合认证或 LAN 访问控制。",
          ),
          text("general.bind_address", "监听地址", "bind-address", {
            placeholder: "留空使用内核默认（*）",
            help: "例如 127.0.0.1 或 0.0.0.0。",
          }),
        ],
      },
      {
        title: "运行行为",
        fields: [
          select("general.mode", "模式", "mode", [
            ["rule", "rule · 规则"],
            ["global", "global · 全局代理"],
            ["direct", "direct · 全局直连"],
          ]),
          select("general.log_level", "日志级别", "log-level", [
            ["silent", "silent"],
            ["error", "error"],
            ["warning", "warning"],
            ["info", "info"],
            ["debug", "debug"],
          ]),
          checkbox(
            "general.ipv6",
            "启用 IPv6",
            "ipv6",
            "控制内核是否接受 IPv6 流量，与“DNS 解析 IPv6”相互独立。",
          ),
          checkbox("general.unified_delay", "统一延迟测试", "unified-delay"),
          checkbox("general.tcp_concurrent", "TCP 并发连接", "tcp-concurrent"),
          checkbox(
            "general.store_selected",
            "记住已选节点",
            "profile.store-selected",
          ),
          checkbox(
            "general.store_fake_ip",
            "缓存 fake-ip 映射",
            "profile.store-fake-ip",
          ),
        ],
      },
      {
        title: "连接、网卡与进程匹配",
        fields: [
          text("general.interface_name", "出站接口", "interface-name", {
            placeholder: "例如 en0 / eth0；留空自动检测",
            help: "多网卡、多出口或 VPN 环境可显式指定出站接口。",
          }),
          number("general.routing_mark", "路由标记", "routing-mark", {
            max: 4294967295,
            placeholder: "0 表示不设置",
            help: "Linux 出站连接的默认 fwmark。",
          }),
          select("general.find_process_mode", "进程匹配模式", "find-process-mode", [
            ["strict", "strict · 按需开启"],
            ["always", "always · 始终开启"],
            ["off", "off · 关闭"],
          ], {
            help: "strict 由内核按规则自动决定；路由器上可设为 off 降低开销。",
          }),
          number("general.keep_alive_idle", "TCP Keep Alive 空闲时间（秒）", "keep-alive-idle", {
            max: 86400,
            placeholder: "0 使用内核默认",
          }),
          number(
            "general.keep_alive_interval",
            "TCP Keep Alive 间隔（秒）",
            "keep-alive-interval",
            { max: 86400, placeholder: "0 使用内核默认" },
          ),
          checkbox("general.disable_keep_alive", "禁用 TCP Keep Alive", "disable-keep-alive"),
          checkbox("general.inbound_tfo", "入站 TCP Fast Open", "inbound-tfo"),
          checkbox("general.inbound_mptcp", "入站 MPTCP", "inbound-mptcp"),
        ],
      },
    ],
  },
  {
    key: "auth",
    title: "认证与局域网访问控制",
    description: "为 HTTP / SOCKS / mixed 代理端口增加认证与来源 IP 限制。",
    defaultCollapsed: true,
    groups: [
      {
        fields: [
          lines("general.authentication", "代理认证账号", "authentication", {
            rows: 3,
            placeholder: "每行一个 user:password",
            help: "仅作用于 HTTP / SOCKS / mixed 代理端口，不影响 API 或透明代理。",
          }),
          lines("general.skip_auth_prefixes", "免认证 IP 段", "skip-auth-prefixes", {
            rows: 2,
            placeholder: "每行一个 CIDR，例如 127.0.0.0/8",
          }),
          lines("general.lan_allowed_ips", "LAN 允许网段", "lan-allowed-ips", {
            rows: 2,
            placeholder: "留空使用内核默认 0.0.0.0/0 与 ::/0",
            help: "非空时只有命中的来源网段可以使用局域网代理。",
          }),
          lines("general.lan_disallowed_ips", "LAN 禁止网段", "lan-disallowed-ips", {
            rows: 2,
            placeholder: "每行一个 CIDR；黑名单优先于白名单",
          }),
        ],
      },
    ],
  },
  {
    key: "dns",
    title: "DNS",
    description: "域名解析、fake-ip、fallback 与上游 DNS 策略。",
    enablePath: "dns.enable",
    enableLabel: "启用 DNS",
    groups: [
      {
        title: "解析行为",
        fields: [
          select("dns.enhanced_mode", "DNS 模式", "enhanced-mode", [
            ["fake-ip", "fake-ip"],
            ["redir-host", "redir-host"],
          ]),
          checkbox("dns.ipv6", "解析 IPv6（AAAA）", "dns.ipv6", "关闭时会返回空的 AAAA 应答。"),
          number("dns.ipv6_timeout", "IPv6 解析超时（毫秒）", "ipv6-timeout", {
            max: 60000,
            help: "默认 100 毫秒。",
          }),
          checkbox("dns.prefer_h3", "DoH 优先使用 HTTP/3", "prefer-h3"),
          checkbox("dns.use_hosts", "使用配置中的 hosts", "use-hosts"),
          checkbox("dns.use_system_hosts", "使用系统 hosts", "use-system-hosts"),
          checkbox(
            "dns.respect_rules",
            "DNS 连接遵守路由规则",
            "respect-rules",
            "通常需要配置 proxy-server-nameserver；不建议与 prefer-h3 一起开启。",
          ),
        ],
      },
      {
        title: "fake-ip",
        fields: [
          text("dns.fake_ip_range", "fake-ip IPv4 范围", "fake-ip-range", {
            placeholder: "198.18.0.1/16",
          }),
          text("dns.fake_ip_range6", "fake-ip IPv6 范围", "fake-ip-range6", {
            placeholder: "留空不启用，例如 fdfe:dcba:9876::1/64",
          }),
          select("dns.fake_ip_filter_mode", "fake-ip 过滤模式", "fake-ip-filter-mode", [
            ["blacklist", "blacklist · 黑名单"],
            ["whitelist", "whitelist · 白名单"],
            ["rule", "rule · 规则模式"],
          ]),
          number("dns.fake_ip_ttl", "fake-ip TTL", "fake-ip-ttl", {
            min: 1,
            max: 86400,
          }),
          checkbox(
            "dns.fake_ip_disable_mapping",
            "禁用 fake-ip 映射",
            "fake-ip-disable-mapping",
          ),
          lines("dns.fake_ip_filter", "fake-ip 过滤列表", "fake-ip-filter", {
            rows: 4,
            placeholder: "每行一个域名或通配符；rule 模式填写路由规则",
            help: "留空时不会写入配置，内核会使用自带默认过滤列表（含 Windows 联网检测域名）。",
          }),
        ],
      },
      {
        title: "上游 DNS",
        fields: [
          lines("dns.default_nameserver", "默认 DNS（bootstrap）", "default-nameserver", {
            rows: 2,
            placeholder: "每行一个纯 IP，例如 223.5.5.5",
            help: "仅用于解析 DoH / DoT 服务器的域名，必须为 IP。",
          }),
          lines("dns.nameserver", "上游 DNS", "nameserver", {
            rows: 3,
            placeholder: "每行一个，例如 https://dns.alidns.com/dns-query",
          }),
          lines("dns.fallback", "备用 DNS", "fallback", {
            rows: 2,
            placeholder: "每行一个备用 DNS 服务器",
          }),
          lines(
            "dns.proxy_server_nameserver",
            "代理节点域名 DNS",
            "proxy-server-nameserver",
            {
              rows: 2,
              placeholder: "仅用于解析代理节点服务器域名",
            },
          ),
          lines("dns.direct_nameserver", "直连域名 DNS", "direct-nameserver", {
            rows: 2,
            placeholder: "每行一个；可填写 system",
          }),
          checkbox(
            "dns.direct_nameserver_follow_policy",
            "直连 DNS 同时遵循 nameserver-policy",
            "direct-nameserver-follow-policy",
          ),
          field(
            "dns.nameserver_policy",
            "DNS 例外",
            "nameserver-policy",
            "policy",
            {
              rows: 3,
              wide: true,
              placeholder: "example.com=1.1.1.1,https://dns.example/dns-query",
              help: "每行一条：域名=DNS1,DNS2。域名可写通配符或规则集匹配。",
            },
          ),
          field(
            "dns.proxy_server_nameserver_policy",
            "代理节点 DNS 例外",
            "proxy-server-nameserver-policy",
            "policy",
            {
              rows: 3,
              wide: true,
              placeholder: "+.proxy.example=tls://1.1.1.1:853",
              help: "每行一条：域名=DNS1,DNS2；会与订阅自动带入的例外合并并检查冲突。",
            },
          ),
        ],
      },
      {
        title: "fallback 过滤",
        fields: [
          checkbox("dns.fallback_filter.geoip", "按 GeoIP 过滤", "fallback-filter.geoip"),
          text("dns.fallback_filter.geoip_code", "GeoIP 国家代码", "fallback-filter.geoip-code", {
            placeholder: "CN",
          }),
          lines("dns.fallback_filter.ipcidr", "IP 段", "fallback-filter.ipcidr", {
            rows: 2,
            placeholder: "每行一个 CIDR",
          }),
          lines("dns.fallback_filter.domain", "域名", "fallback-filter.domain", {
            rows: 2,
            placeholder: "每行一个域名或通配符，例如 +.google.com",
          }),
          lines("dns.fallback_filter.geosite", "GeoSite 分类", "fallback-filter.geosite", {
            rows: 2,
            placeholder: "旧字段，建议改用 nameserver-policy",
          }),
          checkbox(
            "dns.fallback_lazy_query",
            "fallback 延迟查询",
            "fallback-lazy-query",
            "默认先只查询 nameserver，只有结果需要时再查询 fallback。",
          ),
        ],
      },
      {
        title: "缓存与独立 DNS 监听",
        fields: [
          text("dns.listen", "DNS 监听地址", "listen", {
            placeholder: "默认留空，不监听；例如 127.0.0.1:1053",
            wide: true,
            help: "独立的 UDP/TCP DNS 服务，供其他程序或设备把内核当 DNS 查询；普通代理和 TUN 不需要开启。",
          }),
          number("dns.listen_routing_mark", "DNS 监听路由标记", "listen-routing-mark", {
            max: 4294967295,
            placeholder: "0 表示不设置",
            help: "仅 Linux 且配置了上面的 DNS 监听地址时用于策略路由。",
          }),
          select("dns.cache_algorithm", "缓存算法", "cache-algorithm", [
            ["", "内核默认（lru）"],
            ["arc", "arc · 自适应替换缓存"],
            ["lru", "lru · 最近最少使用"],
          ]),
          number("dns.cache_max_size", "缓存最大条数", "cache-max-size", {
            max: 100000000,
            placeholder: "0 等价于内核默认 4096",
            help: "按 resolver 分别计，单位是缓存条目而不是字节；0 会被内核视为 4096，不是无上限。",
          }),
        ],
      },
    ],
  },
  {
    key: "tun",
    title: "Tun 虚拟网卡",
    description: "虚拟网卡接管流量；默认关闭，启用通常需要管理员或 root 权限。",
    enablePath: "tun.enable",
    enableLabel: "启用 Tun",
    groups: [
      {
        title: "基础与路由",
        fields: [
          select("tun.stack", "协议栈", "stack", [
            ["system", "system"],
            ["gvisor", "gvisor"],
            ["mixed", "mixed"],
            ["mips", "mips"],
          ]),
          text("tun.device", "设备名", "device", {
            placeholder: "例如 utun0；留空自动创建",
          }),
          select("tun.dns_mode", "系统 DNS 配置方式", "dns-mode", [
            ["", "内核默认（旧行为）"],
            ["disabled", "disabled · 不设置"],
            ["native", "native · 设置系统 DNS"],
            ["hijack", "hijack · 设置并劫持 DNS"],
          ], {
            help: "hijack 在 Windows 需要 strict-route，在 Linux 需要 auto-redirect。",
          }),
          number("tun.mtu", "MTU", "mtu", { min: 576, max: 65535 }),
          checkbox("tun.auto_route", "自动路由", "auto-route"),
          checkbox(
            "tun.auto_detect_interface",
            "自动检测出站接口",
            "auto-detect-interface",
          ),
          checkbox("tun.strict_route", "严格路由", "strict-route"),
          lines("tun.dns_hijack", "DNS 劫持目标", "dns-hijack", {
            rows: 2,
            placeholder: "每行一个，例如 any:53",
          }),
        ],
      },
      {
        title: "透明重定向与路由表",
        fields: [
          checkbox(
            "tun.auto_redirect",
            "自动重定向（Linux）",
            "auto-redirect",
            "使用 nftables 将流量导入 TUN；与独立 TProxy 冲突。",
          ),
          number("tun.auto_redirect_input_mark", "自动重定向入站标记", "auto-redirect-input-mark", {
            max: 4294967295,
            placeholder: "0 使用内核默认",
          }),
          number("tun.auto_redirect_output_mark", "自动重定向出站标记", "auto-redirect-output-mark", {
            max: 4294967295,
            placeholder: "0 使用内核默认",
          }),
          number(
            "tun.auto_redirect_iproute2_fallback_rule_index",
            "iproute2 回退规则起始索引",
            "auto-redirect-iproute2-fallback-rule-index",
            { max: 2147483647, placeholder: "0 使用内核默认" },
          ),
          number("tun.iproute2_table_index", "iproute2 路由表索引", "iproute2-table-index", {
            max: 2147483647,
            placeholder: "0 使用内核默认（2022）",
          }),
          number("tun.iproute2_rule_index", "iproute2 规则起始索引", "iproute2-rule-index", {
            max: 2147483647,
            placeholder: "0 使用内核默认（9000）",
          }),
          lines("tun.route_address", "自定义路由网段", "route-address", {
            rows: 2,
            placeholder: "每行一个 CIDR",
          }),
          lines("tun.route_exclude_address", "排除路由网段", "route-exclude-address", {
            rows: 2,
            placeholder: "每行一个 CIDR",
          }),
          lines("tun.route_address_set", "路由地址集合", "route-address-set", {
            rows: 2,
            placeholder: "每行一个规则集名称（仅 Linux，需要 nftables）",
          }),
          lines("tun.route_exclude_address_set", "排除路由地址集合", "route-exclude-address-set", {
            rows: 2,
            placeholder: "每行一个规则集名称",
          }),
          lines("tun.include_interface", "包含的接口", "include-interface", {
            rows: 2,
            placeholder: "与 exclude-interface 互斥",
          }),
          lines("tun.exclude_interface", "排除的接口", "exclude-interface", {
            rows: 2,
            placeholder: "与 include-interface 互斥",
          }),
        ],
      },
      {
        title: "地址与回环",
        fields: [
          lines("tun.inet6_address", "指定 IPv6 地址", "inet6-address", {
            rows: 2,
            placeholder: "每行一个 IPv6 CIDR，例如 fdfe:dcba:9876::1/126",
            help: "需要同时开启顶层 ipv6。部分系统还需 SKIP_SYSTEM_IPV6_CHECK=1。",
          }),
          lines("tun.loopback_address", "回环地址", "loopback-address", {
            rows: 2,
            placeholder: "每行一个 IP 地址",
          }),
        ],
      },
      {
        title: "流量过滤（UID / 端口 / 接口 / Android / MAC）",
        fields: [
          lines("tun.include_uid", "包含的 UID", "include-uid", {
            rows: 2,
            placeholder: "每行一个数字 UID",
          }),
          lines("tun.include_uid_range", "包含的 UID 范围", "include-uid-range", {
            rows: 2,
            placeholder: "每行一个范围，例如 1000:9999",
          }),
          lines("tun.exclude_uid", "排除的 UID", "exclude-uid", {
            rows: 2,
            placeholder: "每行一个数字 UID",
          }),
          lines("tun.exclude_uid_range", "排除的 UID 范围", "exclude-uid-range", {
            rows: 2,
            placeholder: "每行一个范围，例如 1000:9999",
          }),
          lines("tun.exclude_src_port", "排除的源端口", "exclude-src-port", {
            rows: 2,
            placeholder: "每行一个端口",
          }),
          lines("tun.exclude_src_port_range", "排除的源端口范围", "exclude-src-port-range", {
            rows: 2,
            placeholder: "每行一个范围，例如 1000:2000",
          }),
          lines("tun.exclude_dst_port", "排除的目标端口", "exclude-dst-port", {
            rows: 2,
            placeholder: "每行一个端口",
          }),
          lines("tun.exclude_dst_port_range", "排除的目标端口范围", "exclude-dst-port-range", {
            rows: 2,
            placeholder: "每行一个范围，例如 1000:2000",
          }),
          lines("tun.include_android_user", "包含的 Android 用户", "include-android-user", {
            rows: 2,
            placeholder: "每行一个用户 ID，例如 0、10、999",
          }),
          lines("tun.include_package", "包含的 Android 包名", "include-package", {
            rows: 2,
            placeholder: "每行一个包名",
          }),
          lines("tun.exclude_package", "排除的 Android 包名", "exclude-package", {
            rows: 2,
            placeholder: "每行一个包名",
          }),
          lines("tun.include_mac_address", "包含的 MAC 地址", "include-mac-address", {
            rows: 2,
            placeholder: "每行一个 MAC，例如 00:11:22:33:44:55",
          }),
          lines("tun.exclude_mac_address", "排除的 MAC 地址", "exclude-mac-address", {
            rows: 2,
            placeholder: "每行一个 MAC",
          }),
        ],
      },
      {
        title: "性能与超时",
        fields: [
          checkbox("tun.gso", "启用 GSO（Linux）", "gso"),
          number("tun.gso_max_size", "GSO 分片最大长度", "gso-max-size", {
            max: 4294967295,
            placeholder: "0 使用内核默认",
          }),
          checkbox(
            "tun.endpoint_independent_nat",
            "端点无关 NAT",
            "endpoint-independent-nat",
            "可能略降低性能，只在需要时开启。",
          ),
          number("tun.udp_timeout", "UDP NAT 超时（秒）", "udp-timeout", {
            max: 2147483647,
            placeholder: "0 使用内核默认（300）",
          }),
          number("tun.icmp_timeout", "ICMP 超时（秒）", "icmp-timeout", {
            max: 2147483647,
            placeholder: "0 使用内核默认",
          }),
          checkbox(
            "tun.disable_icmp_forwarding",
            "禁用 ICMP 转发",
            "disable-icmp-forwarding",
          ),
          select("tun.congestion_controller", "TCP 拥塞控制算法", "congestion-controller", [
            ["", "内核默认（cubic）"],
            ["cubic", "cubic"],
            ["reno", "reno"],
            ["bbr", "bbr"],
            ["bbr3", "bbr3"],
          ], { help: "仅在 stack 为 mips 时生效。" }),
          number("tun.file_descriptor", "文件描述符", "file-descriptor", {
            max: 1048576,
            placeholder: "0 使用内核默认",
          }),
        ],
      },
      {
        title: "旧版路由字段与平台专用",
        fields: [
          lines("tun.inet4_route_address", "旧版 IPv4 路由网段", "inet4-route-address", {
            rows: 2,
            placeholder: "即将废弃，建议使用 route-address",
          }),
          lines("tun.inet6_route_address", "旧版 IPv6 路由网段", "inet6-route-address", {
            rows: 2,
            placeholder: "即将废弃，建议使用 route-address",
          }),
          lines(
            "tun.inet4_route_exclude_address",
            "旧版 IPv4 排除路由网段",
            "inet4-route-exclude-address",
            { rows: 2, placeholder: "即将废弃，建议使用 route-exclude-address" },
          ),
          lines(
            "tun.inet6_route_exclude_address",
            "旧版 IPv6 排除路由网段",
            "inet6-route-exclude-address",
            { rows: 2, placeholder: "即将废弃，建议使用 route-exclude-address" },
          ),
          checkbox("tun.recvmsgx", "macOS recvmsgx", "recvmsgx"),
          checkbox("tun.sendmsgx", "macOS sendmsgx", "sendmsgx"),
          number("tun.processors_per_channel", "GVisor 每通道处理器数", "processors-per-channel", {
            max: 256,
            placeholder: "0 使用内核默认",
            help: "未公开的高级调优项，仅在明确知道影响时设置。",
          }),
        ],
      },
    ],
  },
  {
    key: "sniffer",
    title: "Sniffer 域名嗅探",
    description: "从 HTTP / TLS / QUIC 连接中嗅探域名，让域名分流对纯 IP 连接也生效。",
    enablePath: "sniffer.enable",
    enableLabel: "启用 Sniffer",
    groups: [
      {
        title: "通用行为",
        fields: [
          checkbox(
            "sniffer.force_dns_mapping",
            "强制嗅探 redir-host 流量",
            "force-dns-mapping",
          ),
          checkbox("sniffer.parse_pure_ip", "嗅探纯 IP 流量", "parse-pure-ip"),
          checkbox(
            "sniffer.override_destination",
            "使用嗅探域名覆盖目标",
            "override-destination",
            "这是全局默认值，各协议可以单独覆盖。",
          ),
          lines("sniffer.force_domain", "强制嗅探的域名", "force-domain", {
            rows: 2,
            placeholder: "每行一个域名或通配符",
          }),
          lines("sniffer.skip_domain", "跳过嗅探的域名", "skip-domain", {
            rows: 2,
            placeholder: "每行一个，例如 Mijia Cloud 或 +.push.apple.com",
          }),
          lines("sniffer.skip_src_address", "跳过嗅探的源地址", "skip-src-address", {
            rows: 2,
            placeholder: "每行一个 CIDR",
          }),
          lines("sniffer.skip_dst_address", "跳过嗅探的目标地址", "skip-dst-address", {
            rows: 2,
            placeholder: "每行一个 CIDR",
          }),
        ],
      },
      {
        title: "HTTP 嗅探",
        fields: [
          checkbox("sniffer.sniff_http", "启用 HTTP 嗅探", "sniff.HTTP.ports"),
          field("sniffer.http_ports", "HTTP 端口", "sniff.HTTP.ports", "ports", {
            placeholder: "80, 8080-8880",
            help: "用逗号、空格或换行分隔，支持端口范围。",
          }),
          select(
            "sniffer.http_override_destination",
            "HTTP 覆盖目标",
            "sniff.HTTP.override-destination",
            [
              ["", "继承全局 override-destination"],
              ["true", "true · 覆盖目标"],
              ["false", "false · 不覆盖目标"],
            ],
          ),
        ],
      },
      {
        title: "TLS 嗅探",
        fields: [
          checkbox("sniffer.sniff_tls", "启用 TLS 嗅探", "sniff.TLS.ports"),
          field("sniffer.tls_ports", "TLS 端口", "sniff.TLS.ports", "ports", {
            placeholder: "443, 8443",
            help: "用逗号、空格或换行分隔，支持端口范围。",
          }),
          select(
            "sniffer.tls_override_destination",
            "TLS 覆盖目标",
            "sniff.TLS.override-destination",
            [
              ["", "继承全局 override-destination"],
              ["true", "true · 覆盖目标"],
              ["false", "false · 不覆盖目标"],
            ],
          ),
        ],
      },
      {
        title: "QUIC 嗅探",
        fields: [
          checkbox("sniffer.sniff_quic", "启用 QUIC 嗅探", "sniff.QUIC.ports"),
          field("sniffer.quic_ports", "QUIC 端口", "sniff.QUIC.ports", "ports", {
            placeholder: "443, 8443",
            help: "用逗号、空格或换行分隔，支持端口范围。",
          }),
          select(
            "sniffer.quic_override_destination",
            "QUIC 覆盖目标",
            "sniff.QUIC.override-destination",
            [
              ["", "继承全局 override-destination"],
              ["true", "true · 覆盖目标"],
              ["false", "false · 不覆盖目标"],
            ],
          ),
        ],
      },
      {
        title: "旧版兼容字段（建议留空）",
        fields: [
          lines("sniffer.sniffing", "旧版 sniffing 协议列表", "sniffing", {
            rows: 2,
            placeholder: "每行一个协议，例如 HTTP、TLS、QUIC",
            help: "旧写法；优先使用上面的协议嗅探配置。",
          }),
          field("sniffer.port_whitelist", "旧版端口白名单", "port-whitelist", "ports", {
            placeholder: "例如 80, 443, 8080-8880",
            help: "旧写法；优先使用各协议的 ports 字段。",
          }),
        ],
      },
    ],
  },
  {
    key: "geo",
    title: "GEO 数据与外部下载",
    description: "GEOIP / GEOSITE 数据的加载方式、更新与自定义下载源。",
    defaultCollapsed: true,
    groups: [
      {
        fields: [
          checkbox(
            "general.geodata_mode",
            "使用 DAT 格式 GEO 数据",
            "geodata-mode",
            "true 使用 geoip.dat / geosite.dat；false 使用 mmdb。",
          ),
          select("general.geodata_loader", "GEO 加载模式", "geodata-loader", [
            ["memconservative", "memconservative · 省内存"],
            ["standard", "standard · 标准"],
          ]),
          text("general.geosite_matcher", "GeoSite 匹配器", "geosite-matcher", {
            placeholder: "留空使用内核默认",
          }),
          checkbox("general.geo_auto_update", "自动更新 GEO 数据", "geo-auto-update"),
          number("general.geo_update_interval", "GEO 更新间隔（小时）", "geo-update-interval", {
            min: 1,
            max: 8760,
          }),
          text("general.geox_url.geoip", "GEOIP 数据地址", "geox-url.geoip", {
            placeholder: "留空使用内核默认；可填写镜像地址",
            wide: true,
          }),
          text("general.geox_url.geosite", "GEOSITE 数据地址", "geox-url.geosite", {
            placeholder: "留空使用内核默认；可填写镜像地址",
            wide: true,
          }),
          text("general.geox_url.mmdb", "MMDB 数据地址", "geox-url.mmdb", {
            placeholder: "留空使用内核默认",
            wide: true,
          }),
          text("general.geox_url.asn", "ASN 数据地址", "geox-url.asn", {
            placeholder: "留空使用内核默认",
            wide: true,
          }),
          text("general.global_ua", "全局下载 User-Agent", "global-ua", {
            placeholder: "留空使用内核默认（clash.meta/版本号）",
            wide: true,
          }),
          checkbox(
            "general.etag_support",
            "支持 ETag 下载缓存",
            "etag-support",
            "减少重复下载未变化的规则与数据。",
          ),
        ],
      },
    ],
  },
  {
    key: "controller",
    title: "外部控制器与面板",
    description: "RESTful API、Web 面板与 CORS；留空地址时不启用。",
    defaultCollapsed: true,
    groups: [
      {
        title: "控制器",
        fields: [
          text("controller.external_controller", "API 监听地址", "external-controller", {
            placeholder: "例如 127.0.0.1:9090；留空不启用",
            wide: true,
          }),
          text("controller.secret", "API 密钥", "secret", {
            placeholder: "建议设置；未设置时不要暴露到不可信网络",
            wide: true,
          }),
          text("controller.external_controller_tls", "HTTPS API 监听地址", "external-controller-tls", {
            placeholder: "需要同时配置 tls 模块的证书和私钥",
            wide: true,
          }),
          text(
            "controller.external_controller_unix",
            "Unix Socket API 路径",
            "external-controller-unix",
            { placeholder: "例如 mihomo.sock；Unix socket 不校验 secret" },
          ),
          text(
            "controller.external_controller_pipe",
            "Windows Named Pipe API 路径",
            "external-controller-pipe",
            { placeholder: "例如 \\\\.\\pipe\\mihomo；named pipe 不校验 secret" },
          ),
          number("controller.external_controller_routing_mark", "API 监听路由标记", "external-controller-routing-mark", {
            max: 4294967295,
            placeholder: "0 表示不设置（Windows 无用）",
          }),
          lines("controller.external_controller_cors.allow_origins", "允许的 CORS 来源", "external-controller-cors.allow-origins", {
            rows: 2,
            placeholder: "每行一个来源；* 表示全部来源",
            help: "留空时使用内核默认（*，允许全部来源）；如无跨域需求可保留默认。",
          }),
          checkbox(
            "controller.external_controller_cors.allow_private_network",
            "允许私有网络访问 API",
            "external-controller-cors.allow-private-network",
          ),
        ],
      },
      {
        title: "面板与 DoH",
        fields: [
          text("controller.external_ui", "外部界面目录", "external-ui", {
            placeholder: "面板静态文件目录的绝对路径或相对工作目录路径",
            wide: true,
          }),
          text("controller.external_ui_url", "外部界面下载地址", "external-ui-url", {
            placeholder: "留空使用内核默认",
            wide: true,
          }),
          text("controller.external_ui_name", "外部界面目录名", "external-ui-name", {
            placeholder: "例如 xd；合并到 external-ui/xd",
          }),
          text("controller.external_doh_server", "外部 DoH 服务路径", "external-doh-server", {
            placeholder: "例如 /dns-query；留空不启用",
          }),
        ],
      },
    ],
  },
  {
    key: "hosts",
    title: "Hosts 静态域名映射",
    description: "把域名直接映射到一个或多个目标地址；留空不使用。",
    defaultCollapsed: true,
    groups: [
      {
        fields: [
          field("hosts", "Hosts 映射", "hosts", "hosts", {
            rows: 5,
            wide: true,
            placeholder: "example.com=1.2.3.4\nexample.org=1.2.3.4, 5.6.7.8",
            help: "每行一条 domain=value；多个值用逗号分隔。支持通配符和 CNAME。",
          }),
        ],
      },
    ],
  },
  {
    key: "ntp",
    title: "NTP 时间同步",
    description: "由内核同步时间；默认关闭，通常操作系统自身已经校时。",
    enablePath: "ntp.enable",
    enableLabel: "启用 NTP",
    defaultCollapsed: true,
    groups: [
      {
        fields: [
          text("ntp.server", "NTP 服务器", "server", {
            placeholder: "time.apple.com",
          }),
          number("ntp.port", "NTP 端口", "port", { min: 1, max: 65535 }),
          number("ntp.interval", "同步间隔（分钟）", "interval", { min: 1, max: 8760 }),
          text("ntp.dialer_proxy", "指定代理/接口", "dialer-proxy", {
            placeholder: "默认 DIRECT；可填写代理名或接口名",
          }),
          checkbox(
            "ntp.write_to_system",
            "写入系统时间",
            "write-to-system",
            "需要管理员权限；普通用户可不开启。",
          ),
        ],
      },
    ],
  },
  {
    key: "experimental",
    title: "Experimental 实验性选项",
    description: "QUIC / IP4P 兼容性开关与全局 TLS 指纹列表。",
    defaultCollapsed: true,
    groups: [
      {
        fields: [
          lines("experimental.fingerprints", "全局 TLS 指纹列表", "fingerprints", {
            rows: 2,
            placeholder: "每行一个指纹名称；通常建议在节点上单独设置",
          }),
          checkbox("experimental.quic_go_disable_gso", "禁用 QUIC GSO", "quic-go-disable-gso"),
          checkbox("experimental.quic_go_disable_ecn", "禁用 QUIC ECN", "quic-go-disable-ecn", "内核源码默认启用此项。"),
          checkbox("experimental.dialer_ip4p_convert", "启用 IP4P 地址转换", "dialer-ip4p-convert"),
        ],
      },
    ],
  },
  {
    key: "tls",
    title: "TLS 证书（API / 控制器）",
    description: "为 HTTPS API 或 TLS 入站服务提供证书；与节点出站 TLS 不同。",
    defaultCollapsed: true,
    groups: [
      {
        fields: [
          field("tls.certificate", "证书", "certificate", "textarea", {
            rows: 3,
            wide: true,
            placeholder: "PEM 证书内容或证书文件路径",
          }),
          field("tls.private_key", "私钥", "private-key", "textarea", {
            rows: 3,
            wide: true,
            placeholder: "PEM 私钥内容或私钥文件路径",
          }),
          text("tls.client_auth_type", "客户端认证类型", "client-auth-type", {
            placeholder: "例如 RequireAndVerifyClientCert",
          }),
          field("tls.client_auth_cert", "客户端认证证书", "client-auth-cert", "textarea", {
            rows: 2,
            wide: true,
            placeholder: "PEM 证书内容或证书文件路径",
          }),
          field("tls.ech_key", "ECH 密钥", "ech-key", "textarea", {
            rows: 3,
            wide: true,
            placeholder: "-----BEGIN ECH KEYS-----",
          }),
          lines("tls.custom_trust_cert", "自定义信任证书", "custom-certifactes", {
            rows: 2,
            placeholder: "每行一个证书文件路径",
            help: "官方源码 YAML 键名拼写为 custom-certifactes，此处按原样输出。",
          }),
        ],
      },
    ],
  },
  {
    key: "iptables",
    title: "IPtables",
    description: "Linux 透明代理 / TUN 场景的 iptables 辅助配置。",
    enablePath: "iptables.enable",
    enableLabel: "启用 IPtables",
    defaultCollapsed: true,
    groups: [
      {
        fields: [
          text("iptables.inbound_interface", "入站接口", "inbound-interface", {
            placeholder: "lo",
          }),
          lines("iptables.bypass", "绕过网段", "bypass", {
            rows: 2,
            placeholder: "每行一个 CIDR",
          }),
          checkbox("iptables.dns_redirect", "重定向 DNS", "dns-redirect"),
        ],
      },
    ],
  },
  {
    key: "advanced",
    title: "高级入站与扩展",
    description: "服务端入站、流量隧道、子规则与 Android 旧字段；使用 YAML/JSON 文本编辑。",
    defaultCollapsed: true,
    groups: [
      {
        title: "服务端入站与隧道",
        fields: [
          text("advanced.ss_config", "Shadowsocks 入站配置", "ss-config", {
            placeholder: "ss-config 文件路径；留空不启用",
            wide: true,
          }),
          text("advanced.vmess_config", "VMess 入站配置", "vmess-config", {
            placeholder: "vmess-config 文件路径；留空不启用",
            wide: true,
          }),
          field("advanced.tuic_server", "TUIC 服务端", "tuic-server", "yaml", {
            expected: "object",
            rows: 6,
            wide: true,
            help: "YAML/JSON 对象；例如 enable、listen、certificate、private-key 等字段。",
          }),
          field("advanced.listeners", "Listeners 入站监听器", "listeners", "yaml", {
            expected: "array",
            rows: 6,
            wide: true,
            help: "YAML 数组；支持 http、socks、mixed、ss、vmess、tuic 等入站对象。",
          }),
          field("advanced.tunnels", "Tunnels 流量隧道", "tunnels", "yaml", {
            expected: "array",
            rows: 5,
            wide: true,
            help: "YAML 数组；每项包含 network、address、target、proxy 等字段。",
          }),
          field("advanced.sub_rules", "Sub-rules 子规则", "sub-rules", "yaml", {
            expected: "object",
            rows: 5,
            wide: true,
            help: "YAML/JSON 对象：子规则名称 → 规则字符串数组。",
          }),
          text("advanced.global_client_fingerprint", "全局客户端指纹（旧字段）", "global-client-fingerprint", {
            placeholder: "官方已标记弃用；建议直接在节点上设置 client-fingerprint",
            wide: true,
          }),
        ],
      },
      {
        title: "Clash for Android（旧字段）",
        fields: [
          checkbox(
            "advanced.clash_for_android.append_system_dns",
            "追加系统 DNS",
            "clash-for-android.append-system-dns",
          ),
          text(
            "advanced.clash_for_android.ui_subtitle_pattern",
            "界面副标题格式",
            "clash-for-android.ui-subtitle-pattern",
            { placeholder: "例如 {name} · {protocol}" },
          ),
        ],
      },
    ],
  },
];

export function baseConfigModuleFields(module) {
  return (module.groups || []).flatMap((group) => group.fields || []);
}

export function baseConfigAllFields() {
  return BASE_CONFIG_MODULES.flatMap((module) => {
    const fields = baseConfigModuleFields(module);
    if (module.enablePath) {
      return [
        ...fields,
        {
          path: module.enablePath,
          label: module.enableLabel || "启用",
          yaml: module.enablePath,
          kind: "checkbox",
          moduleInternal: true,
        },
      ];
    }
    return fields;
  });
}

export function baseConfigGetPath(source, path) {
  return String(path)
    .split(".")
    .reduce(
      (value, key) => (value === null || value === undefined ? undefined : value[key]),
      source,
    );
}

export function baseConfigSetPath(target, path, value) {
  const parts = String(path).split(".");
  let cursor = target;
  parts.forEach((part, index) => {
    if (index === parts.length - 1) {
      cursor[part] = value;
      return;
    }
    if (!cursor[part] || typeof cursor[part] !== "object" || Array.isArray(cursor[part])) {
      cursor[part] = {};
    }
    cursor = cursor[part];
  });
}

export function splitBaseConfigLines(value) {
  return String(value ?? "")
    .split(/\r?\n/)
    .map((item) => item.trim())
    .filter(Boolean);
}

export function splitBaseConfigPortTokens(value) {
  return String(value ?? "")
    .split(/[\s,，]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

export function parseBaseConfigPolicyMap(value) {
  const result = {};
  for (const rawLine of String(value ?? "").split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line) {
      continue;
    }
    const equals = line.indexOf("=");
    if (equals < 1) {
      throw new Error("DNS 例外每行格式应为：域名=DNS1,DNS2");
    }
    const domain = line.slice(0, equals).trim();
    const servers = line
      .slice(equals + 1)
      .split(/[,，]/)
      .map((item) => item.trim())
      .filter(Boolean);
    if (!domain || !servers.length) {
      throw new Error("DNS 例外每行格式应为：域名=DNS1,DNS2");
    }
    result[domain] = servers;
  }
  return result;
}

export function serializeBaseConfigPolicyMap(value) {
  return Object.entries(value || {})
    .map(([domain, servers]) => {
      const values = Array.isArray(servers) ? servers : [servers];
      return `${domain}=${values.join(",")}`;
    })
    .join("\n");
}

export function parseBaseConfigHostsMap(value) {
  const result = {};
  for (const rawLine of String(value ?? "").split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line) {
      continue;
    }
    const equals = line.indexOf("=");
    if (equals < 1) {
      throw new Error("hosts 每行格式应为：域名=IP 或域名=IP1,IP2");
    }
    const domain = line.slice(0, equals).trim();
    const targets = line
      .slice(equals + 1)
      .split(/[,，]/)
      .map((item) => item.trim())
      .filter(Boolean);
    if (!domain || !targets.length) {
      throw new Error("hosts 每行格式应为：域名=IP 或域名=IP1,IP2");
    }
    result[domain] = targets.length === 1 ? targets[0] : targets;
  }
  return result;
}

export function serializeBaseConfigHostsMap(value) {
  return Object.entries(value || {})
    .map(([domain, targets]) => {
      const values = Array.isArray(targets) ? targets : [targets];
      return `${domain}=${values.join(", ")}`;
    })
    .join("\n");
}
