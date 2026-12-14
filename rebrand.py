#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LucaDesk 品牌化脚本 —— 对一份 RustDesk 1.5.5 源码执行"改名换图标 + 私有服务器预置"。

用法：
    python rebrand.py <rustdesk源码根目录> [品牌名] [私有ID服务器域名]

例：
    python rebrand.py . LucaDesk                        # 只改品牌，服务器保持官方兜底
    python rebrand.py . LucaDesk rd.your-nas.com:21116  # 品牌 + 预置私有中继域名

原理：
  RustDesk 的应用名是编译期常量（hbb_common::config::APP_NAME），
  Flutter 窗口标题、关于页、系统托盘、协议 scheme 都从它派生。
  顶栏还有一处硬编码 "RustDesk" 需要单独替换。
  服务器默认取 RENDEZVOUS_SERVERS 常量，可用第 3 个参数预置为自有服务器。

改动清单（全部经官方 1.5.5 源码核对，可重复运行、幂等）：
  1. libs/hbb_common/src/config.rs : APP_NAME / ORG / RENDEZVOUS_SERVERS
  2. flutter/windows/runner/Runner.rc : 版本信息里的产品名/公司/描述
  3. flutter/desktop/widgets/tabbar_widget.dart : 顶栏硬编码标题
  4. flutter/windows/runner/resources/app_icon.ico : 应用图标

不会改：打印机驱动路径、协议内部标识（isRustDeskIdd 等）、类名、debug 日志
        —— 这些是内部标识，改了会破坏编译与功能。
"""
import os
import sys
import shutil
import base64

# Windows CI 默认 cp1252，中文日志会导致 UnicodeEncodeError；强制 UTF-8 输出
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

BRAND = "LucaDesk"
BRAND_LOW = BRAND.lower()
SERVER = ""  # 私有 ID 服务器，如 rd.example.com:21116；留空则保持官方兜底


def build_rules():
    rules = [
        ("libs/hbb_common/src/config.rs", [
            ('RwLock::new("RustDesk".to_owned())',
             'RwLock::new("%s".to_owned())' % BRAND),
            ('RwLock::new("com.carriez".to_owned())',
             'RwLock::new("com.%s".to_owned())' % BRAND_LOW),
            # 幂等：已是目标值时保持命中，便于重复运行不报错
            ('RwLock::new("LucaDesk".to_owned())',
             'RwLock::new("%s".to_owned())' % BRAND),
            ('RwLock::new("com.lucadesk".to_owned())',
             'RwLock::new("com.%s".to_owned())' % BRAND_LOW),
        ]),
        ("flutter/windows/runner/Runner.rc", [
            ('"Purslane Tech Pte. Ltd."', '"LucaDesk Studio"'),
            ('"RustDesk Remote Desktop"', '"%s Remote Desktop"' % BRAND),
            ('"rustdesk"', '"%s"' % BRAND_LOW),
            ('Copyright \u00a9 2026 Purslane Tech Pte. Ltd. All rights reserved.',
             'Copyright \u00a9 2026 LucaDesk Studio. All rights reserved.'),
            ('"rustdesk.exe"', '"%s.exe"' % BRAND_LOW),
            ('"RustDesk"', '"%s"' % BRAND),
        ]),
        ("flutter/lib/desktop/widgets/tabbar_widget.dart", [
            ('const Text(\n                              "RustDesk",',
             'const Text(\n                              "%s",' % BRAND),
        ]),
    ]
    if SERVER:
        # 把默认官方服务器常量替换为私有服务器
        rules.append(("libs/hbb_common/src/config.rs", [
            ('pub const RENDEZVOUS_SERVERS: &[&str] = &["rs-ny.rustdesk.com"];',
             'pub const RENDEZVOUS_SERVERS: &[&str] = &["%s"];  // LucaDesk 私有服务器' % SERVER),
        ]))
    return rules


ICON_SRC = "app_icon.ico"
ICON_DST = "flutter/windows/runner/resources/app_icon.ico"


def apply(root, report):
    for rel, rules in build_rules():
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            report.append(("MISS", rel, "file not found"))
            continue
        with open(path, encoding="utf-8") as f:
            text = f.read()
        orig = text
        hits = 0
        for old, new in rules:
            n = text.count(old)
            if n:
                text = text.replace(old, new)
                hits += n
            report.append(("HIT " if n else "NO  ", rel, "%r x%d" % (old[:44], n)))
        if text != orig:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            report.append(("WRITE", rel, "%d replacements" % hits))

    here = os.path.dirname(os.path.abspath(__file__))
    ico = os.path.join(here, ICON_SRC)
    # 若只有 base64 文本（经 GitHub API 推送二进制受限时），先解码还原图标
    ico_b64 = ico + ".b64"
    if not os.path.isfile(ico) and os.path.isfile(ico_b64):
        with open(ico_b64, "r", encoding="ascii") as f:
            raw = base64.b64decode(f.read())
        with open(ico, "wb") as f:
            f.write(raw)
        report.append(("DECODE", ICON_SRC, "%d bytes from base64" % len(raw)))
    dst = os.path.join(root, ICON_DST)
    if os.path.isfile(ico) and os.path.isdir(os.path.dirname(dst)):
        shutil.copy2(ico, dst)
        report.append(("ICON", ICON_DST, "%d bytes" % os.path.getsize(ico)))
    else:
        report.append(("MISS", ICON_DST, "icon source or target dir missing"))


def main():
    if len(sys.argv) < 2:
        print("Usage: python rebrand.py <root> [brand] [server]")
        sys.exit(1)
    global BRAND, BRAND_LOW, SERVER
    root = sys.argv[1]
    if len(sys.argv) > 2 and sys.argv[2]:
        BRAND = sys.argv[2]
        BRAND_LOW = BRAND.lower()
    if len(sys.argv) > 3 and sys.argv[3]:
        SERVER = sys.argv[3]
    if not os.path.isdir(root):
        print("ERROR: dir not found:", root)
        sys.exit(1)
    report = []
    apply(root, report)
    for tag, rel, msg in report:
        print("[%-5s] %s  %s" % (tag, rel, msg))


if __name__ == "__main__":
    main()
