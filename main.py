import json
import os
from openai import OpenAI
import sqlite3
from pathlib import Path
import utils.db_helpers as utils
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


def extract_prompt_schema(db_path, max_categories=12, max_sample=2, include_samples=True):
    db_path = str(db_path)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type='table' AND name NOT LIKE 'sqlite_%' "
        "ORDER BY name"
    )
    tables = [r[0] for r in cur.fetchall()]

    lines = []
    for tname in tables:
        try:
            cur.execute(f'SELECT COUNT(*) FROM "{tname}"')
            n_rows = cur.fetchone()[0]
        except Exception:
            n_rows = 0

        cur.execute(f'PRAGMA table_info("{tname}")')
        cols = cur.fetchall()

        cur.execute(f'PRAGMA foreign_key_list("{tname}")')
        fks = cur.fetchall()
        fk_map = {fk[3]: (fk[2], fk[4]) for fk in fks if fk[3]}

        lines.append(f"TABLE {tname}  (rows={n_rows})")

        for cid, cname, ctype, _notnull, _dflt, pk in cols:
            parts = [f"  {cname} {ctype or '-'}"]
            if pk:
                parts.append("PK")
            if cname in fk_map:
                ref_t, ref_c = fk_map[cname]
                parts.append(f"→ {ref_t}.{ref_c}")

            col_line = "  ".join(parts)

            t_upper = (ctype or "").upper()
            if any(k in t_upper for k in ("CHAR", "TEXT", "ENUM", "CLOB")):
                try:
                    cur.execute(f'SELECT COUNT(DISTINCT "{cname}") FROM "{tname}"')
                    n_distinct = cur.fetchone()[0]
                    if 0 < n_distinct <= max_categories:
                        cur.execute(
                            f'SELECT "{cname}", COUNT(*) c FROM "{tname}" '
                            f'WHERE "{cname}" IS NOT NULL '
                            f'GROUP BY "{cname}" ORDER BY c DESC '
                            f"LIMIT {max_categories}"
                        )
                        vals = cur.fetchall()
                        val_str = ", ".join(f"{repr(v)}({c})" for v, c in vals)
                        col_line += f"   -- values: {val_str}"
                except Exception:
                    pass

            lines.append(col_line)

        if include_samples and n_rows > 0:
            try:
                cur.execute(f'SELECT * FROM "{tname}" LIMIT {max_sample}')
                rows = cur.fetchall()
                col_names = [c[1] for c in cols]
                lines.append("  sample:")
                for r in rows:
                    pairs = ", ".join(f"{cn}={repr(v)}" for cn, v in zip(col_names, r))
                    lines.append(f"    {{ {pairs} }}")
            except Exception:
                pass

        lines.append("")

    conn.close()
    return "\n".join(lines).strip()


def build_sql_prompt(schema, question, extra_notes=""):
    notes_block = f"\nADDITIONAL CONTEXT:\n{extra_notes.strip()}\n" if extra_notes else ""

    return f"""You are a senior SQLite expert. Write ONE valid SQLite SQL query that answers the user's question using ONLY the schema below.

RULES:
- Use only the tables and columns listed in the schema. Never invent column names.
- SQLite dialect only (use strftime, printf, etc. — not DATE_TRUNC, ILIKE, etc.).
- Produce a single SELECT (or WITH ... SELECT) statement. No INSERT/UPDATE/DELETE/DDL.
- If the schema shows allowed values for a column (e.g. `-- values: 'sale'(3000), ...`), use them exactly as shown.
- If the question is ambiguous, pick the most reasonable interpretation and proceed. Do not ask for clarification.
- Output ONLY the SQL query. No prose, no explanation, no markdown fences.

SCHEMA:
{schema}
{notes_block}
USER QUESTION:
{question}

SQL:"""


def generate_output(MODEL_ID, prompt, client):
    response = client.chat.completions.create(
        model=MODEL_ID,
        messages=[
            {
                "role": "user",
                "content": prompt,
            },
        ],
        temperature=0,
        # extra_body={"reasoning": {"effort": "low"}},
    )

    choice = response.choices[0].message.content
    return choice


if __name__ == "__main__":
    MODEL_ID = "arad/model-d2b260a8dd035d4735facc72219f20f8"  # DeepSeek: DeepSeek V4.1 Flash 1017 (Standard)
    # MODEL_ID = "arad/model-c4d859b5755bd7cdc5cc084270186e29"  # GPT-4o-mini (2024-07-18)
    SQL_PATH = "data/products.db"

    check_gitignore()
    client = get_api_ready()

    # print(utils.get_schema(SQL_PATH))

    guide_v1 = extract_prompt_schema(SQL_PATH)
    # print(guide)

    prompt_v1 = build_sql_prompt(
        schema=guide_v1,
        question="Which color of product has the highest total sales?",
    )
    # print(prompt)

    v1 = generate_output(MODEL_ID, prompt_v1, client)
    print(v1)
