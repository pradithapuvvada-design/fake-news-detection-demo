from app.ml import stylometric
from app.ml.classifier import chunk_words, get_classifier
from app.schemas.analysis import InputType
from app.services import domain_reputation, linguistic
from app.services.language import looks_english
from tests.conftest import ARTICLE, SENSATIONAL


def test_chunking_overlaps_and_keeps_short_text_whole():
    assert chunk_words("one two three") == ["one two three"]
    text = " ".join(f"w{i}" for i in range(1000))
    chunks = chunk_words(text, size=300, overlap=50)
    assert len(chunks) >= 4 and all(len(c.split()) <= 300 for c in chunks)
    assert chunks[0].split()[-50:] == chunks[1].split()[:50]  # overlap
    assert chunks[-1].split()[-1] == "w999"  # nothing lost at the end


def test_classifier_prefers_plain_reporting_and_explains_words():
    clf = get_classifier()
    assert clf.predict_real(ARTICLE) > clf.predict_real(SENSATIONAL)
    tokens = clf.explain(SENSATIONAL)
    assert tokens and max(abs(t.weight) for t in tokens) == 1.0
    worst = min(tokens, key=lambda t: t.weight)
    assert worst.weight < 0  # something pushes toward FAKE


def test_stylometric_heuristic_orders_texts():
    assert stylometric.heuristic_score(ARTICLE) > stylometric.heuristic_score(SENSATIONAL)
    assert 0 < stylometric.predict_real(ARTICLE) < 1


def test_language_check():
    assert looks_english(ARTICLE)
    assert not looks_english("Это длинный русский текст о политике и экономике страны сегодня.")
    assert not looks_english("El gobierno anunció hoy nuevas medidas para la economía del país entero.")


def test_linguistic_indicators():
    ind = linguistic.analyze_text(InputType.text, SENSATIONAL)
    assert ind.sensationalism > 0.5 and ind.clickbait is None
    calm = linguistic.analyze_text(InputType.text, ARTICLE)
    assert calm.sensationalism < 0.1
    assert linguistic.sentiment("The attack killed many and the crisis caused fear and violence.")[0] == "negative"
    assert linguistic.sentiment("The council approved the plan.")[0] == "neutral"
    assert linguistic.is_clickbait("10 things doctors don't want you to know")


def test_domain_trust_scoring():
    assert domain_reputation.normalize_domain("WWW.Example.com.") == "example.com"
    assert domain_reputation._candidates("news.example.co.uk")[:2] == ["news.example.co.uk", "example.co.uk"]
    t = domain_reputation.trust_from
    assert t(None, 30, None) < t(None, 400, None) < t(None, 5000, None)  # younger = less trust
    assert t("flagged", None, None) == 0.1 and t("trusted", None, None) == 0.9
    assert t("flagged", None, 0.33) == 0.33  # manual score wins
    assert t(None, None, None) is None  # no signal -> component omitted from the ensemble
    assert domain_reputation.lookup(None).available is False
