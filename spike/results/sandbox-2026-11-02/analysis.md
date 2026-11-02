
## indeed: per query

| query | rows | requests | statuses | Morocco | HR title | cap hit | secs |
|---|---|---|---|---|---|---|---|
| S1_168h | 74 | 2 | {'200': 2} | 74 (100%) | 49 (66%) | no | 1.4 |
| S1_24h_loc | 5 | 2 | {'200': 2} | 5 (100%) | 5 (100%) | no | 0.8 |
| S1_24h_noloc | 5 | 2 | {'200': 2} | 5 (100%) | 5 (100%) | no | 0.9 |
| S1_720h | 300 | 3 | {'200': 3} | 300 (100%) | 230 (77%) | yes | 3.2 |
| S2_720h_chargé_de_recrutement | 200 | 2 | {'200': 2} | 200 (100%) | 87 (44%) | yes | 2.2 |
| S2_720h_recruiter | 17 | 2 | {'200': 2} | 17 (100%) | 4 (24%) | no | 0.9 |
| S2_720h_recruteur | 113 | 5 | {'200': 5} | 113 (100%) | 13 (12%) | no | 2.8 |
| S2_720h_talent_acquisition | 20 | 2 | {'200': 2} | 20 (100%) | 9 (45%) | no | 1.2 |
| S3_168h_HR_business_partner | 1 | 2 | {'200': 2} | 1 (100%) | 1 (100%) | no | 0.7 |
| S3_168h_assistant_RH | 20 | 2 | {'200': 2} | 20 (100%) | 16 (80%) | no | 0.9 |
| S3_168h_chargé_de_formation | 100 | 1 | {'200': 1} | 100 (100%) | 12 (12%) | yes | 1.3 |
| S3_168h_gestionnaire_de_paie | 3 | 2 | {'200': 2} | 3 (100%) | 3 (100%) | no | 0.7 |
| S3_168h_sourcer | 0 | 1 | {'200': 1} | 0 (n/a) | 0 (n/a) | no | 0.5 |
| S4_168h_OR_all | 105 | 3 | {'200': 3} | 105 (100%) | 55 (52%) | no | 2.0 |
| S5_canary_168h_OR_core | 41 | 2 | {'200': 2} | 41 (100%) | 9 (22%) | no | 1.1 |
| S5_canary_24h_nokeyword | 20 | 1 | {'200': 1} | 20 (100%) | 0 (0%) | yes | 1.2 |

### indeed: unique Morocco postings with an HR title, union of all queries (age from date_posted)

| family | total | <=1 day | <=7 days | <=30 days | undated |
|---|---|---|---|---|---|
| core_recruiter | 51 | 2 | 15 | 51 | 0 |
| recruitment_support | 1 | 0 | 0 | 1 | 0 |
| sourcing | 0 | 0 | 0 | 0 | 0 |
| hr_business_partner | 1 | 0 | 0 | 1 | 0 |
| hr_generalist_admin | 116 | 3 | 23 | 116 | 0 |
| payroll_benefits | 36 | 2 | 13 | 36 | 0 |
| training | 6 | 0 | 3 | 6 | 0 |
| hr_management | 35 | 1 | 7 | 35 | 0 |
| other_hr | 49 | 3 | 13 | 49 | 0 |
| ALL | 295 | 11 | 74 | 295 | 0 |

Buckets use `date_posted` (date-only). Queries that hit their `results_wanted` cap make these lower bounds.

### indeed: server-side window counts for 'ressources humaines' (all rows / Morocco / HR title)

| query | window h | rows | Morocco | HR title |
|---|---|---|---|---|
| S1_168h | 168 | 74 | 74 | 49 |
| S1_24h_loc | 24 | 5 | 5 | 5 |
| S1_24h_noloc | 24 | 5 | 5 | 5 |
| S1_720h | 720 | 300 | 300 | 230 |

### indeed: is the server-side window honoured? (age in days from date_posted)

