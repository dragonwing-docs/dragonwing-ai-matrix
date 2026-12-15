# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
from __future__ import annotations
import difflib, json, os, re, subprocess, sys
from pathlib import Path
from catalog import load_all, maps, resolve_profile, CatalogError, BASE_PROFILE, ALL_KEYWORD
ROOT=Path(__file__).resolve().parents[1]
ERR=[]
def err(code,msg): ERR.append(f"[{code}] {msg}")
def load(p):
    with (ROOT/p).open(encoding='utf-8') as f: return json.load(f)
def pending_names():
    p=ROOT/'docs/pending-skills.md'
    if not p.exists(): return set()
    return set(re.findall(r'`([^`]+)`', p.read_text(encoding='utf-8')))
def parse_fm(path):
    text=path.read_text(encoding='utf-8')
    if not text.startswith('---\n'):
        return None, text
    end=text.find('\n---\n',4)
    if end < 0: return None, text
    return text[4:end].splitlines(), text[end+5:]
def check_frontmatter(skill_dir):
    path=skill_dir/'SKILL.md'; fm,_=parse_fm(path)
    name=skill_dir.name
    if fm is None:
        err('QDH004', f'{path.relative_to(ROOT)}: missing YAML frontmatter'); return
    keys=[]
    for line in fm:
        if re.match(r'^[A-Za-z0-9_-]+:', line): keys.append(line.split(':',1)[0])
    if len(keys)<2 or keys[0] != 'name' or keys[1] != 'description':
        err('QDH004', f'{path.relative_to(ROOT)}: frontmatter must start name then description')
    allowed={'name','description','metadata','allowed-tools'}
    for k in keys:
        if k not in allowed: err('QDH004', f'{path.relative_to(ROOT)}: unsupported frontmatter key {k}')
    nline=next((l for l in fm if l.startswith('name:')), '')
    if nline.split(':',1)[1].strip() != name:
        err('QDH005', f'{path.relative_to(ROOT)}: name does not match directory {name}')
    text='\n'.join(fm)
    dm=re.search(r'description:\s*(?:>-\n((?:  .+\n?)+)|(.+))', text)
    desc=''
    if dm: desc=' '.join(x.strip() for x in (dm.group(1) or dm.group(2) or '').splitlines()).strip('"')
    if not desc or len(desc)>1024: err('QDH006', f'{path.relative_to(ROOT)}: description empty or >1024 chars')
    if 'metadata:' in keys or any(l.startswith('metadata:') for l in fm):
        if re.search(r'version:\s*"[^"]+"', text) is None:
            err('QDH004', f'{path.relative_to(ROOT)}: metadata.version must be quoted')
def check_scripts():
    for path in ROOT.glob('skills/**/scripts/*'):
        if path.is_file():
            mode=path.stat().st_mode
            if not os.access(path, os.X_OK): err('QDH010', f'{path.relative_to(ROOT)}: not executable')
            text=path.read_text(encoding='utf-8', errors='ignore')
            if path.suffix == '.sh':
                if not text.startswith('#!'): err('QDH010', f'{path.relative_to(ROOT)}: shell script missing shebang')
                if 'set -euo pipefail' not in text: err('QDH010', f'{path.relative_to(ROOT)}: shell script missing set -euo pipefail')
                if 'SPDX-License-Identifier: BSD-3-Clause-Clear' not in text: err('QDH010', f'{path.relative_to(ROOT)}: missing SPDX')
            if path.suffix == '.py' and 'SPDX-License-Identifier: BSD-3-Clause-Clear' not in text:
                err('QDH010', f'{path.relative_to(ROOT)}: missing SPDX')
INTERNAL_MARKER='<!-- INTERNAL-ONLY'
PUBLIC_DOCS=('README.md','CONTRIBUTING.md','AGENTS.md')
def check_internal():
    """internal/ must be self-labelling and must never be linked from the public surface."""
    internal_dir=ROOT/'internal'
    if not internal_dir.is_dir():
        return
    for path in sorted(internal_dir.rglob('*.md')):
        first=path.read_text(encoding='utf-8').split('\n', 1)[0].strip()
        if not first.startswith(INTERNAL_MARKER):
            err('QDH070', f"{path.relative_to(ROOT)}: must start with an {INTERNAL_MARKER} ... --> comment")
    public=[ROOT/name for name in PUBLIC_DOCS]+sorted((ROOT/'docs').glob('*.md'))
    for path in public:
        if not path.is_file():
            continue
        for n, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
            if re.search(r'(?<!\w)internal/[A-Za-z0-9._-]+\.md', line):
                err('QDH071', f"{path.relative_to(ROOT)}:{n}: public docs must not link into internal/")
TYPES={'object':dict,'array':list,'string':str,'number':(int,float),'integer':int,'boolean':bool,'null':type(None)}
def type_ok(value, spec):
    names=spec if isinstance(spec, list) else [spec]
    return any(isinstance(value, TYPES[n]) and not (n != 'boolean' and isinstance(value, bool) and n in ('number','integer'))
               for n in names if n in TYPES)
