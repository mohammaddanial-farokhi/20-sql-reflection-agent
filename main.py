import json
import os
from openai import OpenAI

# from utils import db_helpers as utils
import pandas as pd
from dotenv import load_dotenv


def check_gitignore():
    gitignore_path = ".gitignore"
    entry = ".env"

    if os.path.exists(gitignore_path):
        with open(gitignore_path, "r") as f:
            content = f.read()
        if entry in content:
            print(".env is already in .gitignore")
        else:
            with open(gitignore_path, "a") as f:
                f.write(f"\n{entry}\n")
            print(".env has been added to .gitignore")
    else:
        with open(gitignore_path, "w") as f:
            f.write(f"{entry}\n")
        print(".gitignore created and .env added to it")


def get_api_ready():
    load_dotenv(".env")
    API_KEY = os.environ.get("OPENAI_API_KEY")
    BASE_URL = os.environ.get("OPENAI_BASE_URL")
    if not API_KEY:
        raise RuntimeError("OPENAI_API_KEY is not set in .env")
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    return client


if __name__ == "__main__":
    check_gitignore()
    client = get_api_ready()
