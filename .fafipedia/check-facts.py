#!/usr/bin/env python3
"""Do FAFipedia's facts still match their sources?

Reads facts out of fafipedia.fafi and compares each with where it came from:
the published faf-cli, npm, PyPI, crates.io, IANA, the IETF, Zenodo and GitHub.
It only reports. It never changes an entry, unless run with --update-lists:
that rewrites the faf-cli command and app type lists, and nothing else.

Run: FAF_CLI=<folder where faf-cli is npm-installed> python3 .fafipedia/check-facts.py [--update-lists] [file.fafi]
Exit: 0 all match · 1 a fact has changed, or could not be found or read
"""
import datetime, io, json, os, re, subprocess, sys, tempfile, time, zipfile
import urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import yaml

ARGS = [a for a in sys.argv[1:] if a != "--update-lists"]
FILE = ARGS[0] if ARGS else "fafipedia.fafi"
CLI = Path(os.environ.get("FAF_CLI", ".")).resolve() / "node_modules" / "faf-cli"
ALL = yaml.safe_load(open(FILE, encoding="utf-8"))["entries"]
ENTRIES = {e["id"]: e for e in ALL}
if len(ENTRIES) != len(ALL):
    sys.exit("Two entries share an id. Fix that first: only one of them would be checked.")
MONTHS = "January February March April May June July August September October November December".split()


class Reworded(Exception):
    """The fact is no longer worded the way this check looks for it."""


def text(eid):
    if eid not in ENTRIES:
        raise Reworded(f"entry {eid} is gone")
    v = ENTRIES[eid]["value"]
    return "\n".join(map(str, v)) if isinstance(v, list) else str(v)


def said(eid, pattern):
    m = re.search(pattern, text(eid))
    if not m:
        raise Reworded(f"can't find it in the entry; update the check (/{pattern}/)")
    return m[1]


def day(iso):
    y, m, d = iso[:10].split("-")
    return f"{MONTHS[int(m) - 1]} {int(d)}, {y}"


def month(date):
    return re.sub(r" \d+,", "", date)


def get(url):
    headers = {"User-Agent": "fafipedia-fact-check"}
    if url.startswith("https://api.github.com/") and os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (404, 410) or attempt == 2:
                raise
        except OSError:
            if attempt == 2:
                raise
        time.sleep(2 * (attempt + 1))


def get_json(url):
    return json.loads(get(url))


# --- the published faf-cli -------------------------------------------------
def node(js):
    r = subprocess.run(["node", "--input-type=module", "-e", f"import * as m from {json.dumps(CLI.as_uri() + '/' + PKG['main'])};" + js],
                       capture_output=True, text=True, timeout=30, check=True)
    return json.loads(r.stdout)


def cli_commands():
    r = subprocess.run(["node", str(CLI / PKG["bin"]["faf"]), "--help"], capture_output=True, text=True,
                       timeout=30, check=True, env={**os.environ, "NO_COLOR": "1"}, stdin=subprocess.DEVNULL)
    block = r.stdout.split("Commands:")[1].split("\n\n")[0]
    return set(re.findall(r"^  ([a-z][a-z0-9-]*)", block, re.M)) - {"help"}


def new_file_version():
    with tempfile.TemporaryDirectory() as d:
        Path(d, "README.md").write_text("# demo\n")
        Path(d, "package.json").write_text('{"name":"demo","version":"1.0.0"}\n')
        subprocess.run(["node", str(CLI / PKG["bin"]["faf"]), "init"], cwd=d, capture_output=True, timeout=30,
                       check=True, stdin=subprocess.DEVNULL)
        return str(yaml.safe_load(Path(d, "project.faf").read_text())["faf_version"])


def app_types():
    return node("console.log(JSON.stringify(Object.keys(m.APP_TYPE_CATEGORIES)))")


def names(eid, pattern):
    return set(re.split(r",\s*", said(eid, pattern)))