| query | window h | rows | max age (days) | age histogram 0/1/2/3-7/8+ |
|---|---|---|---|---|
| S1_168h | 168 | 74 | 11 | [4, 3, 1, 65, 1] |
| S1_24h_loc | 24 | 5 | 1 | [4, 1, 0, 0, 0] |
| S1_24h_noloc | 24 | 5 | 1 | [4, 1, 0, 0, 0] |
| S1_720h | 720 | 300 | 53 | [1, 2, 1, 52, 244] |
| S2_720h_chargé_de_recrutement | 720 | 200 | 29 | [3, 4, 2, 67, 124] |
| S2_720h_recruiter | 720 | 17 | 28 | [0, 0, 1, 6, 10] |
| S2_720h_recruteur | 720 | 113 | 27 | [5, 4, 1, 21, 82] |
| S2_720h_talent_acquisition | 720 | 20 | 26 | [0, 1, 0, 5, 14] |
| S3_168h_HR_business_partner | 168 | 1 | 0 | [1, 0, 0, 0, 0] |
| S3_168h_assistant_RH | 168 | 20 | 11 | [1, 2, 0, 16, 1] |
| S3_168h_chargé_de_formation | 168 | 100 | 7 | [11, 8, 3, 78, 0] |
| S3_168h_gestionnaire_de_paie | 168 | 3 | 6 | [1, 0, 0, 2, 0] |
| S3_168h_sourcer | 168 | 0 | n/a | [0, 0, 0, 0, 0] |
| S4_168h_OR_all | 168 | 105 | 11 | [7, 8, 2, 87, 1] |
| S5_canary_168h_OR_core | 168 | 41 | 7 | [5, 4, 2, 30, 0] |
| S5_canary_24h_nokeyword | 24 | 20 | 0 | [20, 0, 0, 0, 0] |

### indeed: country and city reliability (all unique rows)

- rows: 691; Morocco signal: 691; foreign: 0; no country signal: 0
- Morocco rows with an empty city (region code only, e.g. '6, MA'): 19 of 691 (3%)
- Casablanca share of Morocco rows with a city: 308 of 672
- top cities: {'Casablanca': 308, 'Rabat': 82, 'Marrakech': 60, 'Tanger': 45, 'Agadir': 31, 'Fès': 19, 'Kénitra': 17, 'Meknès': 11}
- empty-city rows whose description mentions Casablanca (transient flag): 6 of 19
- region codes on empty-city rows: {'6': 17, '3': 1, '4': 1}

### indeed: same-source twins (same company, same normalised title, different id; HR rows)

- groups with more than one id: 6; extra ids: 6 of 295 HR rows
- anonymous (no company) HR rows: 92; with company field literally empty: 92

### indeed: non-200 responses, errors and JobSpy log lines

- non-200 or failed requests: 0
  - JobSpy INFO x34: search page: N / N
  - JobSpy INFO x16: finished scraping
  - JobSpy INFO x12: found no jobs on page: N
- queries that raised: none

## linkedin: per query

| query | rows | requests | statuses | Morocco | HR title | cap hit | secs |
|---|---|---|---|---|---|---|---|
| S6_24h_ressources_humaines | 17 | 3 | {'200': 2, '429': 1} | 11 (65%) | 8 (47%) | no | 12.2 |

### linkedin: unique Morocco postings with an HR title, union of all queries (age from date_posted)

| family | total | <=1 day | <=7 days | <=30 days | undated |
|---|---|---|---|---|---|
| core_recruiter | 0 | 0 | 0 | 0 | 0 |
| recruitment_support | 0 | 0 | 0 | 0 | 0 |
| sourcing | 0 | 0 | 0 | 0 | 0 |
| hr_business_partner | 1 | 0 | 0 | 0 | 1 |
| hr_generalist_admin | 0 | 0 | 0 | 0 | 0 |
| payroll_benefits | 5 | 0 | 0 | 0 | 5 |
| training | 0 | 0 | 0 | 0 | 0 |
| hr_management | 1 | 0 | 0 | 0 | 1 |
| other_hr | 1 | 0 | 0 | 0 | 1 |
| ALL | 8 | 0 | 0 | 0 | 8 |

Buckets use `date_posted` (date-only). Queries that hit their `results_wanted` cap make these lower bounds.

### linkedin: server-side window counts for 'ressources humaines' (all rows / Morocco / HR title)

| query | window h | rows | Morocco | HR title |
|---|---|---|---|---|
| S6_24h_ressources_humaines | 24 | 17 | 11 | 8 |

### linkedin: is the server-side window honoured? (age in days from date_posted)

| query | window h | rows | max age (days) | age histogram 0/1/2/3-7/8+ |
|---|---|---|---|---|
| S6_24h_ressources_humaines | 24 | 17 | n/a | [0, 0, 0, 0, 0] |

