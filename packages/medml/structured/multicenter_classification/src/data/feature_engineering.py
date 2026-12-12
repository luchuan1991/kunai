"""
特征工程脚本 - 包括特征选择、Lasso回归等
"""
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.linear_model import LassoCV, LogisticRegression
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.ensemble import RandomForestClassifier
import os

# 设置输出目录
os.makedirs('img', exist_ok=True)
os.makedirs('results', exist_ok=True)

def load_processed_data(data_path='data/processed/processed_data.csv'):
    """加载预处理后的数据"""
    print("正在加载预处理后的数据...")
    data = pd.read_csv(data_path)
    print(f"数据形状: {data.shape}")

    # 分离特征和标签
    X = data.drop(['ID', 'label'], axis=1)
    y = data['label']

    print(f"特征维度: {X.shape}")
    print(f"标签分布:\n{y.value_counts()}")

    return X, y

def lasso_feature_selection(X, y, cv=5):
    """使用Lasso进行特征选择"""
    print(f"\n使用Lasso进行特征选择 (CV={cv})...")

    # Lasso回归
    lasso = LassoCV(cv=cv, random_state=42, max_iter=10000)
    lasso.fit(X, y)

    # 选择非零系数的特征
    coef = lasso.coef_
    selected_features = X.columns[coef != 0]

    print(f"Lasso选择的特征数量: {len(selected_features)}")
    print(f"Alpha (正则化强度): {lasso.alpha_}")

    # 可视化Lasso路径
    plt.figure(figsize=(12, 8))
    plt.subplot(2, 1, 1)
    plt.plot(lasso.alphas_, lasso.mse_path_.mean(axis=1))
    plt.axvline(lasso.alpha_, color='r', linestyle='--', label=f'Optimal Alpha: {lasso.alpha_:.4f}')
    plt.xlabel('Alpha')
    plt.ylabel('Mean Squared Error')
    plt.title('Lasso Cross Validation')
    plt.legend()
    plt.grid(True, alpha=0.3)

    # 可视化特征系数
    plt.subplot(2, 1, 2)
    selected_coef = coef[coef != 0]
    plt.bar(range(len(selected_coef)), selected_coef)
    plt.xlabel('Feature Index')
    plt.ylabel('Coefficient Value')
    plt.title(f'Lasso Feature Coefficients ({len(selected_coef)} selected)')
    plt.xticks(rotation=45)

    plt.tight_layout()
    plt.savefig('img/lasso_feature_selection.png', dpi=300, bbox_inches='tight')
    plt.savefig('img/lasso_feature_selection.svg', dpi=300, bbox_inches='tight')
    plt.close()

    return selected_features, lasso

def univariate_feature_selection(X, y, k=20):
    """单变量特征选择 (F检验)"""
    print(f"\n使用单变量F检验选择Top-{k}特征...")

    selector = SelectKBest(score_func=f_classif, k=k)
    X_selected = selector.fit_transform(X, y)

    selected_features = X.columns[selector.get_support()]
    feature_scores = selector.scores_[selector.get_support()]

    print(f"选择的特征数量: {len(selected_features)}")

    # 可视化特征评分
    plt.figure(figsize=(12, 6))
    sorted_idx = np.argsort(feature_scores)[::-1]
    plt.bar(range(len(sorted_idx)), feature_scores[sorted_idx])
    plt.xlabel('Feature Rank')
    plt.ylabel('F-statistic Score')
    plt.title(f'Univariate Feature Selection - Top {k} Features')
    plt.xticks(range(len(sorted_idx)),
               [selected_features[i] for i in sorted_idx],
               rotation=45, ha='right')
    plt.tight_layout()
    plt.savefig('img/univariate_feature_selection.png', dpi=300, bbox_inches='tight')
    plt.close()

    return selected_features

def random_forest_feature_importance(X, y, n_estimators=100):
    """使用随机森林评估特征重要性"""
    print(f"\n使用随机森林评估特征重要性 (n_estimators={n_estimators})...")

    rf = RandomForestClassifier(n_estimators=n_estimators, random_state=42)
    rf.fit(X, y)

    feature_importance = rf.feature_importances_

    # 获取重要性排名前20的特征
    top_indices = np.argsort(feature_importance)[-20:][::-1]
    top_features = X.columns[top_indices]
    top_importance = feature_importance[top_indices]

    # 可视化特征重要性
    plt.figure(figsize=(12, 8))
    plt.barh(range(len(top_importance)), top_importance)
    plt.yticks(range(len(top_features)), [str(f)[:30] + "..." if len(str(f)) > 30 else str(f) for f in top_features])
    plt.xlabel('Feature Importance')
    plt.title('Top 20 Feature Importances by Random Forest')
    plt.gca().invert_yaxis()
    plt.tight_layout()
    plt.savefig('img/random_forest_importance.png', dpi=300, bbox_inches='tight')
    plt.close()

    print(f"Top 10 most important features:")
    for i, (feature, imp) in enumerate(zip(top_features[-10:], top_importance[-10:])):
        print(f"  {i+1}. {feature}: {imp:.4f}")

    return top_features, feature_importance

