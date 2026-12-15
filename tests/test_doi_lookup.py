"""Reading a paper from its DOI (oem.doi_lookup), with made-up Crossref and Unpaywall answers: no network."""
import json

from oem import doi_lookup as DL

RECORD = {"message": {
    "DOI": "10.9999/icecream.2026.1", "title": ["Love for <i>ice cream</i> in college students"],
    "author": [{"given": "Rosa", "family": "Example", "ORCID": "https://orcid.org/0000-0000-0000-0001"},
               {"given": "Sam", "family": "Sample"}],
    "published": {"date-parts": [[2026, 3, 1]]}, "container-title": ["Journal of Frozen Desserts"],
    "abstract": "<jats:title>Abstract</jats:title><jats:p>We measured love for ice cream.</jats:p>",
    "subject": ["Education"], "license": [{"URL": "https://creativecommons.org/licenses/by/4.0/"}],
    "link": [{"URL": "https://journal.example.org/pdf/1", "content-type": "application/pdf"}],
    "reference": [
        {"DOI": "10.9999/lics.2019", "author": "Gelato", "year": "2019",
         "article-title": "The Love for Ice Cream Scale"},
        {"DOI": "10.9999/cones.2020", "author": "Waffle", "year": "2020", "article-title": "Cones and identity"},
        {"DOI": "10.9999/stats.2018", "author": "Mean", "year": "2018", "article-title": "Robust statistics"},
        {"author": "Nobody", "year": "2001", "unstructured": "Nobody (2001). A book without a DOI."}]}}
TEXT = """Introduction
Ice cream is loved (Mean 2018).
Materials and methods
We used the Love for Ice Cream Scale (Gelato 2019) and two items from Waffle and Cone (2020).
Results
Students love ice cream.
"""


def fake(responses):
    calls = []

    def fetch(url, email="", accept="application/json", timeout=20, limit=5_000_000):
        calls.append(url)
        for start, answer in responses.items():
            if url.startswith(start):
                if isinstance(answer, Exception):
                    raise answer
                return answer, ""
        raise OSError("not found")
    fetch.calls = calls
    return fetch


def test_reads_the_crossref_record():
    paper = DL.crossref("https://doi.org/10.9999/icecream.2026.1", fetch=fake({DL.CROSSREF: json.dumps(RECORD).encode()}))
    assert paper["title"] == "Love for ice cream in college students"
    assert paper["authors"] == [{"name": "Example, Rosa", "orcid": "0000-0000-0000-0001"},
                                {"name": "Sample, Sam", "orcid": ""}]
    assert (paper["year"], paper["journal"], paper["abstract"]) == (2026, "Journal of Frozen Desserts",
                                                                     "We measured love for ice cream.")
    assert paper["open_license"] and paper["pdf_links"] == ["https://journal.example.org/pdf/1"]
    assert DL.citation(paper) == "Example & Sample (2026)"


def test_works_cited_in_the_methods_are_the_sources():
    paper = DL.parse_crossref(RECORD["message"])
    assert [r["doi"] for r in DL.source_references(paper, TEXT)] == ["10.9999/lics.2019", "10.9999/cones.2020"]
    # without the text: references whose titles name a scale or measure
    assert [r["doi"] for r in DL.source_references(paper, "")] == ["10.9999/lics.2019", "10.9999/cones.2020"]
    assert DL.ref_label(paper["references"][0]) == "Gelato 2019 · The Love for Ice Cream Scale"


def test_open_access_pdf_respects_robots_txt():
    paper = DL.parse_crossref(RECORD["message"])
    pdf = b"%PDF-1.7 made up"
    allowed = fake({"https://journal.example.org/robots.txt": b"User-agent: *\nAllow: /\n",
                    "https://journal.example.org/pdf/1": pdf})
    assert DL.open_access_pdf(paper, fetch=allowed) == (pdf, "https://journal.example.org/pdf/1")
    blocked = fake({"https://journal.example.org/robots.txt": b"User-agent: *\nDisallow: /pdf/\n",
                    "https://journal.example.org/pdf/1": pdf})
    body, why = DL.open_access_pdf(paper, fetch=blocked)
    assert body == b"" and "asks tools not to download" in why
    assert "https://journal.example.org/pdf/1" not in blocked.calls


def test_unpaywall_copy_and_closed_papers():
    closed = {**RECORD["message"], "license": [{"URL": "https://publisher.example/terms"}]}
    paper = DL.parse_crossref(closed)
    assert DL.open_access_pdf(paper, fetch=fake({})) == (b"", "no open-access copy was found")
    unpaywall = json.dumps({"best_oa_location": {"url_for_pdf": "https://repo.example.edu/1.pdf"}}).encode()
    fetch = fake({DL.UNPAYWALL: unpaywall, "https://repo.example.edu/robots.txt": OSError("none"),
                  "https://repo.example.edu/1.pdf": b"%PDF-1.4 x"})
    assert DL.open_access_pdf(paper, email="team@example.edu", fetch=fetch)[1] == "https://repo.example.edu/1.pdf"


def test_bad_doi():
    import pytest
    with pytest.raises(ValueError, match="isn't a DOI"):
        DL.crossref("not a doi", fetch=fake({}))
    with pytest.raises(ValueError, match="Crossref"):
        DL.crossref("10.9999/missing", fetch=fake({}))
