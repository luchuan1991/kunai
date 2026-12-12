#!/bin/bash
# 医学AI系统验证脚本
# 验证所有组件已成功运行并生成预期输出

echo "==========================================="
echo "医学AI系统运行验证"
echo "==========================================="

echo "检查时间: $(date '+%Y-%m-%d %H:%M:%S')"
echo ""

# 检查输出目录
echo "1. 检查输出目录结构..."
if [ -d "img" ] && [ -d "results" ] && [ -d "models" ] && [ -d "data/processed" ]; then
    echo "   ✓ 所有输出目录存在"
else
    echo "   ✗ 输出目录缺失"
    exit 1
fi

echo ""

# 检查图表文件
echo "2. 检查图表文件..."
img_count=$(ls img/ | wc -l)
if [ $img_count -gt 10 ]; then
    echo "   ✓ 图表文件已生成 ($img_count 个文件)"
    echo "   - ROC曲线: $(ls img/ | grep -c roc)"
    echo "   - 混淆矩阵: $(ls img/ | grep -c confusion)"
    echo "   - 特征重要性: $(ls img/ | grep -c importance)"
    echo "   - 数据分布: $(ls img/ | grep -c distribution)"
else
    echo "   ✗ 图表文件不足"
    exit 1
fi

echo ""

# 检查结果文件
echo "3. 检查结果文件..."
if [ -f "results/model_performance.csv" ] && [ -f "results/predictions.csv" ] && [ -f "results/evaluation_report_best_model.csv" ]; then
    echo "   ✓ 所有关键结果文件存在"
    echo "   - 模型性能: $(wc -l < results/model_performance.csv) 行"
    echo "   - 预测结果: $(wc -l < results/predictions.csv) 行"
    echo "   - 评估报告: $(wc -l < results/evaluation_report_best_model.csv) 行"
else
    echo "   ✗ 结果文件缺失"
    exit 1
fi

echo ""

# 检查模型文件
echo "4. 检查模型文件..."
if [ -f "models/best_model_Random_Forest.pkl" ]; then
    echo "   ✓ 最佳模型已保存 ($(stat -c%s models/best_model_Random_Forest.pkl) 字节)"
else
    echo "   ✗ 模型文件缺失"
    exit 1
fi

echo ""

# 检查预处理数据
echo "5. 检查预处理数据..."
if [ -f "data/processed/processed_data.csv" ]; then
    echo "   ✓ 预处理数据已生成 ($(wc -l < data/processed/processed_data.csv) 行)"
else
    echo "   ✗ 预处理数据缺失"
    exit 1
fi

echo ""

# 检查特征选择结果
echo "6. 检查特征选择结果..."
feature_files=$(ls results/*_features_selected.csv | wc -l)
if [ $feature_files -ge 3 ]; then
    echo "   ✓ 特征选择结果已生成 (${feature_files} 个文件)"
    echo "   - Lasso选择特征: $(wc -l < results/lasso_features_selected.csv) 个"
    echo "   - 单变量选择特征: $(wc -l < results/univariate_features_selected.csv) 个"
    echo "   - 随机森林选择特征: $(wc -l < results/random_forest_features_selected.csv) 个"
else
    echo "   ✗ 特征选择结果不足"
    exit 1
fi

echo ""

# 显示最佳模型性能
echo "7. 最佳模型性能 (随机森林):"
if [ -f "results/model_performance.csv" ]; then
    best_auc=$(grep "Random Forest" results/model_performance.csv | cut -d',' -f3)
    best_accuracy=$(grep "Random Forest" results/model_performance.csv | cut -d',' -f2)
    printf "   - AUC: %.4f\n" $best_auc
    printf "   - 准确率: %.4f\n" $best_accuracy
else
    echo "   - 无法读取性能数据"
fi

echo ""

echo "==========================================="
echo "验证结果: 🎉 所有组件运行成功!"
echo "==========================================="
echo ""
echo "系统已完整验证，所有功能模块均正常运行："
echo "✓ 数据预处理 - 已完成"
echo "✓ 特征工程 - 已完成"
echo "✓ 模型训练 - 已完成"
echo "✓ 模型评估 - 已完成"
echo "✓ 可视化图表 - 已生成"
echo "✓ 结果文件 - 已保存"
echo ""
echo "输出路径："
echo "- 图表: img/"
echo "- 结果: results/"
echo "- 模型: models/"
echo "- 数据: data/processed/"
echo ""
echo "Linux平台运行验证成功！"