def tiers_said():
    out = {}
    for line in text("faf_tier_system").splitlines():
        m = re.match(r"(\S) (\w+), (\d+)(?: to (\d+))? percent", line)
        if m:
            out[m[2].upper()] = [m[1], int(m[3]), int(m[4] or m[3])]
    return out


def tiers_now():
    out, top = {}, 100
    for t in node("console.log(JSON.stringify(m.TIERS))"):
        symbol = re.sub(r"\x1b\[[0-9;]*m", "", t["indicator"]).split()[0]
        out[t["name"]] = [symbol, t["threshold"], top]
        top = t["threshold"] - 1
    return out


def slots_now():
    return node("""const n=k=>m.appTypeSlots(k).active; const all=Object.keys(m.APP_TYPE_CATEGORIES).map(n);
      const need=['project.goal',...['who','what','why','where','when','how'].map(w=>'human_context.'+w)];
      console.log(JSON.stringify([n('documentation').length,n('library').length,Math.max(...all.map(a=>a.length)),
        all.every(a=>need.every(s=>a.includes(s)))]))""")


def slots_said():
    t = "slots_33"
    return [int(said(t, r"documentation repo has (\d+)")), int(said(t, r"library has (\d+)")),
            int(said(t, r"use all (\d+)")), bool(said(t, r"(Every project has its goal and the six W's)"))]


# --- registries and standards ----------------------------------------------
def iana(kind):
    page = get(f"https://www.iana.org/assignments/media-types/application/vnd.{kind}+yaml").decode("utf-8", "replace")
    return day(re.search(r"registered (\d{4}-\d\d-\d\d)", page)[1])


def draft(name):
    d = get_json(f"https://datatracker.ietf.org/doc/{name}/doc.json")
    return "RFC" if d.get("rfc") else d["state"]


def draft_covers(name):
    d = get_json(f"https://datatracker.ietf.org/doc/{name}/doc.json")
    page = get(f"https://www.ietf.org/archive/id/{name}-{d['rev']}.txt").decode("utf-8", "replace")
    # the formats a draft specifies are the ones its title or abstract is about
    abstract = page.split("Abstract")[1].split("Status of This Memo")[0]
    return {k for k in ("faf", "fafm", "fafa") if re.search(rf"\.{k}\b[^.]*\bfor\b|\(\.{k}\)", abstract)}


def pypi_tools():
    info = get_json("https://pypi.org/pypi/faf-agent-mcp/json")
    wheel = next(u["url"] for u in info["urls"] if u["packagetype"] == "bdist_wheel")
    z = zipfile.ZipFile(io.BytesIO(get(wheel)))
    code = "\n".join(z.read(n).decode() for n in z.namelist() if n.endswith(".py"))
    return set(re.findall(r"@mcp\.tool[^\n]*\n(?:@[^\n]*\n)*(?:async )?def (\w+)", code))


def major(v):
    return v.split(".")[0]


def licence(repo):
    return get(f"https://raw.githubusercontent.com/Wolfe-Jam/{repo}/main/LICENSE").decode().split()[0]


def link(url):
    try:
        get(url)
        return "works"
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return f"broken ({e.code})"
        raise


def links():
    found = set()
    for e in ENTRIES.values():
        found |= set(re.findall(r"https://[^\s\"'`;,)<>]+", f"{e.get('value')} {e.get('source')}"))
    return sorted({u.rstrip(".") for u in found})


NPM = "https://registry.npmjs.org/"
PKG = json.loads((CLI / "package.json").read_text())
D = r"([A-Z][a-z]+ \d+, \d{4})"