def validate(value, schema, where):
    """Validation for the JSON Schema subset the catalog schemas actually use."""
    if 'const' in schema and value != schema['const']:
        err('QDH060', f"{where}: expected {schema['const']!r}, got {value!r}"); return
    if 'enum' in schema and value not in schema['enum']:
        err('QDH060', f"{where}: {value!r} not one of {schema['enum']}"); return
    if 'type' in schema and not type_ok(value, schema['type']):
        err('QDH060', f"{where}: expected type {schema['type']}, got {type(value).__name__}"); return
    if isinstance(value, str):
        if 'minLength' in schema and len(value) < schema['minLength']:
            err('QDH060', f"{where}: shorter than {schema['minLength']} chars")
        if 'maxLength' in schema and len(value) > schema['maxLength']:
            err('QDH060', f"{where}: longer than {schema['maxLength']} chars")
        if 'pattern' in schema and not re.search(schema['pattern'], value):
            err('QDH060', f"{where}: {value!r} does not match {schema['pattern']}")
    if isinstance(value, list):
        if 'minItems' in schema and len(value) < schema['minItems']:
            err('QDH060', f"{where}: needs at least {schema['minItems']} item(s)")
        if 'items' in schema:
            for i, item in enumerate(value): validate(item, schema['items'], f"{where}[{i}]")
    if isinstance(value, dict):
        props=schema.get('properties', {})
        for req in schema.get('required', []):
            if req not in value: err('QDH060', f"{where}: missing required key {req!r}")
        if schema.get('additionalProperties') is False:
            for k in value:
                if k not in props: err('QDH060', f"{where}: unknown key {k!r}")
        for k, sub in props.items():
            if k in value: validate(value[k], sub, f"{where}.{k}")
def schema_check(rel, schema_rel, key):
    obj=load(rel)
    validate(obj, load(schema_rel), rel)
    if not isinstance(obj.get(key), list): err('QDH060', f'{rel}: {key} must be a list')
