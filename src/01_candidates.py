"""Step 1: candidate applications by CPC group, plus their titles/abstracts.

Outputs
  work/cand_cpc.parquet  : appln_id, core_groups[], related_groups[]
  work/cand_text.parquet : appln_id, title_lg, title, abstract_lg, abstract
"""
import sys
from pathlib import Path
import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent))
from settings import ROOT, PATSTAT_DIR, WORK_DIR, N_PROCS, DUCKDB_MEMORY  # noqa: E402

D = PATSTAT_DIR
WORK = WORK_DIR
WORK.mkdir(parents=True, exist_ok=True)

con = duckdb.connect()
con.execute(f"SET threads={N_PROCS}; SET memory_limit='{DUCKDB_MEMORY}'")
con.execute(f"SET temp_directory='{WORK / 'duckdb_tmp'}'")

con.execute(f"CREATE TABLE groups AS SELECT * FROM read_csv('{ROOT / 'config/cpc_groups.csv'}')")
n = con.execute("SELECT type, count(*) FROM groups GROUP BY 1 ORDER BY 1").fetchall()
assert dict(n) == {'core': 5, 'related': 95}, n

# CPC symbols look like 'G06N   3/006' -> subclass 'G06N', main group 3
con.execute(f"""
CREATE TABLE cand_cpc AS
WITH c AS (
  SELECT DISTINCT appln_id,
         substr(cpc_class_symbol, 1, 4) AS subclass,
         TRY_CAST(trim(split_part(substr(cpc_class_symbol, 5), '/', 1)) AS INTEGER) AS main_group
  FROM '{D}tls224_appln_cpc.parquet'
  WHERE substr(cpc_class_symbol, 1, 4) IN (SELECT DISTINCT subclass FROM groups)
)
SELECT c.appln_id,
       list_sort(list(DISTINCT g.group_code) FILTER (WHERE g.type = 'core'))    AS core_groups,
       list_sort(list(DISTINCT g.group_code) FILTER (WHERE g.type = 'related')) AS related_groups
FROM c JOIN groups g USING (subclass, main_group)
GROUP BY c.appln_id
""")
con.execute(f"COPY cand_cpc TO '{WORK / 'cand_cpc.parquet'}' (FORMAT parquet)")
print('candidates:', con.execute("""
  SELECT count(*), count(*) FILTER (WHERE len(core_groups) > 0),
         count(*) FILTER (WHERE len(core_groups) = 0) FROM cand_cpc""").fetchone())
print('groups present:', con.execute("""
  SELECT count(DISTINCT g) FROM (SELECT unnest(list_concat(core_groups, related_groups)) g FROM cand_cpc)""").fetchone())

con.execute(f"""
COPY (
  SELECT c.appln_id, t.appln_title_lg AS title_lg, t.appln_title AS title,
         a.appln_abstract_lg AS abstract_lg, a.appln_abstract AS abstract
  FROM (SELECT appln_id FROM cand_cpc) c
  LEFT JOIN '{D}tls202_appln_title.parquet' t USING (appln_id)
  LEFT JOIN '{D}tls203_appln_abstr.parquet' a USING (appln_id)
  ORDER BY c.appln_id
) TO '{WORK / 'cand_text.parquet'}' (FORMAT parquet, ROW_GROUP_SIZE 100000)
""")
print('text rows:', con.execute(f"""
  SELECT count(*), count(DISTINCT appln_id), count(title), count(abstract)
  FROM '{WORK / 'cand_text.parquet'}'""").fetchone())
print(con.execute(f"""
  SELECT coalesce(abstract_lg, title_lg) lg, count(*) n FROM '{WORK / 'cand_text.parquet'}'
  GROUP BY 1 ORDER BY n DESC LIMIT 12""").fetchall())
