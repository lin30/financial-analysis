"""
行业对比模块
获取同行业公司并进行财务指标对比
支持招股书提取和申万行业分类双重方案
"""

import akshare as ak
import pandas as pd
import requests
import pdfplumber
import re
import os
from typing import List, Dict, Optional
from . import data_loader


def get_company_industry(symbol: str) -> Optional[str]:
    """
    获取公司所属行业

    Args:
        symbol: 股票代码

    Returns:
        行业名称，如果获取失败返回 None
    """
    try:
        info = ak.stock_individual_info_em(symbol=symbol)
        industry_row = info[info['item'] == '行业']
        if not industry_row.empty:
            return industry_row.iloc[0]['value']
    except Exception as e:
        print(f"获取行业信息失败: {e}")
    return None


# ==================== 方案1: 从招股书提取竞争对手 ====================

def get_prospectus_competitors(symbol: str) -> List[Dict]:
    """
    从招股书中提取竞争对手

    Args:
        symbol: 股票代码

    Returns:
        竞争对手列表，包含代码、名称和来源
    """
    try:
        # 1. 查询巨潮资讯公告
        url = "http://www.cninfo.com.cn/new/hisAnnouncement/query"
        params = {
            'stock': f"{symbol},",
            'searchkey': '招股说明书',
            'plate': '',
            'category': '',
            'trade': '',
            'column': 'szse,sse',  # 深交所 + 上交所
            'pageNo': 1,
            'pageSize': 30,
            'tabName': 'fulltext'
        }

        # 添加正确的请求头（关键修复）
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/javascript, */*; q=0.01',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Referer': 'http://www.cninfo.com.cn/new/disclosure/stock',
            'Origin': 'http://www.cninfo.com.cn',
            'X-Requested-With': 'XMLHttpRequest'
        }

        response = requests.post(url, data=params, headers=headers, timeout=30)
        response.raise_for_status()
        data = response.json()

        # 检查是否有公告
        total = data.get('totalRecordNum', 0)
        if total == 0:
            print(f"📭 未找到 {symbol} 的公告")
            return []

        if data.get('announcements'):
            # 2. 获取最新招股书 PDF 链接
            for announcement in data['announcements']:
                title = announcement.get('announcementTitle', '')
                # 过滤掉 H 股招股书
                if ('招股说明书' in title or '招股意向书' in title) and 'H股' not in title:
                    # 获取 PDF 链接
                    attachment_path = announcement.get('attachmentPath', '')
                    if not attachment_path:
                        continue

                    pdf_url = f"http://static.cninfo.com.cn/{attachment_path}"

                    # 3. 下载 PDF
                    pdf_path = f"/tmp/{symbol}_prospectus.pdf"
                    os.makedirs('/tmp', exist_ok=True)

                    print(f"📄 正在下载招股书...")
                    with open(pdf_path, 'wb') as f:
                        pdf_response = requests.get(pdf_url, timeout=60)
                        pdf_response.raise_for_status()
                        f.write(pdf_response.content)

                    # 4. 解析 PDF 提取竞争对手
                    competitors = extract_competitors_from_pdf(pdf_path)

                    if competitors:
                        # 添加来源标记
                        for comp in competitors:
                            comp['source'] = '招股说明书（巨潮资讯）'
                        print(f"✅ 从招股书中提取到 {len(competitors)} 家竞争对手")
                        return competitors

        print(f"📭 未找到 {symbol} 的 A 股招股说明书")

    except Exception as e:
        print(f"⚠️ 招股书提取失败: {e}")

    return []


def extract_competitors_from_pdf(pdf_path: str) -> List[Dict]:
    """
    从招股书 PDF 中提取竞争对手

    Args:
        pdf_path: PDF 文件路径

    Returns:
        竞争对手列表
    """
    competitors = []

    try:
        with pdfplumber.open(pdf_path) as pdf:
            print(f"📖 正在解析招股书...")

            for page_num, page in enumerate(pdf.pages):
                text = page.extract_text()
                if not text:
                    continue

                # 搜索关键词
                keywords = ['竞争对手', '可比公司', '同行业对比', '主要竞争对手', '同行业上市公司']

                if any(kw in text for kw in keywords):
                    # 提取公司名称和代码
                    # 通常格式为：公司名称(股票代码) 或 公司名称（股票代码）
                    # 也可能是表格形式

                    # 方法1: 正则提取 公司名称(代码) 格式
                    matches = re.findall(r'([^\s（(]+)[（(]([\d]{6})[）)]', text)
                    for name, code in matches:
                        # 过滤掉明显不是公司的内容
                        if len(name) >= 2 and len(name) <= 8:  # 合理的公司名长度
                            competitors.append({
                                'symbol': code,
                                'name': name.strip(),
                            })

                    # 方法2: 提取连续的6位数字（股票代码）
                    if not competitors:
                        codes = re.findall(r'[\(（]([\d]{6})[\)）]', text)
                        # 结合前后文判断是否为公司名...
                        # 这里简化处理，如果找到就记录
                        seen = set()
                        for code in codes:
                            if code not in seen:
                                competitors.append({
                                    'symbol': code,
                                    'name': f"公司{code}",  # 需要进一步优化
                                })
                                seen.add(code)

                # 限制提取数量，避免过多
                if len(competitors) >= 10:
                    break

    except Exception as e:
        print(f"⚠️ PDF 解析失败: {e}")

    return competitors


# ==================== 方案2: 申万行业分类 ====================

def match_sw_industry_code(industry_name: str) -> Optional[str]:
    """
    匹配行业名称到申万行业代码

    Args:
        industry_name: 行业名称

    Returns:
        申万行业代码
    """
    try:
        # 获取申万一级行业列表
        first_level = ak.sw_index_first_info()

        # 1. 精确匹配
        for _, row in first_level.iterrows():
            if row['行业名称'] == industry_name:
                return str(row['指数代码']).replace('.SI', '')

        # 2. 包含匹配
        for _, row in first_level.iterrows():
            sw_name = row['行业名称']
            if sw_name in industry_name or industry_name in sw_name:
                return str(row['指数代码']).replace('.SI', '')

        # 3. 关键词映射（扩展版）
        mapping = {
            # 半导体/电子
            "半导体": "801080",
            "电子": "801080",
            "集成电路": "801080",
            "芯片": "801080",
            "元件": "801080",

            # 食品饮料/白酒
            "白酒": "801120",
            "食品饮料": "801120",
            "食品": "801120",
            "饮料": "801120",
            "调味品": "801120",
            "预制菜": "801120",

            # 汽车
            "汽车": "801160",
            "新能源": "801160",
            "整车": "801160",
            "汽车零部件": "801160",

            # 医药生物
            "医药": "801150",
            "生物医药": "801150",
            "中药": "801150",
            "化学药": "801150",
            "医疗器械": "801150",
            "医疗服务": "801150",

            # 金融
            "银行": "801010",
            "证券": "801190",
            "保险": "801190",
            "金融": "801190",
            "非银金融": "801190",

            # 房地产
            "房地产": "801180",
            "地产": "801180",
            "物业": "801180",

            # 计算机
            "软件": "801140",
            "计算机": "801140",
            "互联网": "801140",
            "IT服务": "801140",

            # 传媒
            "传媒": "801130",
            "影视": "801130",
            "游戏": "801130",
            "广告": "801130",

            # 通信
            "通信": "801170",
            "5G": "801170",
            "运营商": "801170",

            # 电力设备
            "电力设备": "801090",
            "光伏": "801090",
            "风电": "801090",
            "电池": "801090",

            # 基础化工
            "化工": "801030",
            "化学": "801030",
            "石化": "801030",

            # 钢铁
            "钢铁": "801040",
            "有色金属": "801050",
            "金属": "801050",

            # 建筑
            "建筑": "801070",
            "建材": "801070",
            "建筑装饰": "801070",

            # 机械设备
            "机械": "801110",
            "设备": "801110",
            "工程机械": "801110",

            # 军工
            "军工": "801060",
            "国防": "801060",

            # 交通运输
            "交通运输": "801020",
            "物流": "801020",
            "航空": "801020",
            "港口": "801020",

            # 煤炭/石油
            "煤炭": "801010",
            "石油": "801010",

            # 公用事业
            "公用事业": "801100",
            "环保": "801100",
            "水务": "801100",

            # 商业贸易
            "商业": "801200",
            "贸易": "801200",
            "零售": "801200",

            # 采掘
            "采掘": "801010",
        }

        for key, code in mapping.items():
            if key in industry_name:
                return code

    except Exception as e:
        print(f"⚠️ 申万行业匹配失败: {e}")

    return None


def get_competitors_by_sw_industry(symbol: str, limit: int = 5) -> List[Dict]:
    """
    使用申万行业分类获取竞争对手

    Args:
        symbol: 股票代码
        limit: 返回公司数量限制

    Returns:
        竞争对手列表
    """
    try:
        # 1. 获取公司所属行业
        industry = get_company_industry(symbol)
        if not industry:
            return []

        print(f"📊 目标公司行业: {industry}")

        # 2. 匹配申万行业代码
        industry_code = match_sw_industry_code(industry)
        if not industry_code:
            print(f"⚠️ 无法匹配申万行业代码")
            return []

        print(f"📌 申万行业代码: {industry_code}")

        # 3. 获取成分股
        competitors = ak.index_component_sw(symbol=industry_code)

        if competitors.empty:
            return []

        # 4. 优先选择知名公司进行对比
        # 定义各行业的知名公司优先级列表

        # 半导体行业按业务细分
        semiconductor_segments = {
            # 芯片设计 (Fabless)
            "design": [
                "603986",  # 兆易创新 - 存储芯片
                "603501",  # 韦尔股份 - 芯片设计
                "002049",  # 紫光国微 - 芯片设计
                "688008",  # 澜起科技 - 芯片设计
                "300661",  # 圣邦股份 - 模拟芯片
                "603160",  # 汇顶科技 - 指纹芯片
                "688041",  # 海光信息 - CPU
                "600460",  # 士兰微 - 芯片设计
                "688083",  # 中科蓝讯 - 音频芯片
                "688200",  # 华峰测控 - 测试芯片
                "688368",  # 晶丰明源 - 电源芯片
            ],
            # 晶圆代工 (Foundry) - 由于国内纯晶圆代工公司少，包含设备和封装公司
            "foundry": [
                "688347",  # 华虹公司 - 晶圆代工
                "600584",  # 长电科技 - 封装测试（下游）
                "688012",  # 中微公司 - 半导体设备（上游）
                "002371",  # 北方华创 - 半导体设备（上游）
                "002049",  # 紫光国微 - 芯片设计（对比）
                "300661",  # 圣邦股份 - 模拟芯片（对比）
            ],
            # 封装测试
            "packaging": [
                "600584",  # 长电科技
                "002156",  # 通富微电
                "600587",  # 华天科技
            ],
            # 半导体设备
            "equipment": [
                "688012",  # 中微公司
                "002371",  # 北方华创
                "688016",  # 心脉医疗
            ],
        }

        # 目标公司到业务细分的映射
        company_to_segment = {
            # 芯片设计
            "603893": "design",   # 瑞芯微
            "603986": "design",   # 兆易创新
            "603501": "design",   # 韦尔股份
            "002049": "design",   # 紫光国微
            "688008": "design",   # 澜起科技
            "300661": "design",   # 圣邦股份
            "603160": "design",   # 汇顶科技
            "688041": "design",   # 海光信息
            "600460": "design",   # 士兰微
            # 晶圆代工
            "688981": "foundry",  # 中芯国际
            "688347": "foundry",  # 华虹公司
            # 封装测试
            "600584": "packaging", # 长电科技
            # 半导体设备
            "688012": "equipment", # 中微公司
            "002371": "equipment", # 北方华创
        }

        # 其他行业的优先级列表
        priority_companies = {
            "801120": [  # 食品饮料/白酒
                "600519",  # 贵州茅台
                "000858",  # 五粮液
                "000568",  # 泸州老窖
                "002304",  # 洋河股份
                "600809",  # 山西汾酒
                "000596",  # 古井贡酒
                "603589",  # 口子窖
            ],
            "801150": [  # 医药生物
                "000661",  # 长春高新
                "300760",  # 迈瑞医疗
                "688271",  # 联影医疗
                "300015",  # 爱尔眼科
                "002821",  # 凯莱英
                "688286",  # 敏芯股份
            ],
        }

        # 获取优先公司列表
        priority_list = []

        # 对于半导体行业，按业务细分选择
        if industry_code == "801080":
            segment = company_to_segment.get(symbol)
            if segment:
                priority_list = semiconductor_segments.get(segment, [])
                print(f"📌 业务细分: {segment}")
            else:
                # 如果未知公司，使用芯片设计列表作为默认
                priority_list = semiconductor_segments.get("design", [])
                print(f"📌 业务细分: 未知，使用芯片设计作为默认")
        else:
            priority_list = priority_companies.get(industry_code, [])

        # 按优先级列表的顺序查找公司
        priority_peers = []
        found_codes = set()

        # 先按优先级列表顺序查找
        for target_code in priority_list:
            # 跳过目标公司自己
            if target_code == symbol:
                continue

            # 在成分股中查找
            match = competitors[competitors['证券代码'] == target_code]
            if not match.empty:
                name = match.iloc[0]['证券名称']
                priority_peers.append({
                    'symbol': target_code,
                    'name': name,
                    'source': f'申万行业 - {industry}'
                })
                found_codes.add(target_code)

                # 够数了就停止
                if len(priority_peers) >= limit:
                    return priority_peers

        # 如果优先级公司不够，从其他公司中补充
        if len(priority_peers) < limit:
            needed = limit - len(priority_peers)

            for _, row in competitors.iterrows():
                code = row.get('证券代码') or row.get('代码')
                name = row.get('证券名称') or row.get('名称')

                if not code or code == symbol:
                    continue

                # 跳过已找到的优先级公司
                if code in found_codes:
                    continue

                priority_peers.append({
                    'symbol': str(code),
                    'name': name,
                    'source': f'申万行业 - {industry}'
                })
                found_codes.add(code)

                if len(priority_peers) >= limit:
                    break

        return priority_peers

    except Exception as e:
        print(f"⚠️ 申万行业分类获取失败: {e}")
        return []


# ==================== 方案3: 预定义列表（兜底）====================

def get_predefined_peers(industry: str, symbol: str, limit: int) -> List[Dict]:
    """
    获取预定义的同行业公司列表
    """
    industry_peers = {
        "半导体": [
            {"symbol": "688981", "name": "中芯国际-U"},
            {"symbol": "688008", "name": "澜起科技"},
            {"symbol": "300661", "name": "圣邦股份"},
            {"symbol": "603160", "name": "汇顶科技"},
            {"symbol": "688036", "name": "传音控股"},
        ],
        "白酒": [
            {"symbol": "600519", "name": "贵州茅台"},
            {"symbol": "000858", "name": "五粮液"},
            {"symbol": "000568", "name": "泸州老窖"},
            {"symbol": "002304", "name": "洋河股份"},
            {"symbol": "600809", "name": "山西汾酒"},
        ],
        "新能源": [
            {"symbol": "300750", "name": "宁德时代"},
            {"symbol": "002594", "name": "比亚迪"},
            {"symbol": "300124", "name": "汇川技术"},
            {"symbol": "688111", "name": "金山办公"},
            {"symbol": "002460", "name": "赣锋锂业"},
        ],
    }

    peers = []
    for key, companies in industry_peers.items():
        if key in industry or industry in key:
            for company in companies:
                if company['symbol'] != symbol:
                    company['source'] = '预定义列表'
                    peers.append(company)
                if len(peers) >= limit:
                    break
            break

    return peers


# ==================== 整合方案 ====================

def get_industry_peers(symbol: str, limit: int = 5) -> List[Dict]:
    """
    获取同行业公司（整合方案）
    优先级: 招股书 > 申万行业 > 预定义列表

    Args:
        symbol: 目标股票代码
        limit: 返回公司数量限制

    Returns:
        同行业公司列表，包含代码、名称和来源
    """
    # 方案1: 优先从招股书获取
    print("🔍 尝试从招股书提取竞争对手...")
    competitors = get_prospectus_competitors(symbol)
    if competitors:
        return competitors[:limit]

    # 方案2: 使用申万行业分类
    print("🔍 使用申万行业分类获取竞争对手...")
    competitors = get_competitors_by_sw_industry(symbol, limit)
    if competitors:
        return competitors

    # 方案3: 预定义列表（最后手段）
    print("🔍 使用预定义列表...")
    industry = get_company_industry(symbol) or ""
    return get_predefined_peers(industry, symbol, limit)


# ==================== 数据获取和对比分析 ====================

def get_peer_financial_data(peers: List[Dict]) -> Dict[str, dict]:
    """
    批量获取同行业公司的财务数据

    Args:
        peers: 同行业公司列表

    Returns:
        股票代码 -> 财务数据 的字典
    """
    peer_data = {}

    for peer in peers:
        symbol = peer['symbol']
        name = peer['name']
        print(f"正在获取 {name} ({symbol}) 的财务数据...")

        try:
            data = data_loader.get_financial_data(symbol)
            if data:
                peer_data[symbol] = {
                    'name': name,
                    'source': peer.get('source', ''),
                    'data': data
                }
        except Exception as e:
            print(f"获取 {name} 数据失败: {e}")
            continue

    return peer_data


def calculate_key_metrics(data: dict) -> dict:
    """
    计算关键财务指标

    Args:
        data: 财务数据

    Returns:
        关键指标字典
    """
    try:
        bs = data.get('balance_sheet')
        is_ = data.get('income_statement')

        if bs is None or bs.empty or is_ is None or is_.empty:
            return {}

        # 获取最新一期数据（第一行）
        def get_latest_value(df, col_names):
            for col in col_names:
                if col in df.columns:
                    val = df.iloc[0].get(col)
                    if val and val != '-':
                        try:
                            return float(val) / 100000000  # 转换为亿元
                        except:
                            continue
            return None

        # 提取关键指标
        total_assets = get_latest_value(bs, ['资产总计', '资产总额'])
        equity = get_latest_value(bs, ['所有者权益(或股东权益)合计', '股东权益合计', '所有者权益合计'])
        total_liabilities = get_latest_value(bs, ['负债合计', '负债总额'])
        revenue = get_latest_value(is_, ['营业收入', '营业总收入'])
        net_income = get_latest_value(is_, ['净利润'])
        net_income_parent = get_latest_value(is_, ['归属于母公司股东的净利润', '归属于母公司所有者的净利润', '归母净利润'])

        # 计算比率
        metrics = {}

        if total_assets and equity:
            metrics['资产负债率'] = f"{(total_liabilities / total_assets * 100):.1f}%" if total_liabilities else "N/A"

        if equity and net_income_parent:
            metrics['ROE'] = f"{(net_income_parent / equity * 100):.1f}%"

        if total_assets and net_income:
            metrics['ROA'] = f"{(net_income / total_assets * 100):.1f}%"

        if revenue and net_income:
            metrics['净利率'] = f"{(net_income / revenue * 100):.1f}%"

        if revenue:
            metrics['营业收入'] = f"{revenue:.2f}亿"

        if net_income_parent:
            metrics['归母净利润'] = f"{net_income_parent:.2f}亿"

        return metrics

    except Exception as e:
        print(f"计算指标时出错: {e}")
        return {}


def compare_companies(target_symbol: str, target_name: str, peer_data: dict) -> pd.DataFrame:
    """
    生成公司对比表格

    Args:
        target_symbol: 目标公司代码
        target_name: 目标公司名称
        peer_data: 同行业公司数据

    Returns:
        对比表格 DataFrame
    """
    comparison_data = []

    # 添加目标公司
    target_data_full = data_loader.get_financial_data(target_symbol)
    if target_data_full:
        target_metrics = calculate_key_metrics(target_data_full)
        comparison_data.append({
            '公司': f'{target_name}(目标)',
            **target_metrics
        })

    # 添加同行业公司
    for symbol, info in peer_data.items():
        metrics = calculate_key_metrics(info['data'])
        comparison_data.append({
            '公司': info['name'],
            **metrics
        })

    df = pd.DataFrame(comparison_data)
    return df


def compare_industry_summary(target_symbol: str, target_name: str, limit: int = 4) -> str:
    """
    生成行业对比分析报告

    Args:
        target_symbol: 目标公司代码
        target_name: 目标公司名称
        limit: 对比公司数量

    Returns:
        Markdown 格式的对比报告
    """
    print(f"\n{'='*60}")
    print(f"📊 行业对比分析: {target_name} vs 同行业")
    print(f"{'='*60}\n")

    # 1. 获取同行业公司
    peers = get_industry_peers(target_symbol, limit=limit)
    if not peers:
        return "⚠️ 无法获取同行业公司数据"

    # 确定数据来源
    data_source = peers[0].get('source', '未知') if peers else '未知'

    print(f"📌 找到 {len(peers)} 家同行业公司 (数据来源: {data_source})")

    # 2. 获取同行业公司财务数据
    peer_data = get_peer_financial_data(peers)
    if not peer_data:
        return "⚠️ 无法获取同行业公司财务数据"

    print(f"✅ 成功获取 {len(peer_data)} 家公司数据\n")

    # 3. 生成对比表格
    df = compare_companies(target_symbol, target_name, peer_data)

    # 4. 转换为 Markdown
    report = f"## 📊 {target_name} 行业对比分析\n\n"
    report += f"📌 **数据来源**: {data_source}\n\n"
    report += f"**同行业公司对比** (单位: 亿元)\n\n"
    report += df.to_markdown(index=False)
    report += "\n\n"

    # 5. 计算行业平均
    numeric_cols = ['营业收入', '归母净利润', 'ROE', 'ROA', '净利率']

    report += "**行业平均水平**\n\n"
    report += "| 指标 | 行业平均 |\n"
    report += "|------|----------|\n"

    for col in numeric_cols:
        if col in df.columns:
            # 计算平均值（处理百分比字符串）
            values = []
            for val in df[col]:
                if isinstance(val, str):
                    # 去掉 % 和 亿 等单位
                    val = val.replace('%', '').replace('亿', '').strip()
                    try:
                        values.append(float(val))
                    except:
                        pass

            if values:
                avg = sum(values) / len(values)
                if col in ['ROE', 'ROA', '净利率']:
                    report += f"| {col} | {avg:.1f}% |\n"
                else:
                    report += f"| {col} | {avg:.2f}亿 |\n"

    return report


if __name__ == "__main__":
    # 测试
    print("测试行业对比功能...")
    result = compare_industry_summary("603893", "瑞芯微", limit=3)
    print(result)
