from groundlint.extract import parse_document


def claims(text: str) -> list:
    return parse_document(text).claims


def test_every_citation_style_resolves_to_urls() -> None:
    document = parse_document(
        "Inline [fact](https://a.example/1) is here today.\n"
        "Numbered evidence exists for this claim [1].\n"
        "Footnoted evidence exists for this claim.[^n]\n"
        "A bare link supports this claim https://a.example/bare.\n"
        "The paper has DOI: 10.1000/xyz123 as its identifier.\n"
        "Attention was introduced years ago (arXiv:1706.03762).\n"
        "Python is widely used today (Van Rossum et al., 2019).\n\n"
        "[^n]: See https://a.example/note\n\n"
        "## References\n\n"
        "1. First source. https://a.example/ref1\n"
        "2. Van Rossum, G. (2019). History. https://a.example/rossum\n"
    )
    assert [c.urls for c in document.claims] == [
        ["https://a.example/1"],
        ["https://a.example/ref1"],
        ["https://a.example/note"],
        ["https://a.example/bare"],
        ["https://doi.org/10.1000/xyz123"],
        ["https://arxiv.org/abs/1706.03762"],
        ["https://a.example/rossum"],
    ]
    assert document.claims[0].text == "Inline fact is here today."
    assert document.claims[3].text == "A bare link supports this claim."


def test_reference_entries_are_not_claims_and_dangling_markers_are_kept() -> None:
    result = claims("The figure rose last year [7].\n\nSources:\n1. https://a.example/x\n")
    assert len(result) == 1
    assert result[0].dangling == ["[7]"] and result[0].urls == []


def test_source_line_backs_the_paragraph_above() -> None:
    result = claims("Sales rose in May. Costs fell in June.\nSource: https://a.example/s\n")
    assert [c.urls for c in result] == [["https://a.example/s"]] * 2


def test_quotes_blockquotes_and_tables() -> None:
    result = claims(
        'The report says "growth will continue next year" in its outlook.\n\n'
        "> We ship to one hundred sites.\n> — Maya Chen\n\n"
        "| Metric | Value |\n|---|---|\n| Staff | 310 |\n"
    )
    assert result[0].quotes == ["growth will continue next year"]
    assert result[1].text == "Quote attributed to Maya Chen: “We ship to one hundred sites.”"
    assert result[1].quotes == ["We ship to one hundred sites."]
    assert result[2].text == "Metric: Staff; Value: 310"


def test_titles_in_quotes_are_not_treated_as_quotations() -> None:
    assert claims('He wrote "The Art of Computer Programming" in 1968.')[0].quotes == []


def test_chatter_is_skipped_and_lead_ins_give_context() -> None:
    document = parse_document(
        "Here is the summary you asked for.\n\n"
        "Would you like more detail?\n\n"
        "The annual report highlights:\n\n- Revenue grew 31 percent.\n- Staff reached 310.\n"
    )
    assert [c.text for c in document.claims] == ["Revenue grew 31 percent.", "Staff reached 310."]
    assert "annual report highlights" in document.claims[0].context
    assert document.skipped == 3


def test_code_blocks_front_matter_and_images_are_ignored() -> None:
    text = "---\ntitle: x\n---\n```\nx = 1 https://a.example/code\n```\n![chart](https://a.example/i.png)\n"
    document = parse_document(text)
    assert document.claims == [] and document.url_lines == {}


def test_ignore_comment_skips_following_paragraph_only() -> None:
    document = parse_document(
        "<!-- groundlint-ignore -->\n"
        "Revenue grew 999 percent [source](https://dead.example/404).\n"
        "The second line of the ignored paragraph is skipped too.\n\n"
        "Revenue grew 31 percent in 2024.\n"
    )
    assert [c.text for c in document.claims] == ["Revenue grew 31 percent in 2024."]
    assert document.url_lines == {}
    assert document.skipped == 2


def test_ignore_comment_allows_blank_line_and_reason() -> None:
    document = parse_document(
        "<!-- groundlint-ignore: intentional mistake -->\n\n"
        "The sun orbits the earth every 24 hours.\n\n"
        "Water boils at 100 degrees Celsius.\n"
    )
    assert [c.text for c in document.claims] == ["Water boils at 100 degrees Celsius."]
    assert document.skipped == 1


def test_ignore_comment_covers_quotes_and_tables_but_not_across_headings_or_code() -> None:
    document = parse_document(
        "<!-- groundlint-ignore -->\n"
        "> We ship to one hundred sites every day.\n> — Maya Chen\n\n"
        "<!-- groundlint-ignore -->\n"
        "| Metric | Value |\n|---|---|\n| Staff | 310 |\n\n"
        "<!-- groundlint-ignore -->\n"
        "## Next section\n\n"
        "Revenue reached 12 million in 2025.\n\n"
        "```markdown\n<!-- groundlint-ignore -->\n```\n\n"
        "Costs fell 8 percent in 2025.\n"
    )
    assert [c.text for c in document.claims] == [
        "Revenue reached 12 million in 2025.",
        "Costs fell 8 percent in 2025.",
    ]


def test_ignored_paragraph_not_counted_in_pipeline_results_and_renders_html() -> None:
    from groundlint.models import Page, SourceDoc, Verdict
    from groundlint.pipeline import verify
    from groundlint.report import html_report

    source = SourceDoc("memo.txt", "text", [Page("Revenue grew 31 percent in 2024.", 1)])
    text = (
        "<!-- groundlint-ignore -->\n"
        "Revenue fell 99 percent in 1800 [dead](https://dead.example/404).\n\n"
        "Revenue grew 31 percent in 2024.\n"
    )
    report = verify(text, "report.md", documents=[source], fetcher=None)
    assert len(report.results) == 1
    assert report.results[0].verdict is Verdict.VERIFIED
    assert report.links == []
    assert report.skipped == 1
    html = html_report.render(report)
    assert "Revenue fell 99 percent in 1800" in html