### linkedin: country and city reliability (all unique rows)

- rows: 17; Morocco signal: 11; foreign: 0; no country signal: 6
- Morocco rows with an empty city (region code only, e.g. '6, MA'): 0 of 11 (0%)
- Casablanca share of Morocco rows with a city: 4 of 11
- top cities: {'Casablanca': 4, 'Rabat': 3, 'Casablanca-Settat': 2, 'Prefecture of Casablanca': 1, 'arrondissement de Fès-Médina': 1}

### linkedin: same-source twins (same company, same normalised title, different id; HR rows)

- groups with more than one id: 0; extra ids: 0 of 8 HR rows
- anonymous (no company) HR rows: 0; with company field literally empty: 0

### linkedin: non-200 responses, errors and JobSpy log lines

- non-200 or failed requests: 1
  - S6_24h_ressources_humaines: status=429  '<html><head>\n    <meta http-equiv="refresh" content="1;url=https://www.linkedin.com" />\n    <script type="text/javascrip'
  - JobSpy INFO x3: search page: N / N
  - JobSpy ERROR x1: N Response - Blocked by LinkedIn for too many requests
- queries that raised: none

## indeed: request cost and paging

| query | rows | requests | per-request results | next_cursor |
|---|---|---|---|---|
| S1_168h | 74 | 2 | [74, 74] | [False, False] |
| S1_24h_loc | 5 | 2 | [5, 5] | [False, False] |
| S1_24h_noloc | 5 | 2 | [5, 5] | [False, False] |
| S1_720h | 300 | 3 | [100, 100, 100] | [True, True, True] |
| S2_720h_chargé_de_recrutement | 200 | 2 | [100, 100] | [True, True] |
| S2_720h_recruiter | 17 | 2 | [17, 17] | [False, False] |
| S2_720h_recruteur | 113 | 5 | [100, 10, 100, 12, 100] | [True, False, True, False, True] |
| S2_720h_talent_acquisition | 20 | 2 | [20, 20] | [False, False] |
| S3_168h_HR_business_partner | 1 | 2 | [1, 1] | [False, False] |
| S3_168h_assistant_RH | 20 | 2 | [20, 20] | [False, False] |
| S3_168h_chargé_de_formation | 100 | 1 | [100] | [True] |
| S3_168h_gestionnaire_de_paie | 3 | 2 | [3, 2] | [False, False] |
| S3_168h_sourcer | 0 | 1 | [0] | [False] |
| S4_168h_OR_all | 105 | 3 | [100, 5, 100] | [True, False, True] |
| S5_canary_168h_OR_core | 41 | 2 | [41, 41] | [False, False] |
| S5_canary_24h_nokeyword | 20 | 1 | [100] | [True] |

- S4_168h_OR_all: 55 HR-title ids; single-term 168h union has 62; in both 50; only in OR 5; only in union 12 (recall of the OR query: 81%)

- S5_canary_168h_OR_core: 9 HR-title ids; single-term 168h union has 62; in both 7; only in OR 2; only in union 55 (recall of the OR query: 11%)

## linkedin: requests (start offsets, cards per page)

| query | start values | cards per page | statuses | total rows |
|---|---|---|---|---|
| S6_24h_ressources_humaines | ['0', '10', '27'] | [10, 7, None] | [200, 200, 429] | 17 |

## canary candidates

- indeed S5_canary_168h_OR_core: 41 rows, Morocco 41, HR title 9, requests 2
- indeed S5_canary_24h_nokeyword: 20 rows, Morocco 20, HR title 0, requests 1

## cross-source overlap (HR-title, Morocco-compatible rows; company + title similarity >= 0.6 + compatible city)

- indeed x linkedin: 0 matched pairs (pools 203 / 8)

## title samples per family (for precision review)