# (entry, what is checked, what the entry says, what the source says)
CHECKS = [
    ("faf_cli_commands", "command names", lambda: names("faf_cli_commands", r"commands: ([^.]+)\."), cli_commands),
    ("faf_cli_commands", "number of commands", lambda: int(said("faf_cli_commands", r"has (\d+) commands")), lambda: len(cli_commands())),
    ("faf_app_types", "app type names", lambda: names("faf_app_types", r"has \d+: ([^.]+)\."),
     lambda: set(app_types())),
    ("faf_app_types", "number of app types", lambda: int(said("faf_app_types", r"has (\d+):")),
     lambda: len(app_types())),
    ("slots_33", "slots: documentation, library, most; goal and six W's in all", slots_said, slots_now),
    ("faf_tier_system", "tier symbols and ranges", tiers_said, tiers_now),
    ("faf_version_field", "faf_version in a new file", lambda: said("faf_version_field", r"written today say ([\d.]+?)\.(?:\s|$)"), new_file_version),
    ("faf_cli_runtime", "lowest Node version", lambda: said("faf_cli_runtime", r"Node (\d+) or later"), lambda: re.search(r"\d+", PKG["engines"]["node"])[0]),
    ("faf_licence", "licences", lambda: [said("faf_licence", r"under the (\w+) licence")] * 3, lambda: [licence("faf"), licence("faf-cli"), PKG["license"]]),
    ("bunx_faf_is_canonical", "the faf package is faf-cli", lambda: said("bunx_faf_is_canonical", r"runs (faf-cli)") and PKG["version"],
     lambda: get_json(NPM + "faf/latest")["version"]),
    ("iana_faf", "IANA date", lambda: said("iana_faf", rf"since {D}"), lambda: iana("faf")),
    ("iana_fafm", "IANA date", lambda: said("iana_fafm", rf"since {D}"), lambda: iana("fafm")),
    ("iana_fafa", "IANA date", lambda: said("iana_fafa", rf"since {D}"), lambda: iana("fafa")),
    ("faf_standard_status", "both are active drafts", lambda: said("faf_standard_status", r"(drafts, not finished standards)") and ["Active"] * 2,
     lambda: [draft("draft-wolfe-faf-format"), draft("draft-wolfe-faf-agent")]),
    ("faf_standard_status", "formats in the first draft", lambda: set(re.findall(r"faf\w*", said("faf_standard_status", r"faf-format covers ([^,]+),"))),
     lambda: draft_covers("draft-wolfe-faf-format")),
    ("faf_standard_status", "format in the second draft", lambda: set(re.findall(r"faf\w*", said("faf_standard_status", r"faf-agent covers (\.\w+)"))),
     lambda: draft_covers("draft-wolfe-faf-agent")),
    ("fafa_passport_paper", "Zenodo date", lambda: said("fafa_passport_paper", rf"on {D}"),
     lambda: day(get_json("https://zenodo.org/api/records/21951641")["metadata"]["publication_date"])),
    ("faf_mcp_tools", "tool names", lambda: set(re.split(r", | and ", said("faf_mcp_tools", r"tools are ([^.]+)\."))), pypi_tools),
    ("fafb_runtime", "faf-rust-sdk major version", lambda: said("fafb_runtime", r"faf-rust-sdk, version (\d+)"),
     lambda: major(get_json("https://crates.io/api/v1/crates/faf-rust-sdk")["crate"]["max_stable_version"])),
    ("fafb_runtime", "faf-wasm-sdk major version", lambda: said("fafb_runtime", r"faf-wasm-sdk, version (\d+)"), lambda: major(get_json(NPM + "faf-wasm-sdk/latest")["version"])),
    ("anthropic_mcp_2759", "merge date", lambda: said("anthropic_mcp_2759", rf"on {D}"),
     lambda: day(get_json("https://api.github.com/repos/modelcontextprotocol/servers/pulls/2759")["merged_at"])),
    ("faf_memory_plugin", "in the faf-plugins marketplace", lambda: bool(said("faf_memory_plugin", r"(Wolfe-Jam/faf-plugins)")),
     lambda: any(p["name"] == "faf-memory" for p in json.loads(get("https://raw.githubusercontent.com/Wolfe-Jam/faf-plugins/main/.claude-plugin/marketplace.json"))["plugins"])),
] + [
    (f"iana_{k}", "IANA date in `registered`", lambda k=k: day(str(ENTRIES[f"iana_{k}"]["registered"])), lambda k=k: iana(k)) for k in ("faf", "fafm", "fafa")
] + [
    ("format_family", f"IANA month, .{k}", lambda k=k: said("format_family", rf"(?m)^\.{k} .*in (\w+ \d{{4}})\."), lambda k=k: month(iana(k))) for k in ("faf", "fafm", "fafa")
] + [
    ("faf_creator", "IANA month", lambda: said("faf_creator", r"IANA in (\w+ \d{4})"), lambda: month(iana("faf"))),
] + [
    (e, a, lambda e=e, a=a: said(e, rf"({re.escape(a)})(?![\w/-])") and "works", lambda a=a: link("https://" + a))
    for e, a in [("grok_faf_mcp", "grok.faf.one"), ("mcpaas_live", "mcpaas.live"), ("builder_faf_one", "builder.faf.one"), ("fafa_role", "faf.one/agent")]
] + [("links", u, lambda: "works", lambda u=u: link(u)) for u in links()]


