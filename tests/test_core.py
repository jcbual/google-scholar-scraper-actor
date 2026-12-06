import unittest

from src.core import (
    SearchSource,
    build_search_url,
    detect_blocked_page,
    parse_attribution,
    parse_search_results,
    set_page_offset,
    stable_publication_id,
)


class ScholarParserTests(unittest.TestCase):
    def test_builds_filtered_search_url(self) -> None:
        url = build_search_url(
            "AI safety",
            language="en",
            sort_by="date",
            from_year=2022,
            to_year=2025,
            reviews_only=True,
            patents=False,
            document_type="pdf",
        )

        self.assertIn("q=AI+safety", url)
        self.assertIn("as_ylo=2022", url)
        self.assertIn("as_yhi=2025", url)
        self.assertIn("scisbd=1", url)
        self.assertIn("as_rr=1", url)
        self.assertIn("as_filetype=pdf", url)

    def test_updates_page_offset_without_losing_filters(self) -> None:
        url = set_page_offset(
            "https://scholar.google.com/scholar?q=graph&as_ylo=2024", 40
        )

        self.assertIn("start=40", url)
        self.assertIn("q=graph", url)
        self.assertIn("as_ylo=2024", url)

    def test_updates_profile_offset_with_profile_parameters(self) -> None:
        url = set_page_offset(
            "https://scholar.google.com/citations?user=abc&hl=en", 100
        )

        self.assertIn("user=abc", url)
        self.assertIn("hl=en", url)
        self.assertIn("cstart=100", url)
        self.assertIn("pagesize=100", url)
        self.assertNotIn("&start=100", url)

    def test_detects_common_block_pages(self) -> None:
        self.assertTrue(
            detect_blocked_page(
                "<html>Our systems have detected unusual traffic from your "
                "computer network.</html>"
            )
        )
        self.assertFalse(detect_blocked_page("<div class='gs_r'></div>"))

    def test_parses_attribution(self) -> None:
        authors, publication, year = parse_attribution(
            "A Smith, B Jones - Nature, 2024 - nature.com"
        )

        self.assertEqual(authors, ["A Smith", "B Jones"])
        self.assertEqual(publication, "Nature")
        self.assertEqual(year, 2024)

    def test_parses_result_metadata(self) -> None:
        html = """
        <div class="gs_r gs_or gs_scl" data-cid="abc123">
          <div class="gs_ggs"><a href="/paper.pdf">[PDF] example.com</a></div>
          <h3 class="gs_rt"><a href="https://example.com/paper">A useful paper</a></h3>
          <div class="gs_a">A Smith, B Jones - Research Journal, 2025 - example.com</div>
          <div class="gs_rs">A concise <b>research</b> summary.</div>
          <div class="gs_fl">
            <a href="/scholar?cites=99">Cited by 42</a>
            <a href="/scholar?q=related:abc123:scholar.google.com/">Related articles</a>
            <a href="/scholar?cluster=99">All 3 versions</a>
          </div>
        </div>
        <button class="gs_btnPR gs_in_ib gs_btn_half gs_ico_nav_next"></button>
        """
        source = SearchSource(
            label="useful research",
            url="https://scholar.google.com/scholar?q=useful+research",
            source_type="search",
            query="useful research",
        )

        items, has_next = parse_search_results(html, source, 20)

        self.assertTrue(has_next)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["result_position"], 21)
        self.assertEqual(item["title"], "A useful paper")
        self.assertEqual(item["authors"], ["A Smith", "B Jones"])
        self.assertEqual(item["publication"], "Research Journal")
        self.assertEqual(item["year"], 2025)
        self.assertEqual(item["cited_by_count"], 42)
        self.assertEqual(item["versions_count"], 3)
        self.assertEqual(item["document_type"], "PDF")
        self.assertEqual(item["cluster_id"], "99")

    def test_parses_author_profile_publication(self) -> None:
        html = """
        <div id="gsc_prf_in">Ada Researcher</div>
        <div class="gsc_prf_il">Example University</div>
        <a class="gsc_prf_inta">Machine Learning</a>
        <table id="gsc_rsb_st">
          <tr><td class="gsc_rsb_sth">Citations</td><td class="gsc_rsb_std">123</td></tr>
        </table>
        <tr class="gsc_a_tr" id="article-1">
          <td class="gsc_a_t">
            <a class="gsc_a_at" href="/citations?view_op=view_citation&citation_for_view=1">Profile paper</a>
            <div class="gs_gray">A Researcher, B Scientist</div>
            <div class="gs_gray">Science Journal, 2024</div>
          </td>
          <td><a class="gsc_a_ac" href="/scholar?cites=1">9</a></td>
          <td class="gsc_a_y">2024</td>
        </tr>
        """
        source = SearchSource(
            label="Ada Researcher",
            url="https://scholar.google.com/citations?user=abc&hl=en",
            source_type="author_profile",
        )

        items, _ = parse_search_results(html, source, 0)

        self.assertEqual(items[0]["title"], "Profile paper")
        self.assertEqual(items[0]["year"], 2024)
        self.assertEqual(items[0]["cited_by_count"], 9)
        self.assertEqual(items[0]["author_profile"]["name"], "Ada Researcher")
        self.assertEqual(items[0]["author_profile"]["metrics"]["citations"], 123)

    def test_stable_id_prefers_cluster(self) -> None:
        first = {"cluster_id": "abc", "title": "First"}
        duplicate = {"cluster_id": "abc", "title": "Different title"}

        self.assertEqual(stable_publication_id(first), stable_publication_id(duplicate))


if __name__ == "__main__":
    unittest.main()
