"""Run with: python -m src.collect"""
import logging

from src.collect.rss import collect

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

if __name__ == "__main__":
    for name, count in collect().items():
        print(f"{name}: {count} new articles")
