import json
import os
from openai import OpenAI
import sqlite3
from pathlib import Path
import utils.db_helpers as utils
import pandas as pd
from dotenv import load_dotenv
import base64
from IPython.display import display, HTML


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


def _in_ipython_kernel():
    try:
        from IPython import get_ipython

        shell = get_ipython()
        if shell is None:
            return False
        return shell.__class__.__name__ == "ZMQInteractiveShell"
    except Exception:
        return False


def print_html(content, title=None, is_image=False):
    if _in_ipython_kernel():
        from IPython.display import display, HTML
        from html import escape as _escape

        def image_to_base64(image_path: str) -> str:
            with open(image_path, "rb") as f:
                return base64.b64encode(f.read()).decode("utf-8")

        # --- render body ---
        if is_image and isinstance(content, str):
            b64 = image_to_base64(content)
            rendered = (
                f'<img src="data:image/png;base64,{b64}" alt="Image" '
                f'style="max-width:100%; height:auto; border-radius:8px;">'
            )
        elif isinstance(content, pd.DataFrame):
            rendered = content.to_html(
                classes="pretty-table", index=False, border=0, escape=False
            )
        elif isinstance(content, pd.Series):
            rendered = content.to_frame().to_html(
                classes="pretty-table", border=0, escape=False
            )
        elif isinstance(content, str):
            rendered = f"<pre><code>{_escape(content)}</code></pre>"
        else:
            rendered = f"<pre><code>{_escape(str(content))}</code></pre>"

        css = """
        <style>
        .pretty-card{
          font-family: ui-sans-serif, system-ui;
          border: 2px solid transparent;
          border-radius: 14px;
          padding: 14px 16px;
          margin: 10px 0;
          background: linear-gradient(#fff, #fff) padding-box,
                      linear-gradient(135deg, #3b82f6, #9333ea) border-box;
          color: #111;
          box-shadow: 0 4px 12px rgba(0,0,0,.08);
        }
        .pretty-title{
          font-weight:700;
          margin-bottom:8px;
          font-size:14px;
          color:#111;
        }
        .pretty-card pre,
        .pretty-card code {
          background: #f3f4f6;
          color: #111;
          padding: 8px;
          border-radius: 8px;
          display: block;
          overflow-x: auto;
          font-size: 13px;
          white-space: pre-wrap;
        }
        .pretty-card img { max-width: 100%; height: auto; border-radius: 8px; }
        .pretty-card table.pretty-table {
          border-collapse: collapse;
          width: 100%;
          font-size: 13px;
          color: #111;
        }
        .pretty-card table.pretty-table th,
        .pretty-card table.pretty-table td {
          border: 1px solid #e5e7eb;
          padding: 6px 8px;
          text-align: left;
        }
        .pretty-card table.pretty-table th { background: #f9fafb; font-weight: 600; }
        </style>
        """

        title_html = f'<div class="pretty-title">{title}</div>' if title else ""
        card = f'<div class="pretty-card">{title_html}{rendered}</div>'
        display(HTML(css + card))
        return

    # Header
    if title:
        print()
        print("=" * 70)
        print(f"  {title}")
        print("=" * 70)

    # Image cannot be shown in terminal
    if is_image and isinstance(content, str):
        print(f"[image] {content}")
        return

    # DataFrames — clean table
    if isinstance(content, pd.DataFrame):
        if content.empty:
            print("(empty DataFrame)")
        else:
            with pd.option_context(
                "display.max_rows",
                50,
                "display.max_columns",
                None,
                "display.width",
                120,
                "display.max_colwidth",
                40,
            ):
                print(content.to_string(index=False))
    elif isinstance(content, pd.Series):
        print(content.to_string())
    else:
        print(content)

    print()


def execute_sql(query, db_path):
    if not query or not query.strip():
        return pd.DataFrame({"error": ["Empty SQL query."]})

    # --- 1) Strip markdown fences if present ---
    q = query.strip()
    if q.startswith("```"):
        # remove leading ```sql or ```
        q = q.removeprefix("```sql").removeprefix("```").strip()
        # remove trailing ```
        if q.endswith("```"):
            q = q[:-3].strip()

    # --- 2) Safety: allow only SELECT / WITH ---
    first_word = q.split()[0].upper()
    if first_word not in ("SELECT", "WITH"):
        return pd.DataFrame(
            {"error": [f"Only SELECT/WITH statements are allowed (got: {first_word})."]}
        )

    # --- 3) Execute ---
    conn = sqlite3.connect(db_path)
    try:
        return pd.read_sql_query(q, conn)
    except Exception as e:
        return pd.DataFrame({"error": [str(e)]})
    finally:
        conn.close()