def compare_feature_selection_methods(X, y):
    """比较不同的特征选择方法"""
    print("\n比较不同的特征选择方法...")

    # Lasso特征选择
    lasso_features, lasso_model = lasso_feature_selection(X, y)

    # 单变量特征选择
    univariate_features = univariate_feature_selection(X, y, k=len(lasso_features))

    # 随机森林特征重要性
    rf_features, rf_importance = random_forest_feature_importance(X, y)

    # 比较重叠特征
    common_features = set(lasso_features) & set(univariate_features) & set(rf_features[:len(lasso_features)])
    print(f"\n三种方法共同选择的特征数量: {len(common_features)}")
    print(f"共同特征: {list(common_features)}")

    # 可视化比较
    plt.figure(figsize=(15, 5))

    # 1. 特征数量对比
    plt.subplot(1, 3, 1)
    methods = ['Lasso', 'Univariate', 'Random Forest']
    counts = [len(lasso_features), len(univariate_features), len(rf_features[:20])]
    plt.bar(methods, counts)
    plt.ylabel('Number of Selected Features')
    plt.title('Feature Selection Methods Comparison')
    plt.xticks(rotation=45)

    # 2. Lasso系数
    plt.subplot(1, 3, 2)
    lasso_coef = lasso_model.coef_
    lasso_selected_coef = lasso_coef[lasso_coef != 0]
    plt.hist(lasso_selected_coef, bins=20)
    plt.xlabel('Lasso Coefficient Value')
    plt.ylabel('Frequency')
    plt.title('Distribution of Lasso Coefficients')

    # 3. 交集可视化
    plt.subplot(1, 3, 3)
    venn_data = {
        'Lasso Only': len(set(lasso_features) - set(univariate_features) - set(rf_features)),
        'Univariate Only': len(set(univariate_features) - set(lasso_features) - set(rf_features)),
        'RF Only': len(set(rf_features[:len(lasso_features)]) - set(lasso_features) - set(univariate_features)),
        'Common': len(common_features)
    }
    plt.bar(range(len(venn_data)), list(venn_data.values()))
    plt.xticks(range(len(venn_data)), list(venn_data.keys()), rotation=45)
    plt.ylabel('Number of Features')
    plt.title('Feature Overlap Between Methods')

    plt.tight_layout()
    plt.savefig('img/feature_selection_comparison.png', dpi=300, bbox_inches='tight')
    plt.close()

    return lasso_features, univariate_features, rf_features[:20]

def main():
    try:
        # 加载数据
        X, y = load_processed_data()

        # 特征选择方法比较
        lasso_features, univariate_features, rf_features = compare_feature_selection_methods(X, y)

        # 输出结果总结
        print("\n" + "="*60)
        print("特征工程分析完成!")
        print("="*60)
        print(f"Lasso选择特征数量: {len(lasso_features)}")
        print(f"单变量F检验选择特征数量: {len(univariate_features)}")
        print(f"随机森林选择特征数量: {len(rf_features)}")
        print(f"共同特征数量: {len(set(lasso_features) & set(univariate_features) & set(rf_features))}")

        # 保存特征选择结果
        results_summary = {
            'lasso_features': list(lasso_features),
            'univariate_features': list(univariate_features),
            'random_forest_features': list(rf_features),
        }

        # 保存到CSV文件
        for method, features in results_summary.items():
            temp_df = pd.DataFrame({'feature': features})
            temp_df.to_csv(f'results/{method}_selected.csv', index=False)

        print(f"\n结果已保存到 results/ 目录:")
        for method in results_summary.keys():
            print(f"- {method}_selected.csv: {method} 选择的特征列表")
        print("- img/: 特征选择可视化图表")

    except FileNotFoundError:
        print("错误: 找不到预处理后的数据文件 data/processed/processed_data.csv")
        print("请先运行数据预处理脚本: data_processor.py")
    except Exception as e:
        print(f"特征工程过程中出现错误: {str(e)}")

if __name__ == "__main__":
    main()