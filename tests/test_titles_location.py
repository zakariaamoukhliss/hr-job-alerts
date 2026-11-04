import pytest

from hr_job_alerts.location import parse_location
from hr_job_alerts.titles import fold

CASES = [
    ("Chargé de Recrutement H/F", "core_recruiter"), ("Talent Acquisition Specialist", "core_recruiter"), ("Recruteur IT", "core_recruiter"),
    ("Chargé de recherche en Recrutement Junior - H/F", "core_recruiter"), ("Assistant(e) recrutement", "recruitment_support"),
    ("Recruitment Coordinator", "recruitment_support"), ("Sourceur", "sourcing"), ("HR Business Partner", "hr_business_partner"),
    ("Gestionnaire de paie", "payroll_benefits"), ("Chargé de formation", "training"), ("Directeur des Ressources Humaines", "hr_management"),
    ("Responsable ressources humaine", "hr_management"), ("Assistante RH", "hr_generalist_admin"), ("Stage RH", "hr_generalist_admin"),
    ("Employer Branding Manager", "other_hr"), ("Stagiaire PFE – People Strategy & Transformation", "other_hr"),
]
NOT_HR = ["Business Developer", "Comptable", "Responsable Logistique", "Formateur Anglais", "Please enter job title", "",
          "Concours ENS Fès 2026 : Recrutement d'un Technicien", "Concours de Recrutement d'un Administrateur", "Recrutement massif centre d'appels"]


@pytest.mark.parametrize("title,family", CASES)
def test_primary_family(titles, title, family):
    assert titles.classify(title)[0] == family


@pytest.mark.parametrize("title", NOT_HR)
def test_not_hr(titles, title):
    assert titles.classify(title) == []


def test_every_family_has_a_label(titles, settings):
    assert all(titles.label(f.name) == f.label for f in settings.search.families)


def test_fold_accents_and_punctuation():
    assert fold("  Chargé(e) de RECRUTEMENT – H/F ") == "charge e de recrutement h f"


def test_location(settings):
    c = settings.search.country
    P = lambda s: parse_location(s, c.tokens, c.regions)
    assert (P("Casablanca, Casablanca-Settat, Morocco").city, P("Casablanca, Casablanca-Settat, Morocco").country_ok) == ("Casablanca", True)
    assert P("Casablanca-Settat, Morocco").city is None            # a region, not a city
    assert P("Prefecture of Casablanca, Casablanca-Settat, Morocco").city == "Casablanca"
    assert P("Casablanca Metropolitan Area").city == "Casablanca" and P("Casablanca Metropolitan Area").country_ok is None
    assert P("Morocco").country_ok is True and P("Morocco").city is None
    assert P("Paris, Île-de-France, France").country_ok is False   # another country: dropped by the pipeline
    assert P("").country_ok is None and P(None).country_ok is None  # no signal: kept, the query is scoped to Morocco
