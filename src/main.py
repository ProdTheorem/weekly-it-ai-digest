"""Runs the weekly pipeline: collect -> process -> build -> deliver.

Each step is added one feature at a time (see README roadmap).
"""
from src.collect.article_text import fetch_texts
from src.collect.rss import collect


def main() -> None:
    for name, count in collect().items():
        print(f"{name}: {count} new articles")
    texts = fetch_texts()
    print(
        f"Article text: {texts['ok']} fetched, "
        f"{texts['blocked']} blocked, {texts['failed']} failed"
    )
    print("Next steps not implemented yet: process, build, deliver.")


if __name__ == "__main__":
    main()
