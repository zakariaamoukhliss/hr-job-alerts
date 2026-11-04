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
# Real titles the first version dropped (15-day sweep, 2026-11-04, decisions.md): the widened rules must keep them.
WIDENED = [
    ("Recruitment & Training Lead", "core_recruiter"), ("Staffing specialist", "core_recruiter"),
    ("Headhunter Maroc", "core_recruiter"), ("Chasseur de têtes - Executive Search", "core_recruiter"),
    ("Talent Partner", "core_recruiter"), ("Talent Manager Senior", "other_hr"),
    ("Talent & Career Development Specialis H/F", "other_hr"), ("Coordinateur de carrière/Coordinatrice de carrière", "other_hr"),
    ("Learning Executive", "training"), ("Responsable Learning Factory", "training"), ("Conseiller formation", "training"),
    ("Agent pointage", "hr_generalist_admin"), ("Gestionnaire paye", "payroll_benefits"), ("Compensation & Benefits Analyst", "payroll_benefits"),
    ("Chef de projet SIRH - Technique (H/F)", "hr_systems"), ("HRIS Analyst", "hr_systems"), ("CHRO", "hr_management"),
    ("Chargé marque employeur", "other_hr"), ("Juriste droit social", "other_hr"),
]
NOT_HR = ["Business Developer", "Comptable", "Responsable Logistique", "Formateur Anglais", "Please enter job title", "",
          "Concours ENS Fès 2026 : Recrutement d'un Technicien", "Concours de Recrutement d'un Administrateur", "Recrutement massif centre d'appels",
          # still out on purpose after the widening
          "Recrutement de 20 conseillers clientèle", "Strategic Sourcing Manager", "Procurement Specialist", "Développeur ServiceNow HRSD (F/H)",
          "Front Office Manager", "Hotel Manager", "General Accountant", "Local Occupational Health, Safety & Wellbeing Officer",
          "Executive Office & Quality Manager"]


# Hire ads for some OTHER role, real titles from Indeed Morocco (24 h sweep on 2026-11-04 and the Phase 0 spike) and one from
# LinkedIn. The widened recruitment rules used to label every one of them "Recruiter / TA" (docs/decisions.md).
HIRE_ADS = [
    "CDI À MARRAKECH | CONSEILLER(ÈRE) CLIENTÈLE | RECRUTEMENT URGENT", "Offre de recrutement — mobilier de bureau",
    "RECRUTEMENT DE CHARGÉ(E)S DE CLIENTÈLE ITALOPHONES EN RÉCEPTION D’APPELS – SALAIRE FIXE + PRIMES", "RECRUTEMENT – ASSURANCE AICH",
    "RECRUTEMENT – AUDIT & CONTRÔLE", "RECRUTEMENT – CHARGÉ(E)S DE CLIENTÈLE EN ASSURANCE", "RECRUTEMENT – POSTE ACCUEIL",
    "RECRUTEMENT – RESTAURANT MANAGER (Tanger)", "RECRUTEMENT – RÉCEPTIONNISTE HÔTEL (H/F)", "RECRUTEMENT – THÉRAPEUTE",
    "Recrutement Responsable Financier / Comptable", "Recrutement chargés de clientèle – marché belge –",
    "Recrutement commerciaux en télévente – 6 000 dh fixe + primes déplafonnées", "Recrutement de commerciaux sédentaires",
    "Recrutement de prÉparateurs de commandes", "Recrutement immédiat // vous parlez francais ! rejoignez notre équipe",
    "Recrutement immédiat : Experts en assurance décennale", "Recrutement setters professionnels",
    "Recrutement téléconseillers débutants (4000dhs + primes déplafonnées ) H/F",
    "Recrutement téléconseillers débutants et experts (salaire intéressant+ primes déplafonnées ) H/F",
    "Recrutement – chargÉ(e)s de clientÈle en assurance", "Recrutement – conseiller assurance(kenitra)",
    "Recrutement – conseillers clientèle recouvrement", "Téléconseillers francophones/débutants acceptés/recrutement immédiat",
]
# Real HR jobs that look similar and must stay (the last four are constructed to probe the edges of the exclusion).
KEEP_NEXT_TO_ADS = [
    ("Recrutement de Responsable des Ressources Humaines", "core_recruiter"), ("OFFRE D’EMPLOI : CHARGÉ(E) DE RECRUTEMENT", "core_recruiter"),
    ("On recrute une Chargé de recrutement", "core_recruiter"), ("Chargé(e) RH & Recrutement - Contrat ANAPEC Idmaj - Casablanca", "core_recruiter"),
    ("Stage pré-embauche Agent recrutement", "core_recruiter"), ("Stagiaire en Recrutement (H/F)", "core_recruiter"),
    ("Responsable du recrutement TI — Spécialiste en acquisition de talents IT", "core_recruiter"),
    ("Recrutement immédiat : Chargé(e) de recrutement", "core_recruiter"), ("Chargé(e) de recrutement - URGENT", "core_recruiter"),
    ("Responsable RH – recrutement urgent", "core_recruiter"), ("Offre de recrutement - Chargé RH", "core_recruiter"),
]


@pytest.mark.parametrize("title,family", CASES + WIDENED)
def test_primary_family(titles, title, family):
    assert titles.classify(title)[0] == family


@pytest.mark.parametrize("title", NOT_HR)
def test_not_hr(titles, title):
    assert titles.classify(title) == []


@pytest.mark.parametrize("title", HIRE_ADS)
def test_hire_ads_for_other_roles_are_not_hr_jobs(titles, title):
    assert titles.classify(title) == []


@pytest.mark.parametrize("title,family", KEEP_NEXT_TO_ADS)
def test_hr_jobs_that_look_like_hire_ads_stay(titles, title, family):
    assert titles.classify(title)[0] == family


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


def test_remote_is_not_a_city(settings):
    """Indeed puts "Remote" where the city should be. The location text keeps it; the city column does not."""
    c = settings.search.country
    P = lambda s: parse_location(s, c.tokens, c.regions)
    assert P("Remote, Morocco").city is None and P("Remote, Morocco").country_ok is True
    assert P("Rabat, Rabat-Salé-Kénitra, Morocco").city == "Rabat"
