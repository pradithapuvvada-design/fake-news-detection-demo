"""
Analysis contract shared by API, workers, ML pipeline and frontend.

!! Change this file only through a pull request that both backend devs
!! and the frontend devs approve. Everything else is built against it.

Conventions
-----------
* score            : 0-100, probability the content is credible (higher = more real)
* component scores : 0-1 probability of REAL from each model (None if unavailable)
* shap weight      : > 0 pushes toward REAL (green), < 0 pushes toward FAKE (red)
"""
from enum import StrEnum
from urllib.parse import urlparse

from pydantic import BaseModel, Field, model_validator


class InputType(StrEnum):
    text = "text"
    headline = "headline"
    url = "url"


class Verdict(StrEnum):
    REAL = "REAL"
    FAKE = "FAKE"
    UNCERTAIN = "UNCERTAIN"


class JobStatus(StrEnum):
    queued = "queued"
    scraping = "scraping"
    analyzing = "analyzing"
    explaining = "explaining"
    done = "done"
    failed = "failed"


# ---------- request (FR-002, FR-009) ----------
class AnalyzeRequest(BaseModel):
    input_type: InputType
    content: str

    @model_validator(mode="after")
    def check_content(self):
        c = self.content.strip()
        if self.input_type == InputType.text and not 50 <= len(c) <= 50_000:
            raise ValueError("Text must be 50 to 50,000 characters.")
        if self.input_type == InputType.headline and not 10 <= len(c) <= 300:
            raise ValueError("Headline must be 10 to 300 characters.")
        if self.input_type == InputType.url:
            u = urlparse(c)
            if len(c) > 2048 or u.scheme not in ("http", "https") or not u.netloc:
                raise ValueError("Enter a valid http or https URL (max 2,048 characters).")
        self.content = c
        return self


# ---------- result pieces ----------
class ComponentScores(BaseModel):
    roberta: float | None = Field(None, ge=0, le=1)
    stylometric: float | None = Field(None, ge=0, le=1)
    domain: float | None = Field(None, ge=0, le=1)


class LinguisticIndicators(BaseModel):  # FR-013
    sensationalism: float = Field(..., ge=0, le=1)
    clickbait: bool | None = None  # only meaningful for headlines
    sentiment: str  # "negative" | "neutral" | "positive"
    sentiment_intensity: float = Field(..., ge=0, le=1)


class DomainInfo(BaseModel):  # FR-014
    domain: str | None = None
    available: bool = False  # False when WHOIS failed or no URL
    age_days: int | None = None
    list_type: str | None = None  # "trusted" | "flagged" | "neutral"
    trust_score: float | None = Field(None, ge=0, le=1)


class ShapToken(BaseModel):  # FR-005
    token: str
    weight: float = Field(..., ge=-1, le=1)


class ScrapedMeta(BaseModel):  # FR-003
    title: str | None = None
    author: str | None = None
    publish_date: str | None = None
    text_preview: str | None = None


class AnalysisResult(BaseModel):  # FR-004, FR-011
    verdict: Verdict
    score: float = Field(..., ge=0, le=100)
    components: ComponentScores
    indicators: LinguisticIndicators
    domain: DomainInfo
    shap_tokens: list[ShapToken] = []
    scraped: ScrapedMeta | None = None
    model_version: str
    cached: bool = False
    # Set when a Fact-Checker overrides the model verdict (FR-022). Optional, so older clients still work.
    verified_by_fact_checker: bool = False
    original_verdict: Verdict | None = None


# ---------- job envelope (FR-015) ----------
class JobResponse(BaseModel):
    job_id: str
    status: JobStatus
    result: AnalysisResult | None = None
    error: str | None = None