def run_and_display(sql, db_path, title="Query Result", max_rows_shown=50):

    if not sql or not sql.strip():
        print("⚠️ SQL is empty.")
        return pd.DataFrame()

    # 1) Validation: only SELECT / WITH
    first_word = sql.strip().split()[0].upper()
    if first_word not in ("SELECT", "WITH"):
        msg = f"❌ Only SELECT/WITH is allowed. (Received: {first_word})"
        print_html(msg, title="Blocked")
        return pd.DataFrame({"error": [msg]})

    # 2) Execute
    result = execute_sql(sql, db_path)

    # 3) Error?
    if "error" in result.columns and len(result) == 1:
        error_msg = result["error"].iloc[0]
        print_html(f"❌ Query execution error:\n{error_msg}", title=f"{title} — ERROR")
        return result

    # 4) Empty result?
    if result.empty:
        print_html("ℹ️ Query executed but returned no rows.", title=title)
        return result

    # 5) Display
    n_rows, n_cols = result.shape
    subtitle = f"{title}  ·  {n_rows} row(s) × {n_cols} col(s)"

    display_df = result.head(max_rows_shown) if n_rows > max_rows_shown else result
    if n_rows > max_rows_shown:
        subtitle += f"  (showing first {max_rows_shown} rows)"

    print_html(display_df, title=subtitle)

    return result


import json


def refine_sql_external_feedback(question, sql_query, schema, model, client, extra_notes=""):
    notes_block = f"\nADDITIONAL CONTEXT:\n{extra_notes.strip()}\n" if extra_notes else ""

    prompt = f"""You are a senior SQLite reviewer. Decide whether the given SQL correctly answers the user's question.

CRITICAL PRINCIPLE — prefer the original:
- Do NOT rewrite a correct query for style, preference, or "clarity".
  If the output already answers the question with the right metric,
  grouping, columns, and ordering, set verdict="accept" and copy the
  original SQL verbatim into "refined_sql".
- Only use verdict="improve" when there is a CONCRETE problem:
  wrong metric, missing column in SELECT, wrong aggregation, missing/
  incorrect filter, wrong sort direction, or a clear performance issue.
- Never swap a window function for a correlated subquery (or vice versa)
  unless there is a specific correctness or performance reason.

RULES:
- Use ONLY the tables and columns in the schema below. Never invent identifiers.
- SQLite dialect only (strftime, printf, etc. — not DATE_TRUNC, ILIKE).
- Refined SQL must be a single SELECT or WITH ... SELECT statement. No DML/DDL.
- Prefer readable output: include aggregated columns in SELECT, not only in ORDER BY.
- If sorting matters, add a stable secondary sort (e.g. ORDER BY x DESC, y ASC).

EVALUATION CRITERIA:
1. Does the query answer the question directly? (right metric, grouping, filter)
2. Are the returned columns sufficient to interpret the answer?
3. Is ORDER BY / LIMIT consistent with the question's intent?
4. Are the aggregations correct given the schema?

USER QUESTION:
{question}

ORIGINAL SQL:
{sql_query}

SCHEMA:
{schema}
{notes_block}
Respond with a STRICT JSON object (no prose, no markdown fences):
{{
  "verdict": "accept" | "improve",
  "feedback": "<1-3 sentences: what is good/bad and why>",
  "refined_sql": "<final SQL; if verdict=accept, copy ORIGINAL SQL verbatim>"
}}
"""

    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
    )
    content = (response.choices[0].message.content or "").strip()

    try:
        obj = json.loads(content)
        verdict = str(obj.get("verdict", "")).strip().lower()
        feedback = str(obj.get("feedback", "")).strip() or "(no feedback)"

        # Hard gate: if reviewer accepted, ignore any rewritten SQL.
        if verdict == "accept":
            refined_sql = sql_query
        else:
            refined_sql = str(obj.get("refined_sql", sql_query)).strip() or sql_query
    except Exception:
        feedback = content or "(reviewer returned empty)"
        refined_sql = sql_query

    return feedback, refined_sql


if __name__ == "__main__":
    MODEL_ID_1 = "arad/model-d2b260a8dd035d4735facc72219f20f8"  # DeepSeek: DeepSeek V4.1 Flash 1017 (Standard)
    MODEL_ID_2 = "arad/model-c4d859b5755bd7cdc5cc084270186e29"  # GPT-4o-mini (2024-07-18)
    SQL_PATH = "data/products.db"

    check_gitignore()
    client = get_api_ready()

    # print(utils.get_schema(SQL_PATH))

    guide_v1 = extract_prompt_schema(SQL_PATH)
    # print(guide)

    user_question = "Sort the colors by total sales in descending order, showing which one has the highest and which one has the lowest sales."

    prompt_v1 = build_sql_prompt(
        schema=guide_v1,
        question=user_question,
    )
    # print(prompt)

    v1 = generate_output(MODEL_ID_1, prompt_v1, client)
    print(v1)
    run_and_display(v1, SQL_PATH)

    feedback, refined_sql = refine_sql_external_feedback(
        user_question, v1, guide_v1, MODEL_ID_2, client
    )

    print("-" * 20)
    print("refine with new model")
    print("-" * 20)
    print(f"feedback: {feedback}")
    print(f"final result:\n{refined_sql}")
    run_and_display(refined_sql, SQL_PATH)
