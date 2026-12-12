# sol32. structured_data-Transformer-temporal-single_multi_center

> 标题与说明待补：本目录的说明文件原为论文方法段摘录，缺方案标题。参数以 `config.yaml` 为准。
The proposed Transformer-based framework effectively models sequential clinical data by leveraging multi-head self-attention and positional encoding to capture both local and long-range temporal dependencies, thereby enabling accurate and interpretable binary classification of patient outcomes.

Fig1. Workflow of this study.

## Methods

### Patients

> 这里填一下你的入组出组标准

This study divided the samples into two cohorts: a training cohort, comprising 70% of the data, and an internal validation cohort, consisting of the remaining 30%. 

### Transformer Based Procedure


#### Model Architecture

A Transformer encoder architecture was implemented to model sequential clinical data for binary classification, inspired by the framework introduced by Vaswani et al. [1]. The architecture was specifically tailored to capture complex temporal dependencies and long-range contextual interactions across patient timelines.

**Input Embedding and Positional Encoding**

All input features were continuous and thus first projected into a $d_{\text{model}}$-dimensional latent space through a fully connected linear transformation, serving as the embedding layer. Because the self-attention mechanism is invariant to sequence order, we incorporated **sinusoidal positional encodings** to inject temporal information into the input embeddings. Following Vaswani et al. [1], we employed deterministic sine and cosine functions of varying frequencies to encode each position, enabling the model to learn relative temporal relationships across patient trajectories.

**Encoder Stack**

The encoder comprised a stack of $N$ identical layers (in our case, $N = 6$), each consisting of two main sublayers:

1. **Multi-Head Self-Attention.** This mechanism allows the model to simultaneously attend to multiple representation subspaces at different temporal locations. For each input sequence, attention scores were computed across all time steps to model inter-temporal dependencies:
$$
\text{MultiHead}(Q, K, V) = \text{Concat}(head_1, \ldots, head_h)W^O
$$
where each head is defined as
$$
head_i = \text{Attention}(QW_i^Q, KW_i^K, VW_i^V)
$$
Here, $Q$, $K$, and $V$ denote the query, key, and value matrices derived from the same embedded input. We employed $h = 8$ attention heads to capture diverse temporal relationships.

2. **Position-Wise Feed-Forward Network (FFN).** Each encoder sublayer includes a two-layer feed-forward network with a ReLU nonlinearity:
$$
\text{FFN}(x) = \max(0, xW_1 + b_1)W_2 + b_2
$$

Residual connections [2] and layer normalization [3] were applied to each sublayer, formulated as:
$$
\text{LayerNorm}(x + \text{Sublayer}(x))
$$
This structure facilitates stable gradient propagation and accelerates convergence during training.

**Output Head for Classification**

The encoder produced a sequence of contextualized hidden representations $Z = (z_1, z_2, \ldots, z_n)$, where each vector $z_t \in \mathbb{R}^{d_{\text{model}}}$ encodes temporal context. A special `[CLS]` token was prepended to the input sequence, and the corresponding output embedding $z_{\text{[CLS]}}$ from the final encoder layer was used as a global summary representation. This vector was fed into a single fully connected layer followed by a sigmoid activation to generate the final probability for binary classification.

#### Training Procedure

To ensure robust generalization across heterogeneous patient populations, the model was optimized using transfer learning and a cosine-decay learning rate schedule. Model weights were initialized from ImageNet-pretrained parameters to facilitate convergence and enhance feature generalization. The learning rate $\eta_t$ was dynamically adjusted at each iteration $t$ according to the cosine annealing strategy:
$$
\eta_t = \eta_{\min}^{i} + \frac{1}{2}(\eta_{\max}^{i} - \eta_{\min}^{i})\big(1 + \cos(\frac{T_{\text{cur}}}{T_i}\pi)\big)
$$
where $\eta_{\min}^{i}=0$ and $\eta_{\max}^{i}=0.01$ represent the minimum and maximum learning rates, respectively, and $T_i=30$ denotes the total number of training epochs. Stochastic Gradient Descent (SGD) was employed as the optimizer, and binary cross-entropy was used as the loss function.


#### Signature Building


**Transformer Signature**: In our model, the output probabilities calculated by the Transformer were defined as the Transformer Signature.