def main():
    data=load_all(ROOT); sources, skills, servers, profiles=maps(data)
    for rel,key in [('sources.json','sources'),('catalog.json','skills'),('mcp-servers.json','servers'),('profiles.json','profiles')]:
        schema_check(f'catalog/{rel}', f'catalog/schema/{rel.replace(".json",".schema.json")}', key)
    src_ids=set(sources)
    pending=pending_names()
    for s in data['catalog']['skills']:
        if s['source'] not in src_ids: err('QDH001', f"catalog/catalog.json: {s['name']} source {s['source']} not found")
        if s['source']=='hub':
            sd=ROOT/s['path']
            if not (sd/'SKILL.md').is_file(): err('QDH002', f"catalog/catalog.json: {s['name']} missing {s['path']}/SKILL.md")
            if not re.match(r'^dragonwing-[a-z0-9]+(-[a-z0-9]+)*$', s['name']) and s['name'] not in pending:
                err('QDH003', f"catalog/catalog.json: hub skill {s['name']} must be dragonwing-* prefixed")
            if s['path'] != f"skills/{s['name']}":
                err('QDH007', f"catalog/catalog.json: hub skill {s['name']} path must be skills/{s['name']}")
            if (sd/'SKILL.md').is_file(): check_frontmatter(sd)
    # Every folder under skills/ ships in the repo, so it must be a cataloged hub skill: a folder
    # without a row is never installed, never linted above, and never reaches a profile.
    hub_paths={s['path'] for s in data['catalog']['skills'] if s['source']=='hub'}
    for sd in sorted(p for p in (ROOT/'skills').iterdir() if p.is_dir()):
        rel=sd.relative_to(ROOT).as_posix()
        if rel not in hub_paths:
            err('QDH007', f"{rel}: not in catalog/catalog.json; add a hub row and a profile, or remove the folder")
    check_scripts()
    check_internal()
    mcp_clients={'claude','codex','cursor','vscode','omp'}
    for ms in data['mcp']['servers']:
        inst=ms.get('installSkill')
        if inst and inst not in skills and inst not in pending: err('QDH040', f"catalog/mcp-servers.json: installSkill {inst} missing")
        if ms.get('source') and ms['source'] not in sources:
            err('QDH040', f"catalog/mcp-servers.json: source {ms['source']} missing")
        unknown=set(ms.get('clients',[]))-mcp_clients
        if unknown: err('QDH040', f"catalog/mcp-servers.json: {ms['id']} has unsupported clients {sorted(unknown)}")
    # A row's `profiles` feeds the README; profiles.json drives installs. They must agree.
    members={}
    for p in data['profiles']['profiles']:
        for n in p.get('skills',[]): members.setdefault(n,set()).add(p['id'])
    for s in data['catalog']['skills']:
        if set(s.get('profiles',[])) != members.get(s['name'],set()):
            err('QDH057', f"catalog/catalog.json: {s['name']} profiles {sorted(s.get('profiles',[]))} != profiles.json membership {sorted(members.get(s['name'],set()))}")
    served={}
    for p in data['profiles']['profiles']:
        for n in p.get('mcpServers',[]): served.setdefault(n,set()).add(p['id'])
    for ms in data['mcp']['servers']:
        if set(ms.get('profiles',[])) != served.get(ms['id'],set()):
            err('QDH057', f"catalog/mcp-servers.json: {ms['id']} profiles {sorted(ms.get('profiles',[]))} != profiles.json membership {sorted(served.get(ms['id'],set()))}")
    reachable=set()
    LEVELS={'beginner','intermediate','expert','any'}
    TARGETS={'ubuntu-24.04-iot','qualcomm-linux','debian','host-only'}
    RATINGS={'primary','supported','limited','wsl2','unsupported'}
    HOSTS=('linux','macos','windows')
    for p in data['profiles']['profiles']:
        try:
            rs,rm,_=resolve_profile(p['id'],'linux',data)
            reachable.update(rs)
        except CatalogError as e:
            err(e.code, str(e).split('] ',1)[1])
        for n in p.get('skills',[]):
            if n not in skills: err('QDH050', f"catalog/profiles.json: {p['id']} skill {n} missing")
        for n in p.get('mcpServers',[]):
            if n not in servers: err('QDH050', f"catalog/profiles.json: {p['id']} mcp server {n} missing")
        # The landing page is generated from this metadata, so it is mandatory.
        for field in ('displayName','summary','level','targets','hostSupport','goals'):
            if not p.get(field): err('QDH053', f"catalog/profiles.json: {p['id']} missing {field}")
        if p.get('level') and p['level'] not in LEVELS:
            err('QDH054', f"catalog/profiles.json: {p['id']} level {p['level']} not in {sorted(LEVELS)}")
        for t in p.get('targets',[]):
            if t not in TARGETS: err('QDH054', f"catalog/profiles.json: {p['id']} target {t} not in {sorted(TARGETS)}")
        hs=p.get('hostSupport',{})
        for h in HOSTS:
            if h not in hs: err('QDH054', f"catalog/profiles.json: {p['id']} hostSupport missing {h}")
        for h,rating in hs.items():
            if h not in HOSTS: err('QDH054', f"catalog/profiles.json: {p['id']} hostSupport has unknown host {h}")
            elif rating not in RATINGS: err('QDH054', f"catalog/profiles.json: {p['id']} hostSupport.{h}={rating} not in {sorted(RATINGS)}")
        # A profile that claims a board OS must reach at least one skill or server for it,
        # unless `emptyReason` says where those workflows live instead.
        adds = p.get('skills') or p.get('mcpServers')
        if p.get('targets') and p['targets'] != ['host-only'] and not adds and not p.get('emptyReason'):
            err('QDH055', f"catalog/profiles.json: {p['id']} claims board targets but adds no skills or servers")
        if adds and p.get('emptyReason'):
            err('QDH055', f"catalog/profiles.json: {p['id']} has emptyReason but adds skills or servers")
    # Every profile inherits the baseline, directly or through another include, and `all` stays
    # free for install.sh/mcp-install.py, where it means every profile.
    def inherits_base(pid, seen=()):
        if pid in seen or pid not in profiles: return False
        incs=profiles[pid].get('include',[])
        return BASE_PROFILE in incs or any(inherits_base(i, seen+(pid,)) for i in incs)
    if BASE_PROFILE not in profiles:
        err('QDH058', f"catalog/profiles.json: no {BASE_PROFILE} profile")
    for p in data['profiles']['profiles']:
        if p['id'] == ALL_KEYWORD:
            err('QDH059', f"catalog/profiles.json: profile id {ALL_KEYWORD} is reserved for installing every profile")
        elif p['id'] != BASE_PROFILE and BASE_PROFILE in profiles and not inherits_base(p['id']):
            err('QDH058', f"catalog/profiles.json: {p['id']} does not include {BASE_PROFILE}")
    for s in data['catalog']['skills']:
        if s.get('status') == 'removed-upstream':
            err('QDH056', f"catalog/catalog.json: {s['name']} was removed from {s['source']}; drop its row and profile entries")
        elif s.get('status') != 'placeholder' and s['name'] not in reachable:
            err('QDH051', f"catalog/catalog.json: {s['name']} unreachable from profiles")
    if ERR:
        print('\n'.join(ERR), file=sys.stderr); return 1
    # generated sync checks
    import importlib.util
    spec=importlib.util.spec_from_file_location('gen_readme', ROOT/'tools/gen-readme.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    rendered=mod.render_all()
    CODES={'.claude-plugin/marketplace.json':'QDH030','README.md':'QDH020'}
    for rel, content in rendered.items():
        p=ROOT/rel
        if not p.exists() or p.read_text(encoding='utf-8') != content:
            err(CODES.get(rel,'QDH031'), f'{rel}: out of sync; run tools/gen-readme.py')
    if ERR:
        print('\n'.join(ERR), file=sys.stderr); return 1
    print(f"check-catalog: {len(skills)} skills, {len(servers)} servers, {len(profiles)} profiles OK")
    return 0
if __name__ == '__main__': raise SystemExit(main())
