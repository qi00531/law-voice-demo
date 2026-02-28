#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""CLI entrypoint for structuring legal transcript notes."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from legal_note_structurer import format_document


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="将语音转写文本整理为结构化法律文档（普通文本）。"
    )
    parser.add_argument(
        "--text",
        type=str,
        help="直接输入转写文本。",
    )
    parser.add_argument(
        "--input-file",
        type=Path,
        help="从文本文件读取转写内容（UTF-8）。",
    )
    parser.add_argument(
        "--output-file",
        type=Path,
        help="将结果写入文本文档；不传则输出到标准输出。",
    )
    return parser.parse_args()


def read_transcript(args: argparse.Namespace) -> str:
    if args.text:
        return args.text.strip()
    if args.input_file:
        # Accept UTF-8 files with or without BOM.
        return args.input_file.read_text(encoding="utf-8-sig").strip()
    if not sys.stdin.isatty():
        return sys.stdin.read().strip()
    raise ValueError("未提供输入。请使用 --text、--input-file 或标准输入管道传入转写文本。")


def main() -> int:
    args = parse_args()
    try:
        transcript = read_transcript(args)
    except Exception as exc:
        print(f"输入读取失败：{exc}", file=sys.stderr)
        return 2

    if not transcript:
        print("输入内容为空。", file=sys.stderr)
        return 2

    document = format_document(transcript)
    if args.output_file:
        args.output_file.write_text(document, encoding="utf-8")
        print(f"已生成：{args.output_file}")
    else:
        print(document)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