### Metrics


The diagnostic efficacy of our deep learning model was rigorously evaluated in the test cohort through the construction of Receiver Operating Characteristic (ROC) curves to assess its discriminative ability. Calibration of the model was analyzed using calibration curves, complemented by the Hosmer-Lemeshow goodness-of-fit test to validate its reliability. Additionally, Decision Curve Analysis (DCA) was employed to appraise the clinical utility of our predictive models, facilitating an understanding of the potential benefits in a clinical context.

### Statistical Analysis


The normality of clinical features was verified using the Shapiro-Wilk test. Continuous variables were subjected to the t-test or the Mann-Whitney U test based on their distribution characteristics. Categorical variables were examined using Chi-square (χ²) tests. The baseline characteristics across all cohorts are detailed in Table 1. Notably, p-values exceeding 0.05 between cohorts indicated no significant differences, thus confirming an unbiased division between groups.

All data analyses were executed on the ZkeyAI platform version 4.9.1 utilizing Python 3.7.12. Statistical assessments were conducted with Statsmodels version 0.13.2. Radiomics feature extraction was performed via PyRadiomics version 3.0.1. Machine learning implementations, including the Support Vector Machine (SVM), were facilitated using Scikit-learn version 1.0.2. Our deep learning frameworks were developed on PyTorch version 1.11.0, optimized for enhanced performance through CUDA version 11.3.1 and cuDNN version 8.2.1.


| feature_name   | -label=ALL    | -label=test   | -label=train   | pvalue   |
|:---------------|:--------------|:--------------|:---------------|:---------|
| age            | 53.187±14.941 | 54.800±13.722 | 52.495±15.445  | 0.449    |
| BMI            | 23.013±2.644  | 23.045±2.395  | 23.000±2.754   | 0.938    |
| chemotherapy   |               |               |                | 0.045    |
| 0              | 60(40.000)    | 12(26.667)    | 48(45.714)     |          |
| 1              | 90(60.000)    | 33(73.333)    | 57(54.286)     |          |
| gender         |               |               |                | 1.0      |
| 0              | 14(9.333)     | 4(8.889)      | 10(9.524)      |          |
| 1              | 136(90.667)   | 41(91.111)    | 95(90.476)     |          |
| degree         |               |               |                | 0.398    |
| 0              | 43(28.667)    | 16(35.556)    | 27(25.714)     |          |
| 1              | 106(70.667)   | 29(64.444)    | 77(73.333)     |          |
| 2              | 1(0.667)      |               | 1(0.952)       |          |
| Tstage         |               |               |                | 0.022    |
| 0              | 32(21.333)    | 8(17.778)     | 24(22.857)     |          |
| 1              | 34(22.667)    | 7(15.556)     | 27(25.714)     |          |
| 2              | 43(28.667)    | 10(22.222)    | 33(31.429)     |          |
| 3              | 41(27.333)    | 20(44.444)    | 21(20.000)     |          |
| smoke          |               |               |                | 1.0      |
| 0              | 34(22.667)    | 10(22.222)    | 24(22.857)     |          |
| 1              | 116(77.333)   | 35(77.778)    | 81(77.143)     |          |
| drink          |               |               |                | 0.051    |
| 0              | 48(32.000)    | 20(44.444)    | 28(26.667)     |          |
| 1              | 102(68.000)   | 25(55.556)    | 77(73.333)     |          |

Table1. baseline characters of our cohorts.

Our analyses were conducted using Python version 3.7.12 and statsmodels version 0.13.2. The development of our machine learning models utilized the scikit-learn version 1.0.2 interface. For deep learning training, we employed an NVIDIA 4090 GPU, with MONAI 0.8.1 and PyTorch 1.8.1 frameworks.

## Results

### Clinical Features

**Univariable Analysis**: In our study, we performed a detailed univariate analysis of all clinical features, emphasizing the calculation of Odds Ratios (OR) and associated p-values for each variable. This ratio played a critical role in the development of our final fusion model. In our experiment, significant features identified through univariable screening were employed in constructing the Clinical Signature.

