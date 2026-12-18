"""Rebuild pubs.json from PubMed: every record that lists a RE-JOIN UC2 award.

Runs weekly in GitHub Actions (see .github/workflows/refresh.yml).
Uses only the Python standard library.

To leave a paper off the site, add its PMID to exclude.txt (one per line).
"""
import json, re, sys, time, difflib, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GRANTS = ["UC2AR082186", "UC2AR082195", "UC2AR082196", "UC2AR082197", "UC2AR082200"]
KINDS = ["Review", "Editorial", "Randomized Controlled Trial", "Video-Audio Media"]
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


def get(endpoint, **params):
    params.update(tool="rejoin-publications", email="noreply@github.com")
    url = EUTILS + endpoint + "?" + urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except Exception as e:  # NCBI is occasionally flaky
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
        finally:
            time.sleep(0.4)  # stay under 3 requests/second


def search(grant):
    term = grant[3:] + "[gr]"  # e.g. AR082196[gr]
    data = json.loads(get("esearch.fcgi", db="pubmed", term=term, retmax=1000, retmode="json"))
    return data["esearchresult"]["idlist"]


def text(el):
    return "".join(el.itertext()).strip() if el is not None else ""


def ymd(el):
    if el is None:
        return None
    y = el.findtext("Year")
    if not y:
        md = el.findtext("MedlineDate") or ""
        m = re.match(r"(\d{4})(?:\s+(\w{3}))?", md)
        if not m:
            return None
        return f"{m.group(1)}-{MONTHS.get(m.group(2) or 'Jan', 1):02d}-01"
    mo = el.findtext("Month") or "1"
    mo = int(mo) if mo.isdigit() else MONTHS.get(mo[:3], 1)
    d = el.findtext("Day") or "1"
    return f"{y}-{mo:02d}-{int(d):02d}"


def parse(xml_bytes):
    out = []
    for art in ET.fromstring(xml_bytes).iter("PubmedArticle"):
        mc, a = art.find("MedlineCitation"), art.find("MedlineCitation/Article")
        pmid = mc.findtext("PMID")
        ids = {i.get("IdType"): (i.text or "").strip() for i in art.findall("PubmedData/ArticleIdList/ArticleId")}
        abstract = " ".join(
            ((t.get("Label") + ": ") if t.get("Label") else "") + text(t)
            for t in a.findall("Abstract/AbstractText")
        )
        authors = []
        for au in a.findall("AuthorList/Author"):
            name = f"{au.findtext('LastName') or ''} {au.findtext('Initials') or ''}".strip()
            authors.append(name or au.findtext("CollectiveName") or "")
        types = [text(t) for t in a.findall("PublicationTypeList/PublicationType")]
        jr = a.find("Journal")
        out.append(dict(
            pmid=pmid,
            doi=ids.get("doi"),
            pmc=ids.get("pmc"),
            title=text(a.find("ArticleTitle")).rstrip("."),
            abstract=abstract,
            journal=jr.findtext("ISOAbbreviation") or jr.findtext("Title"),
            date=ymd(a.find("ArticleDate")) or ymd(jr.find("JournalIssue/PubDate")),
            types=types,
            authors=[x for x in authors if x],
        ))
    return out


def build(records, grant_hits, exclude=()):
    """records: parsed PubMed records; grant_hits: {grant: [pmid, ...]}."""
    by_grant = {}
    for g, ids in grant_hits.items():
        for p in ids:
            by_grant.setdefault(p, []).append(g)
    recs = [r for r in records if r["pmid"] not in exclude and r.get("date")]
    for r in recs:
        r["preprint"] = "Preprint" in r["types"]
        r["kind"] = [k for k in r["types"] if k in KINDS]
        r["grants"] = sorted(by_grant.get(r["pmid"], []))
    # Link each preprint to its later journal version (same title, shared award, published later)
    pre = [r for r in recs if r["preprint"]]
    pub = [r for r in recs if not r["preprint"]]
    for p in pre:
        best, score = None, 0.0
        for j in pub:
            if j.get("preprint_of") or j["date"] < p["date"] or not set(p["grants"]) & set(j["grants"]):
                continue
            s = difflib.SequenceMatcher(None, p["title"].lower(), j["title"].lower()).ratio()
            if s > score:
                best, score = j, s
        if best and score >= 0.75:
            p["published_as"], best["preprint_of"] = best["pmid"], p["pmid"]
    keys = ["pmid", "doi", "pmc", "title", "abstract", "journal", "date", "preprint", "kind",
            "authors", "grants", "published_as", "preprint_of"]
    out = [{k: r[k] for k in keys if r.get(k) not in (None, [], "")} for r in recs]
    for r in out:
        r.setdefault("preprint", False)
    out.sort(key=lambda r: r["date"], reverse=True)
    return out


def main():
    exclude_file = ROOT / "exclude.txt"
    exclude = set()
    if exclude_file.exists():
        exclude = {l.split("#")[0].strip() for l in exclude_file.read_text().splitlines()} - {""}
    hits = {g: search(g) for g in GRANTS}
    pmids = sorted({p for ids in hits.values() for p in ids})
    if not pmids:
        sys.exit("PubMed returned no records; leaving pubs.json unchanged.")
    records = []
    for i in range(0, len(pmids), 100):
        records += parse(get("efetch.fcgi", db="pubmed", id=",".join(pmids[i:i + 100]), retmode="xml"))
    pubs = build(records, hits, exclude)
    old = ROOT / "pubs.json"
    if old.exists() and len(pubs) < 0.8 * len(json.loads(old.read_text())):
        sys.exit(f"Only {len(pubs)} records came back, far fewer than before; not overwriting.")
    old.write_text(json.dumps(pubs, separators=(",", ":"), ensure_ascii=False))
    (ROOT / "updated.json").write_text(json.dumps({"date": date.today().isoformat(), "records": len(pubs)}))
    print(f"{len(pubs)} records written.")


if __name__ == "__main__":
    main()
