# Clinical Risk Transportability Across Health Systems

**When sepsis risk models move to a new health system, how well do they rank patients by risk, and how closely do their predictions match observed event rates?**

Three models trained in Health System A were evaluated without refitting in Health System B. At ICU hour 6, each model predicted the risk of sepsis onset over the next 12 hours. The analysis included only patients whose outcomes could be determined.

In System B, all three models had lower estimated AUROCs and overestimated average risk. A separate five-fold analysis compared two ways to recalibrate each model using local outcomes. For both logistic models, adjusting the slope as well as the intercept reduced the Brier score. For LightGBM, the two approaches gave nearly identical scores.

[Main results](#main-results) · [Recalibration](#target-system-recalibration)

## Study Design

### Health System A

Cohort definitions, predictors and preprocessing were specified in System A. Model selection, tuning, internal validation and final fitting used only System A data.

### Health System B

The primary evaluation in System B applied the complete System A pipeline unchanged. Distribution shifts, subgroup differences and recalibration using System B outcomes were examined after that evaluation. The original external scores remain the reference for those comparisons.

## Prediction Task

Each model uses measurements available through ICU hour 6 to predict onset in hours 7 through 18. The analysis reconstructs onset as six hours after the first positive challenge label. Patients with a positive label at their first observation were excluded because the transition time was unknown.

Patients had to be under observation at hour 6 with no evidence of onset by that time. An onset in the next 12 hours counted as an event. Classifying a patient as a non-event required follow-up through hour 18.

In System A, 19,653 patients met the landmark and onset criteria. Of these, 954 (4.85%) had insufficient follow-up and no observed incident event. The final event rate therefore describes 18,699 patients with classifiable outcomes. Extending the comparison to all patients present at hour 6 would require assumptions about the missing outcomes.

In System B, insufficient follow-up without an observed event excluded **1,736–1,795 patients (8.80%–9.08%)**, nearly twice the share in A. These are bounds from the [cohort counts](results/frozen/tables/system_b_cohort_summary.csv). Of 20,000 patients, 19,941 were observed at hour 6 and 223 had an unknown onset time because their first label was positive. Their overlap is unreported. Between 19,718 and 19,777 patients met the criteria before follow-up, of whom 17,982 had classifiable outcomes. Notebook 04 can count exclusions exactly with the source records. Differential follow-up may affect comparisons between systems.

## Data

The [PhysioNet 2019 sepsis challenge](https://physionet.org/content/challenge-2019/1.0.0/) supplied both cohorts. The repository contains aggregate results and omits the raw patient files.

| Health system | Original cohort | Eligible patients | Incident events | Event rate |
|---|---:|---:|---:|---:|
| System A | 20,336 | 18,699 | 371 | 1.98% |
| System B | 20,000 | 17,982 | 175 | 0.97% |

## Feature Representation

Feature design is performed in System A only.

The frozen representation contains **84 predictors** derived from the following feature groups.

- vital-sign summaries;
- laboratory measurements;
- explicit measurement-availability indicators;
- age, gender, and hospital-admission timing;
- ICU-unit context.

Longitudinal variables are retained when they are observed in at least
10% of eligible System A patients by the hour-6 landmark.

The final representation contains:

- 35 vital-sign features;
- 44 laboratory features;
- 3 static numeric features;
- 2 ICU-unit indicators.

Longitudinal slopes and measurement counts are not included in the
primary prediction models.

Measurement counts are used only in later distribution-shift
diagnostics.

Detailed feature definitions are documented in
`docs/methodology.md` and `data/metadata/feature_specification.csv`.


## Models

Three model families are evaluated:

1. **Ridge logistic regression**
2. **Elastic-net logistic regression**
3. **LightGBM**

The objective is not exhaustive algorithm benchmarking.

Instead, the study compares regularized linear models with a nonlinear
tree-based model under a common cohort, feature representation, and
validation framework.


The frozen LightGBM model uses 600 two-leaf trees. Each tree splits once, so the score is additive on the log-odds scale in the supplied predictors. Its performance cannot be attributed to learned interactions between those predictors.

## Internal Validation

System A model development uses nested stratified cross-validation.

Five outer folds generate out-of-fold predictions.

Within each outer training set:

- preprocessing is estimated using training data only;
- hyperparameters are selected using training data only;
- the held-out outer fold is used only for evaluation.

Ridge and elastic-net models use fold-specific imputation and scaling.

LightGBM retains native missing-value handling.

Performance is evaluated using:

- area under the receiver operating characteristic curve (AUROC),
- area under the precision–recall curve (AUPRC),
- Brier score,
- log loss,
- calibration-in-the-large (CITL),
- joint calibration intercept,
- calibration slope.


## Locked External Validation

After internal validation, the full System A pipeline is frozen.

The frozen components include:

- cohort logic;
- feature definitions;
- feature ordering;
- preprocessing behavior;
- physiologic plausibility rules;
- hyperparameters;
- fitted model objects.

The same pipeline is then applied unchanged to System B.

During primary external validation:

- no model is refit;
- no feature is reselected;
- no System B scaling parameter is learned;
- no recalibration is performed;
- no performance-driven cohort modification is made.

System B therefore functions as an external evaluation environment
rather than an additional development dataset.


## Main Results

### Internal Validation

In System A, AUROC ranged from 0.6845 to 0.6954. LightGBM had the highest point estimate and the calibration slope closest to one.

| Model | Brier | Log loss | AUROC | AUPRC | CITL | Joint calibration intercept | Calibration slope |
|---|---:|---:|---:|---:|---:|---:|---:|
| Ridge | 0.01936 | 0.09372 | 0.6845 | 0.0426 | -0.002 | -0.670 | 0.818 |
| Elastic Net | 0.01930 | 0.09325 | 0.6890 | 0.0460 | -0.001 | -0.451 | 0.877 |
| LightGBM | 0.01927 | 0.09277 | 0.6954 | 0.0459 | 0.002 | -0.066 | 0.981 |

### External Discrimination

AUROC was lower in System B for all three models. The intervals for the changes in both logistic models lie below zero. For LightGBM, the 95% interval for the difference in AUROC extends from −0.0908 to +0.0037.

| Model | System A AUROC | System B AUROC | B − A | 95% fixed-score interval |
|---|---:|---:|---:|---:|
| Ridge | 0.6845 | 0.6098 | −0.0747 | [−0.1255, −0.0261] |
| Elastic Net | 0.6890 | 0.6171 | −0.0719 | [−0.1228, −0.0250] |
| LightGBM | 0.6954 | 0.6538 | −0.0416 | [−0.0908, +0.0037] |

The intervals use 1,000 outcome-stratified bootstrap samples from each system. They condition on the saved predictions and do not include uncertainty from training. System A contributes out-of-fold predictions and System B contributes predictions from the final frozen models. [Resampling and sensitivity methods](docs/methodology.md#fixed-score-sensitivity)

### External Calibration and Probability Accuracy

In System B, mean predicted risk was 1.74% for Ridge, 1.52% for Elastic Net and 1.66% for LightGBM. The observed event rate was 0.97% (175 of 17,982). Both logistic models had calibration slopes well below one. The LightGBM slope was close to one despite the difference in average risk.

| Model | Brier | Log loss | AUROC | AUPRC | CITL | Joint calibration intercept | Calibration slope |
|---|---:|---:|---:|---:|---:|---:|---:|
| Ridge | 0.00988 | 0.05674 | 0.6098 | 0.0156 | -0.600 | -2.364 | 0.546 |
| Elastic Net | 0.00979 | 0.05546 | 0.6171 | 0.0165 | -0.458 | -2.000 | 0.616 |
| LightGBM | 0.00967 | 0.05484 | 0.6538 | 0.0205 | -0.542 | -0.266 | 1.070 |

**What would a constant risk prediction achieve?** A model using only the System A event rate (371/18,699) has a Brier score of 0.009739 and log loss of 0.057995 in System B. LightGBM improves both point estimates. Both linear models improve log loss but slightly worsen the Brier score. The full-sample System B rate (175/17,982) gives 0.009637 and 0.054766 in hindsight. That constant uses the evaluation labels and was unavailable at deployment.

![Observed event rates against predicted sepsis risk for the three models in System B](figures/system_b_external_calibration.png)

*External calibration before updating the models. Points below the diagonal indicate that predicted risk exceeds the observed event rate.*

The event rate differed between systems, so changes in raw Brier score, log loss and AUPRC reflect differences in prevalence as well as model performance.

## Cross-System Distribution Shift

The external performance change occurred alongside substantial
differences in the recorded-data environments.

Among 29 longitudinal variables:

- 22 differed by at least 5 percentage points in availability;
- 15 differed by at least 10 percentage points;
- 9 differed by at least 20 percentage points.

The largest availability shifts included HCO3, BaseExcess, Chloride,
DBP, and FiO2.

Observed-value distributions also differed for multiple variables,
including calcium, oxygenation measures, and blood-pressure variables.

The System B calcium distribution contained a substantial cluster of
very low values not observed in System A.

Because the origin of this discrepancy cannot be established from the
available data, it is treated conservatively as suspected
measurement-definition or scale heterogeneity.

This post-validation finding does not alter the frozen external
analysis.


### How much does the calcium discrepancy matter?

Of 8,499 recorded values in System B, 2,143 were below 2 on the supplied scale. As an exploratory check, the frozen models treated these values as missing while retaining the indicator that a measurement was recorded. No patient was excluded. Masking reduced mean predicted risk for all three models, most sharply for Ridge.

| Model | Mean predicted risk, original → masked | AUROC | Joint calibration slope |
|---|---:|---:|---:|
| Ridge | 1.744% → 1.551% | 0.6098 → 0.6259 | 0.546 → 0.709 |
| Elastic Net | 1.520% → 1.396% | 0.6171 → 0.6312 | 0.616 → 0.722 |
| LightGBM | 1.657% → 1.631% | 0.6538 → 0.6574 | 1.070 → 1.095 |

For Ridge, the mean risk estimate fell by 0.193 percentage points. All three means still exceeded the observed 0.973% event rate. This check cannot establish the measurement units, the cause of the shift or the performance of a retuned model. [All masking results](docs/methodology.md#frozen-model-contrasts)

## Domain Separability

Could a classifier identify the health system from the measurements available for each patient? Using only indicators of which measurements were recorded gave a cross-validated AUROC of 0.988 for **health-system identity**. The high score reflects differences in recording patterns across the two systems.

| Representation | Cross-validated domain AUROC |
|---|---:|
| Availability indicators only | 0.988 |
| Observed values and context | 0.819 |
| Full frozen representation | 0.994 |
| High-coverage representation | 0.766 |
| Strict high-coverage clinical/basic context | 0.706 |

Even the clinical variables with high coverage and basic context carried information about the source system. This comparison cannot identify the cause of a shift in predictive performance.

## Target-System Recalibration

How much did fitting a slope add to a simple adjustment of baseline risk? After the external evaluation, patients in System B were divided into five folds stratified by outcome. Each calibrator used outcomes from four folds to update predictions for the fifth. The original System A models stayed fixed.

For LightGBM, both updates lowered the two losses relative to the original model. The two adjustments gave nearly identical scores.

| Predictions in System B | Fit with B outcomes | Brier score | Log loss |
|---|---|---:|---:|
| Constant risk from System A | No | 0.009739 | 0.057995 |
| Original LightGBM | No | 0.009670 | 0.054843 |
| System B rate, cross-fitted | Yes | 0.009637 | 0.054766 |
| Intercept only | Yes | 0.009605 | 0.053152 |
| Intercept and slope | Yes | 0.009607 | 0.053166 |

For each held-out fold, the local constant predicts the event rate among patients in the other four folds. This uses the same training outcomes as the two recalibration methods. Its scores round to the same six decimals as the full-sample System B constant above. The intercept update improved on this cross-fitted baseline by about 0.33% in Brier score and 2.95% in log loss.

Subtracting the intercept-only loss from the joint update loss using unrounded values gives **+0.00000217** for Brier score and **+0.00001421** for log loss. Both bootstrap intervals include zero. These estimates leave uncertainty about the benefit of fitting a slope.

For Ridge and Elastic Net the corresponding Brier differences were −0.000061 and −0.000060. Both intervals were below zero. These comparisons measure adaptation within System B. Performance after transfer to a third system remains unknown.

[Scores by model and strategy](results/frozen/tables/system_b_recalibration_performance.csv) · [Paired differences and intervals](results/frozen/tables/system_b_slope_incremental_value.csv)

## Subgroup Sensitivity

Post-validation subgroup analyses evaluate external performance across:

- age <65 versus age ≥65;
- Gender = 0 versus Gender = 1;
- ICU-unit context: Unit1, Unit2, or Unknown.

For LightGBM, the AUROC difference for age ≥65 minus age <65 was +0.0676 (95% bootstrap interval −0.0096 to +0.1506). The data allow meaningful differences. The gender contrasts were also inconclusive. These analyses do not establish equivalence.

Within System B, all three models had lower AUROC point estimates among patients with unknown ICU-unit context. Three of the six pairwise confidence intervals included zero.

This finding is treated as a care-context sensitivity result rather than
evidence of a causal subgroup effect.


## Interpretation

The differences in AUROC varied across models, while all three predicted too many events on average. Measurement patterns also differed sharply between systems, but these observational comparisons cannot establish why performance changed.

<details>
<summary>Repository structure and notebook workflow</summary>

## Repository Structure

```text
clinical-risk-transportability/
├── configs/
│   ├── cohort.yaml
│   ├── features.yaml
│   └── models.yaml
│
├── data/
│   ├── metadata/
│   │   ├── feature_specification.csv
│   │   └── variable_dictionary.md
│   ├── processed/
│   │   ├── system_a_features.csv
│   │   └── system_b_features.csv
│   ├── raw/
│   │   └── training/
│   │       ├── training_setA/
│   │       └── training_setB/
│   └── README.md
│
├── docs/
│   ├── manuscript.md
│   ├── methodology.md
│   └── study_protocol.md
│
├── figures/
│   ├── system_a_b_availability_shift.png
│   ├── system_a_b_domain_separability.png
│   ├── system_b_external_calibration.png
│   ├── system_b_recalibration_calibration_curves.png
│   └── system_b_subgroup_auroc_contrasts.png
│
├── notebooks/
│   ├── 01_cohort_audit.ipynb
│   ├── 02_feature_missingness_audit.ipynb
│   ├── 03_system_a_internal_validation.ipynb
│   ├── 04_system_b_external_validation.ipynb
│   ├── 05_distribution_shift.ipynb
│   ├── 06_recalibration.ipynb
│   └── 07_subgroup_sensitivity.ipynb
│
├── results/
│   └── frozen/
│       ├── metadata/
│       ├── models/
│       │   ├── elastic_net_system_a.joblib
│       │   ├── lightgbm_system_a.joblib
│       │   └── ridge_system_a.joblib
│       ├── predictions/
│       └── tables/
│
├── scripts/
│   ├── check_public.py
│   └── transport_checks.py
│
├── .gitignore
├── README.md
└── requirements.txt
```

Raw data, processed patient-level feature matrices, and patient-level
prediction files are excluded from version control and are regenerated
locally as needed.


## Analysis Workflow

The notebooks preserve the chronological analysis sequence:

```text
01_cohort_audit.ipynb
        ↓
02_feature_missingness_audit.ipynb
        ↓
03_system_a_internal_validation.ipynb
        ↓
04_system_b_external_validation.ipynb
        ↓
05_distribution_shift.ipynb
        ↓
06_recalibration.ipynb
        ↓
07_subgroup_sensitivity.ipynb
```

Conceptually:

```text
System A design
    ↓
System A feature freeze
    ↓
System A internal validation
    ↓
Final model freeze
    ↓
Locked System B external validation
    ↓
Post-validation distribution-shift analysis
    ↓
Target-system recalibration
    ↓
Subgroup sensitivity
```

Later analyses are not used to retroactively modify the locked external
experiment.


</details>

## Reproducing the Analysis

From the project root, run `python3 -B scripts/check_public.py`. It uses the Python standard library to check the published comparisons against the [archived tables](results/frozen/tables/) and inspect saved notebook outputs for record codes.

The separate `scripts/transport_checks.py` calculation requires local patient-level predictions for both systems and the System B feature matrix. The resampling and sensitivity methods above describe these inputs.

<details>
<summary>Full reproduction with authorized data, artifacts and documentation</summary>

### 1. Obtain the Source Data

Download the PhysioNet Challenge 2019 training files listed in the Data section. Place the files for each system in its own directory.

```text
data/raw/training/training_setA/
data/raw/training/training_setB/
```

Raw data should not be committed to the public repository.


### 2. Create a Python Environment

On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

On Windows:

```bash
py -3 -m venv .venv
.venv\Scripts\activate
```

The finalized notebook workflow was executed under **Python 3.13.1**.

Frozen serialized model objects should be loaded using the pinned
dependency versions in `requirements.txt`, because compatibility of
serialized model artifacts is not guaranteed across library versions.

### 3. Install Dependencies

```bash
python -m pip install -r requirements.txt
```


### 4. Run the Notebooks

Execute notebooks `01` through `07` in numerical order.

Finalized outputs are stored under:

```text
results/frozen/
```


## Frozen Artifacts

`results/frozen/` contains finalized analysis artifacts.

### `metadata/`

Frozen model and analysis metadata.

### `models/`

Final fitted System A models.

### `predictions/`

Generated locally during reproduction and excluded from version control.
These patient-level artifacts include:

- System A out-of-fold predictions;
- locked System B external predictions;
- System B cross-fitted recalibrated predictions.

### `tables/`

Final analysis tables for:

- internal validation;
- external validation;
- paired model comparisons;
- distribution shift;
- domain separability;
- recalibration;
- subgroup sensitivity.


## Figures

Publication-oriented figures are stored under `figures/`.

Figures include:

- `system_b_external_calibration.png`
- `system_a_b_availability_shift.png`
- `system_a_b_domain_separability.png`
- `system_b_recalibration_calibration_curves.png`
- `system_b_subgroup_auroc_contrasts.png`


## Documentation

### `docs/study_protocol.md`

Records the study design, frozen analysis decisions, source/target
system roles, and analysis ordering.

It functions as a study protocol and analysis-governance record rather
than a formal prospective preregistration.


### `docs/methodology.md`

Contains the detailed methodological specification for:

- cohort construction;
- feature representation;
- preprocessing;
- model development;
- validation;
- calibration;
- distribution-shift diagnostics;
- recalibration;
- subgroup analysis.


### `docs/manuscript.md`

Contains the publication-oriented manuscript describing the study,
methods, results, interpretation, and limitations.


## Reproducibility Principles

The project follows several analysis-governance rules:

- System B is not used for primary model development.
- Primary feature definitions are frozen before external evaluation.
- Preprocessing is estimated inside training folds during internal
  validation.
- Primary external predictions are generated before post-validation
  analyses.
- Distribution-shift findings do not retroactively modify the frozen
  external experiment.
- Recalibration is separated from primary external validation.
- Subgroup analyses are treated as sensitivity analyses.
- Final outputs are stored separately from exploratory results.


</details>

## Limitations

The study evaluates transportability between only two health-system
environments represented in a single public dataset.

Additional limitations include:

- 175 incident events in the external cohort;
- uncertainty in smaller subgroup analyses;
- descriptive rather than causal distribution-shift diagnostics;
- unresolved causes of selected measurement anomalies;
- no independent third-system validation of recalibrated models;
- a deliberately limited set of prediction algorithms;
- use of landmark summaries rather than a full longitudinal sequence
  model.

The objective is transportability characterization rather than
exhaustive model benchmarking.


## Notes on Use

This repository is intended for research and methodological study.

The models and analyses are **not intended for direct clinical deployment
or patient-care decision-making**.

Any deployment-oriented use would require additional external validation,
governance, calibration assessment, and evaluation in the intended
clinical environment.
