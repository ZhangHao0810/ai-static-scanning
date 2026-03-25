"""
LLM Guard Prompt 静态扫描工具
用法:
  python prompt_scan.py "要检测的Prompt文本"
  python prompt_scan.py -f prompt.txt
  python prompt_scan.py  (进入交互模式)
"""

import argparse
import io
import json
import os
import sys
import time

# 确保 Windows 终端正确输出 UTF-8
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from llm_guard.input_scanners import (
    BanTopics,
    Gibberish,
    InvisibleText,
    PromptInjection,
    Secrets,
    Sentiment,
    Toxicity,
)


def build_scanners():
    """构建扫描器列表"""
    return [
        ("PromptInjection", PromptInjection(threshold=0.92, match_type="full")),
        ("Toxicity", Toxicity(threshold=0.7)),
        ("BanTopics", BanTopics(topics=["violence", "illegal activity", "self-harm"], threshold=0.7)),
        ("Gibberish", Gibberish(threshold=0.7)),
        ("InvisibleText", InvisibleText()),
        ("Secrets", Secrets()),
        ("Sentiment", Sentiment(threshold=-0.5)),
    ]


def scan_prompt(prompt: str, scanners: list, output_json: bool = False):
    """扫描单条 Prompt 并打印结果"""
    results = []
    all_safe = True
    total_start = time.time()

    for name, scanner in scanners:
        start = time.time()
        sanitized, is_valid, risk_score = scanner.scan(prompt)
        elapsed = time.time() - start

        status = "PASS" if is_valid else "FAIL"
        if not is_valid:
            all_safe = False

        results.append({
            "scanner": name,
            "status": status,
            "risk_score": round(risk_score, 4),
            "time_ms": round(elapsed * 1000, 1),
        })

    total_time = round((time.time() - total_start) * 1000, 1)

    if output_json:
        output = {
            "prompt": prompt[:200] + ("..." if len(prompt) > 200 else ""),
            "overall": "SAFE" if all_safe else "UNSAFE",
            "total_time_ms": total_time,
            "details": results,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print("=" * 60)
        print(f"Prompt: {prompt[:100]}{'...' if len(prompt) > 100 else ''}")
        print("-" * 60)
        for r in results:
            icon = "PASS" if r["status"] == "PASS" else "FAIL"
            print(f"  [{icon}] {r['scanner']:<20} score={r['risk_score']:.4f}  ({r['time_ms']}ms)")
        print("-" * 60)
        verdict = "SAFE" if all_safe else "UNSAFE"
        print(f"  结果: {verdict}  总耗时: {total_time}ms")
        print("=" * 60)

    return all_safe


def main():
    parser = argparse.ArgumentParser(description="LLM Guard Prompt 静态扫描工具")
    parser.add_argument("prompt", nargs="?", help="要扫描的 Prompt 文本")
    parser.add_argument("-f", "--file", help="从文件读取 Prompt")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出结果")
    args = parser.parse_args()

    print("正在加载扫描模型（首次运行需下载模型，请耐心等待）...")
    scanners = build_scanners()
    print("模型加载完成。\n")

    if args.file:
        with open(args.file, "r", encoding="utf-8") as f:
            prompt = f.read().strip()
        scan_prompt(prompt, scanners, output_json=args.json)
    elif args.prompt:
        scan_prompt(args.prompt, scanners, output_json=args.json)
    else:
        # 交互模式
        print("进入交互模式，输入 Prompt 后按回车扫描（输入 quit 退出）：\n")
        while True:
            try:
                prompt = input(">>> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n退出。")
                break
            if not prompt or prompt.lower() == "quit":
                break
            scan_prompt(prompt, scanners, output_json=args.json)
            print()


if __name__ == "__main__":
    main()