- indeed / core_recruiter (51): ['CHARGE DE RECRUTEMENT – Temara', 'CHARGÉ(E) DE RECRUTEMENT EXPÉRIMENTÉ(E)', 'Chargé RH recrutement et administration personnel', 'Chargé de Recrutement', 'Chargé de Recrutement (Stage rémunéré) Casablanca', 'Chargé de recherche en Recrutement Junior - H/F', 'Chargé de recrutement', 'Chargé de recrutement (F/H)']
- indeed / recruitment_support (1): ['Assistant(e) RH / Chargé(e) de Recrutement – Tanger']
- indeed / sourcing (0): []
- indeed / hr_business_partner (1): ['Airbus Atlantic Maroc recrute sa/son future «\xa0HRBP']
- indeed / hr_generalist_admin (116): ['ASSISTANT (E) RH AGADIR', 'ASSISTANT RH / ASSISTANT ADMINISTRATIF – Nador', 'ASSISTANT RH-NOUACEUR', 'ASSISTANT(E) RH', 'ASSISTANTE ADMINISTRATION RH /MOTORISEE/NOUACEUR', 'ASSISTANTE ADMINISTRATIVE & RH', 'ASSISTANTE RH', 'ASSISTANTE RH (H/F) – AGADIR']
- indeed / payroll_benefits (36): ['ASSISTANT RH PAIE', 'Assistant rh paie', 'Assistant(e) Administration RH & Paie – Casablanca', 'Assistant(e) administration rh & paie - casablanca', 'Assistante RH/Paie (CDI) – Casablanca', 'Assistante RH/Paie – Casablanca', 'Assistante rh/paie (cdi) – casablanca / bac +3 / bac +5', 'CHARGE DE PAIE – Casablanca']
- indeed / training (6): ['Assistant(e) Formation – Stage Rémunéré', 'Chargé de formation H/F', 'Chargé de formation et carrière – Casablanca', 'Chargé(e) de Formation et Ingénierie Pédagogique (H/F)', 'Chargé(e) de Formation – Industrie', 'Chargé(e) de formation']
- indeed / hr_management (35): ['ADRIVOICE RECRUTE – RESPONSABLE RESSOURCES HUMAINES (H/F)', 'Directeur Ressources Humaines – Tanger', 'Directeur des Ressources Humaines', 'Directeur des Ressources Humaines (H/F)', 'Directeur des Ressources Humaines H/F', 'HR MANAGER', 'Human Resources Manager', 'Offre d’emploi : Responsable Ressources Humaines']
- indeed / other_hr (49): ['Analyste RH – Marrakech', 'Cadre RH', 'Cadre Ressources Humaines (H/F)– Industrie des Détergents', 'Chef de Département Ressources Humaines (H/F)', 'Coord-Human Resources', 'EQUIPE COMPTABILITE-AUDIT-JURIDIQUE-RH', 'Expert-Consultant en Ressources Humaines (H/F)', 'Expérience collaborateur & santé : vers une gestion RH plus simple, digitale et performante.']
- linkedin / core_recruiter (0): []
- linkedin / recruitment_support (0): []
- linkedin / sourcing (0): []
- linkedin / hr_business_partner (1): ['HRBP-Morocco']
- linkedin / hr_generalist_admin (0): []
- linkedin / payroll_benefits (5): ['Chargé de paie confirmé (F/H)', 'Payroll Expert | France', 'Payroll Implementation Manager | France', 'Responsable Paie Française | Rabat', 'Responsable administratif, paie et facturation (H/F)']
- linkedin / training (0): []
- linkedin / hr_management (1): ['RESPONSABLE RESSOURCES HUMAINES (H/F)']
- linkedin / other_hr (1): ['Chef de Département Gestion Administrative RH (F/H)']
- indeed broad 168h query, titles that did NOT pass the HR rules (25): ['Assistante Exécutive Trilingue H/F _ CASABLANCA /MARRAKECH', 'Business Value Advisor', 'Chauffeur permis d berrechid /urgence', 'Chef de projet btp vrd terassement voirie', 'Comptable', 'Conducteur de Travaux Caténaires 1 1', 'Conducteur de Travaux GC', 'Coordinateur Opérationnel', 'Developer_.NET AZURE_PAPDP_F/H', 'Directeur / Directrice', 'Directeur Régional -Pôle Réseau (Secteur bancaire)', 'Formateur(trice) Junior – Poste permanent', 'OFFRE D’EMPLOI – CONCIERGE D’HÔTEL DE LUXE (H/F)', 'Operateurs de machine /fer / region had soualem', 'Operatrices de machine / bernoussi/ (f)', 'Please enter job title', 'RESPONSABLE SPA (H/F)', 'Resource & Operations Support', 'Responsable Financier(ère)', 'Responsable Logistique', 'SOUDEUR FER/ DAR 16', 'Stagiaire en Recrutement (H/F)', 'Surveillants concours - marrakech', 'Technicien résidence hotellière', "Techniciens d'essais en électricité - Casablanca"]