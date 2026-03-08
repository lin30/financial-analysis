import argparse
import os
import sys
from dotenv import load_dotenv
from src import data_loader, analysis_engine

# 加载环境变量
load_dotenv()

def main():
    parser = argparse.ArgumentParser(description="基于张新民'八看'的上市公司财务分析 Agent")
    parser.add_argument("company", help="公司名称 (e.g. 贵州茅台)")
    
    args = parser.parse_args()
    company_name = args.company
    
    print(f"🚀 开始分析流程: {company_name}")
    print("-" * 50)
    
    # 1. 获取股票代码
    symbol = data_loader.get_stock_symbol(company_name)
    if not symbol:
        print("❌ 无法找到该公司的股票代码。")
        sys.exit(1)
        
    # 2. 获取财务数据
    data = data_loader.get_financial_data(symbol)
    if not data:
        print("❌ 无法获取财务数据。")
        sys.exit(1)
        
    # 3. 调用 LLM 进行分析
    print("-" * 50)
    report = analysis_engine.analyze_company(company_name, symbol, data)
    
    print("\n" + "="*20 + " 财务分析报告 " + "="*20 + "\n")
    print(report)
    print("\n" + "="*54)

if __name__ == "__main__":
    main()
