# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
from __future__ import annotations
import json, os, subprocess, datetime
from pathlib import Path
from catalog import load_all
ROOT=Path(__file__).resolve().parents[1]
def main():
    data=load_all(ROOT); lines=[f"# Dragonwing AI Matrix PR status", "", f"Generated: {datetime.datetime.now(datetime.timezone.utc).isoformat()}", ""]
    skipped=[]
    for src in data['sources']['sources']:
        lines += [f"## {src['displayName']} (`{src['id']}`)", ""]
        repo=src.get('repo')
        if not repo:
            lines += ['_skipped: no repository configured._','']; skipped.append(src['id']); continue
        if src.get('visibility') == 'internal' or src.get('host', 'github.com') != 'github.com':
            lines += [f"_skipped: internal source; run `gh auth login --hostname {src.get('host','github.com')}` locally if you maintain it._", '']
            skipped.append(src['id'])
            continue
        env=os.environ.copy(); env['GH_HOST']=src.get('host','github.com')
        cmd=['gh','pr','list','--repo',repo,'--state','open','--json','number,title,author,updatedAt,labels,url']
        try:
            cp=subprocess.run(cmd, cwd=ROOT, env=env, text=True, capture_output=True, timeout=30)
            if cp.returncode != 0: raise RuntimeError(cp.stderr.strip() or cp.stdout.strip())
            prs=json.loads(cp.stdout or '[]')
        except Exception:
            lines += [f"_skipped: run `gh auth login --hostname {src.get('host','github.com')}`._", '']; skipped.append(src['id']); continue
        lines += ['| PR | Title | Author | Updated | Link |','|---|---|---|---|---|']
        for pr in prs:
            author=(pr.get('author') or {}).get('login','-')
            # A PR title is free text: keep it from breaking out of its table cell.
            title=' '.join(pr['title'].split()).replace('|','\\|')
            lines.append(f"| #{pr['number']} | {title} | {author} | {pr.get('updatedAt','')} | {pr.get('url','')} |")
        if not prs: lines.append('| - | No open PRs | - | - | - |')
        lines.append('')
    if skipped: lines += [f"Skipped sources: {', '.join(skipped)}", '']
    (ROOT/'STATUS.md').write_text('\n'.join(lines), encoding='utf-8')
    print(f"pr-status: wrote STATUS.md ({len(skipped)} skipped)")
    return 0
if __name__=='__main__': raise SystemExit(main())