def show(v):
    return ", ".join(sorted(v)) if isinstance(v, set) else str(v)


def run(check):
    eid, what, entry_says, source_says = check
    try:
        a = entry_says()
    except Reworded as e:
        return "NOT FOUND", eid, what, str(e)
    except Exception as e:  # one broken entry must not hide the rest of the report
        return "NOT FOUND", eid, what, f"{type(e).__name__}: {e}"
    try:
        b = source_says()
    except Exception as e:  # any failure to read a source is reported, never passed over
        return "UNREADABLE", eid, what, f"{type(e).__name__}: {e}"
    if a == b:
        return "ok", eid, what, show(a)
    if isinstance(a, set) and isinstance(b, set):
        return "CHANGED", eid, what, f"only in the entry: {show(a - b) or 'none'}; only in the source: {show(b - a) or 'none'}"
    return "CHANGED", eid, what, f"entry says {show(a)}; source says {show(b)}"


def update_lists():
    """Rewrite the two lists that come from faf-cli, inside their entries. Nothing else changes."""
    source = Path(FILE).read_text(encoding="utf-8")
    updated = source
    try:
        commands, types = sorted(cli_commands()), app_types()
    except subprocess.SubprocessError:
        sys.exit(f"Nothing written: can't read the lists from faf-cli {PKG['version']} (it needs 8.18.0 or later)")
    for eid, count_and_list, new in [
        ("faf_cli_commands", r"(faf-cli has )\d+( commands\..*? The commands: )[^.]+(\.)", commands),
        ("faf_app_types", r"(faf-cli has )\d+(: )[^.]+(\.)", types),
    ]:
        block = re.search(rf"(?ms)^  - id: {eid}\n.*?(?=^  - id: |^  #|\Z)", updated)
        if not new or not block:
            sys.exit(f"{eid}: nothing written, because the entry or the list was not found")
        after, n = re.subn(count_and_list, lambda m: f"{m[1]}{len(new)}{m[2]}{', '.join(new)}{m[3]}", block[0])
        if n != 1:
            sys.exit(f"{eid}: nothing written, because the entry was reworded")
        if after != block[0]:
            after = re.sub(r'measured: "[^"]*"', f'measured: "{datetime.date.today()}"', after)
            updated = updated.replace(block[0], after)
            print(f"{eid}: updated from faf-cli {PKG['version']}")
    if updated == source:
        print(f"Both lists already match faf-cli {PKG['version']}.")
    else:
        Path(FILE).write_text(updated, encoding="utf-8")
    return 0


def main():
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(run, CHECKS))
    bad = [r for r in results if r[0] != "ok"]
    lines = [f"{len(results) - len(bad)} of {len(results)} facts match their sources."]
    lines += [f"- **{s}** `{e}`, {w}: {d}" for s, e, w, d in bad]
    print("\n".join(lines))
    if "-v" in os.environ.get("CHECK_FACTS", ""):
        print("\n".join(f"  ok {e}, {w}: {d[:90]}" for s, e, w, d in results if s == "ok"))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("## FAFipedia fact check\n\n" + "\n".join(lines) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(update_lists() if "--update-lists" in sys.argv else main())
