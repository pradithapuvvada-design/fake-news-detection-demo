"""
Analysis pipeline. `analyze()` keeps the original contract: input in, `AnalysisResult` out.

  1. scrape        -> services/scraper.py            (FR-003, FR-010)   URL input only
  2. linguistic    -> services/linguistic.py         (FR-013)
  3. domain        -> services/domain_reputation.py  (FR-014)
  4. classifier    -> ml/classifier.py               (FR-004, FR-012)   RoBERTa or baseline
  5. stylometric   -> ml/stylometric.py
  6. ensemble      -> ml/ensemble.py                 (FR-011)
  7. explain       -> ml/explain.py                  (FR-005)           runs after the verdict is known

`on_status(status)` and `on_partial(result)` let the job runner report progress (FR-015): the verdict
is published before the slower word-level explanation finishes.
"""
import logging
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml import explain as explain_module
from app.ml import stylometric
from app.ml.classifier import get_classifier
from app.ml.ensemble import combine, to_verdict
from app.schemas.analysis import (
    AnalysisResult,
    ComponentScores,
    DomainInfo,
    InputType,
    JobStatus,
    ScrapedMeta,
)
from app.services import domain_reputation, linguistic, scraper
from app.services.language import looks_english

log = logging.getLogger(__name__)


class PipelineError(Exception):
    """A failure the user can understand and act on (message is shown in the UI)."""


@dataclass
class PipelineOutput:
    result: AnalysisResult
    analyzed_text: str
    url: str | None = None
    domain: str | None = None


def run_pipeline(
    input_type: InputType,
    content: str,
    *,
    db: Session | None = None,
    on_status: Callable[[JobStatus], None] | None = None,
    on_partial: Callable[[AnalysisResult], None] | None = None,
) -> PipelineOutput:
    status = on_status or (lambda _s: None)
    settings = get_settings()

    scraped: scraper.ScrapedArticle | None = None
    text = content
    domain_name: str | None = None
    final_url: str | None = None

    if input_type == InputType.url:
        status(JobStatus.scraping)
        try:
            scraped = scraper.fetch_article(content)
        except scraper.ScrapeError as exc:
            raise PipelineError(f"{exc} Paste the article text instead.") from exc
        final_url = scraped.url
        domain_name = urlparse(scraped.url).hostname
        text = f"{scraped.title}. {scraped.text}" if scraped.title else scraped.text
        if not looks_english(text):
            raise PipelineError("This page does not look like English text. Only English is supported.")

    status(JobStatus.analyzing)
    classifier = get_classifier()
    indicators = linguistic.analyze_text(input_type, text if input_type != InputType.url else scraped.text,
                                         headline=scraped.title if scraped else None)  # fmt: skip
    domain = domain_reputation.lookup(domain_name, db) if domain_name else DomainInfo()
    components = ComponentScores(
        roberta=round(classifier.predict_real(text), 4),
        stylometric=round(stylometric.predict_real(text), 4),
        domain=domain.trust_score,
    )
    score = combine(components.roberta, components.stylometric, components.domain)

    meta = None
    if scraped:
        preview = scraped.text[:300].strip()
        meta = ScrapedMeta(title=scraped.title, author=scraped.author, publish_date=scraped.publish_date,
                           text_preview=preview)  # fmt: skip

    result = AnalysisResult(
        verdict=to_verdict(score),
        score=score,
        components=components,
        indicators=indicators,
        domain=domain,
        shap_tokens=[],
        scraped=meta,
        model_version=settings.model_version or classifier.version,
    )
    if on_partial:
        on_partial(result)

    status(JobStatus.explaining)
    try:
        result.shap_tokens = explain_module.explain(text)
    except Exception:  # noqa: BLE001 - an explanation failure must never hide the verdict (NFR-R-02)
        log.exception("Explanation failed; returning the verdict without highlights")
    return PipelineOutput(result=result, analyzed_text=text, url=final_url, domain=domain_name)


def analyze(input_type: InputType, content: str) -> AnalysisResult:
    """Original contract: returns just the AnalysisResult."""
    return run_pipeline(input_type, content).result
