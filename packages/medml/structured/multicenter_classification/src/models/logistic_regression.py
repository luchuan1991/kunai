"""
逻辑回归分析
"""
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split


def logistic_regression_analysis(X, y, test_size=0.3):
    """逻辑回归分析"""
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=test_size)
    model = LogisticRegression()
    model.fit(X_train, y_train)
    return model
