"""Every stub refuses loudly: gated stubs raise IngestBlockedError first, and all stubs
raise NotImplementedError pointing at the register once past the gate."""
import pytest

from cejcorpus import (
    archive,
    config,
    detect,
    dictionary,
    extract,
    frame,
    reliability,
    retrieve,
    storage,
)

GATED = [
    lambda cfg: storage.connect_r2(cfg),
    lambda cfg: storage.put_raw_html(None, "u", b"", cfg=cfg),
    lambda cfg: storage.get_raw_html(None, "k", cfg=cfg),
    lambda cfg: frame.discover_author_pages({}, cfg=cfg),
    lambda cfg: frame.assign_journalist_id("x", "o", cfg=cfg),
    lambda cfg: retrieve.media_cloud_search({}, cfg=cfg),
    lambda cfg: retrieve.gdelt_search({}, cfg=cfg),
    lambda cfg: retrieve.sitemap_urls({}, cfg=cfg),
    lambda cfg: retrieve.wayback_cdx("example.org", cfg=cfg),
    lambda cfg: retrieve.ingest_library_export("x.csv", cfg=cfg),
    lambda cfg: extract.article(b"", cfg=cfg),
    lambda cfg: extract.body_links(b"", cfg=cfg),
    lambda cfg: archive.save_page_now("https://x.example/", cfg=cfg),
    lambda cfg: archive.cdx_nearest("https://x.example/", "2024-01-01", cfg=cfg),
    lambda cfg: detect.llm_classify("", [], cfg=cfg),
]


@pytest.mark.parametrize("call", GATED)
def test_gated_stubs_refuse_before_clearance(call, example_cfg):
    with pytest.raises(config.IngestBlockedError):
        call(example_cfg)
    with pytest.raises(config.IngestBlockedError):
        call(None)


@pytest.mark.parametrize("call", GATED)
def test_gated_stubs_are_still_stubs_after_clearance(call, cleared_cfg):
    with pytest.raises(NotImplementedError, match="STUB"):
        call(cleared_cfg)


@pytest.mark.parametrize("call", [
    lambda: dictionary.curate_aliases(dictionary.SourceDictionary()),
    lambda: detect.reject_hallucinations([], ""),
    lambda: reliability.krippendorff_alpha(None),
    lambda: reliability.precision_recall(None, None),
])
def test_ungated_stubs_point_at_the_register(call):
    with pytest.raises(NotImplementedError, match=r"architecture\.md section 13"):
        call()