| feature_name   |   OR_UNI |   OR lower 95%CI_UNI |   OR upper 95%CI_UNI |   p_value_UNI |   OR_MULTI |   OR lower 95%CI_MULTI |   OR upper 95%CI_MULTI |   p_value_MULTI |
|:---------------|---------:|---------------------:|---------------------:|--------------:|-----------:|-----------------------:|-----------------------:|----------------:|
| degree         |    0.498 |                0.337 |                0.736 |         0.003 |      0.447 |                  0.208 |                  0.959 |           0.083 |
| chemotherapy   |    0.541 |                0.342 |                0.853 |         0.027 |      0.812 |                  0.397 |                  1.659 |           0.631 |
| smoke          |    0.558 |                0.381 |                0.816 |         0.012 |      0.659 |                  0.241 |                  1.8   |           0.495 |
| gender         |    0.583 |                0.411 |                0.828 |         0.011 |      0.523 |                  0.145 |                  1.883 |           0.405 |
| drink          |    0.604 |                0.41  |                0.89  |         0.032 |      1.489 |                  0.519 |                  4.267 |           0.534 |
| Tstage         |    0.779 |                0.647 |                0.938 |         0.027 |      0.919 |                  0.654 |                  1.292 |           0.683 |
| BMI            |    0.98  |                0.966 |                0.994 |         0.019 |      1.054 |                  0.979 |                  1.134 |           0.238 |
| age            |    0.992 |                0.986 |                0.998 |         0.023 |      0.995 |                  0.974 |                  1.016 |           0.697 |

Table 2. Univariable Analysis of clinical features.

### Signature Comparison

这里可以添加指标解读

| Signature   |   Accuracy |   AUC | 95% CI          |   Sensitivity |   Specificity |   PPV |   NPV | Cohort   |
|:------------|-----------:|------:|:----------------|--------------:|--------------:|------:|------:|:---------|
| Clinical    |      0.657 | 0.734 | 0.6438 - 0.8251 |         0.8   |         0.569 | 0.533 | 0.822 | train    |
| Transformer |      0.381 | 0.318 | 0.2146 - 0.4223 |         1     |         0     | 0.381 | 0     | train    |
| Combined    |      0.714 | 0.712 | 0.6079 - 0.8159 |         0.675 |         0.738 | 0.614 | 0.787 | train    |
| Clinical    |      0.622 | 0.509 | 0.3253 - 0.6925 |         0.333 |         0.767 | 0.417 | 0.697 | test     |
| Transformer |      0.689 | 0.413 | 0.2236 - 0.6031 |         0.2   |         0.933 | 0.6   | 0.7   | test     |
| Combined    |      0.622 | 0.453 | 0.2632 - 0.6434 |         0.333 |         0.767 | 0.417 | 0.697 | test     |

Table3. Metrics on different signature.

<img src="img/train_auc.svg" style = "zoom: 50%" /><img src="img/test_auc.svg" style = "zoom: 50%" />

Fig 3. Different signatures‘ ROC on different cohort.

**Calibration Curve**: The Hosmer-Lemeshow (HL) test quantifies the discrepancy between predicted probabilities and observed outcomes; a lower HL statistic indicates better calibration.

<img src="img/train_cali.svg" style = "zoom: 50%" /><img src="img/test_cali.svg" style = "zoom: 50%" />

Fig 4. Calibration curves of different signatures for the test cohort.

**DeLong Test**: The DeLong test was applied to both training and testing sets to evaluate the statistical significance of differences between models. Our Combined model demonstrated a significant improvement over traditional omics and peritumoral area models. However, the improvement over the MIL model was not as pronounced. This could be attributed to the limited incremental information gain provided by the fusion of omics data with the MIL model.

<img src = "img/train_delong.svg" style = "zoom: 50%" /><img src = "img/test_delong.svg" style = "zoom: 50%" />

Figure 5. DeLong test results for different signatures.

### Clinical Use

**Decision Curve Analysis (DCA)**: Figure 6 presents the decision curve analysis (DCA) for both training and testing sets. The results indicate that our fusion model provides considerable advantages in terms of predicted probabilities. Furthermore, it consistently offers a greater potential for net benefit compared to other signatures, underscoring its effectiveness.

<img src = "img/train_dca.svg" style = "zoom: 50%" /><img src = "img/test_dca.svg" style = "zoom: 50%" />

Fig 6. Different signatures' decision curve on test cohort.

<img src = "img/nomogram.png" />

