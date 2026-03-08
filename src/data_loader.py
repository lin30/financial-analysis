import akshare as ak
import pandas as pd
from datetime import datetime

def get_stock_symbol(company_name: str) -> str:
    """
    根据公司名称（或简称）查找 A 股股票代码。
    
    Args:
        company_name: 公司名称，如 "贵州茅台"
        
    Returns:
        str: 股票代码 (e.g., "600519")，如果未找到则返回 None
    """
    try:
        # 尝试使用 stock_info_a_code_name 获取所有 A 股代码和名称 (更轻量)
        print(f"正在搜索公司: {company_name}...")
        try:
            stock_info = ak.stock_info_a_code_name()
        except:
            # 如果失败，回退到 stock_zh_a_spot_em
            stock_info = ak.stock_zh_a_spot_em()
            
        # 模糊匹配 (stock_info_a_code_name 返回的列名通常是 'code' 和 'name')
        # 处理不同的列名情况
        if 'name' in stock_info.columns:
            mask = stock_info['name'].str.contains(company_name)
            name_col = 'name'
            code_col = 'code'
        elif '名称' in stock_info.columns:
            mask = stock_info['名称'].str.contains(company_name)
            name_col = '名称'
            code_col = '代码'
        else:
            print("无法识别股票数据列名")
            return None

        result = stock_info[mask]
        
        if result.empty:
            print(f"未找到公司: {company_name}")
            return None
            
        if len(result) > 1:
            print(f"找到多个匹配项，默认返回第一个: {result[name_col].values}")
            
        # 返回代码
        symbol = str(result.iloc[0][code_col])
        name = result.iloc[0][name_col]
        print(f"已定位: {name} ({symbol})")
        return symbol
        
    except Exception as e:
        print(f"查找股票代码时出错: {e}")
        return None

def get_financial_data(symbol: str):
    """
    获取指定股票的三大财务报表（最近几年）。
    
    Args:
        symbol: 股票代码 (e.g., "600519")
        
    Returns:
        dict: 包含 'balance_sheet', 'income_statement', 'cash_flow' 的字典 (DataFrame)
    """
    print(f"正在获取股票 {symbol} 的财务数据...")
    
    try:
        # 新浪财经接口通常数据比较全
        # 注意：AkShare 的接口可能会更新，如果报错需要更换
        
        # 1. 资产负债表
        balance_sheet = ak.stock_financial_report_sina(stock=symbol, symbol="资产负债表")
        
        # 2. 利润表
        income_statement = ak.stock_financial_report_sina(stock=symbol, symbol="利润表")
        
        # 3. 现金流量表
        cash_flow = ak.stock_financial_report_sina(stock=symbol, symbol="现金流量表")
        
        # 4. 获取业绩预告 (尝试从全市场预告中筛选)
        # 我们获取当前年份和前一年的预告
        current_year = datetime.now().year
        forecast_df = pd.DataFrame()
        try:
            # 尝试获取最近两个季度的预告数据
            # 格式通常是 YYYY1231, YYYY0930 等
            for date in [f"{current_year}1231", f"{current_year-1}1231"]:
                try:
                    df = ak.stock_yjyg_em(date=date)
                    if not df.empty:
                        # 筛选目标股票
                        match = df[df['股票代码'] == symbol]
                        if not match.empty:
                            forecast_df = pd.concat([forecast_df, match])
                except:
                    continue
        except:
            print("获取业绩预告失败，跳过。")

        return {
            "balance_sheet": balance_sheet,
            "income_statement": income_statement,
            "cash_flow": cash_flow,
            "forecast": forecast_df
        }
        
    except Exception as e:
        print(f"获取财务数据时出错: {e}")
        return None

if __name__ == "__main__":
    # 简单测试
    symbol = get_stock_symbol("贵州茅台")
    if symbol:
        data = get_financial_data(symbol)
        if data:
            print("数据获取成功！")
            print("资产负债表列名:", data['balance_sheet'].columns[:5])
